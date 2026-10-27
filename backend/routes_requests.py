from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel

from core import (db, now, now_iso, new_id, nf, forbidden, can, require, principal, get_scoped, list_scoped,
                  audit, notify, staff_for_client, active_user_ids, next_number, parse_dt, projection)
from sla import merge_sla, add_business_minutes, business_minutes_between, sla_view, PAUSE_REASONS
from routes_work import create_task_doc

router = APIRouter(prefix="/api")

OPEN = ["submitted", "triaged", "accepted", "clarification_needed", "linked_to_task"]
REQ_TYPES = {"social_post", "banner", "video", "print", "campaign", "web", "other"}


class RequestIn(BaseModel):
    client_id: Optional[str] = None
    project_id: Optional[str] = None
    title: str = ""
    type: str = "social_post"
    channels: List[str] = []
    format: Optional[str] = ""
    purpose: Optional[str] = ""
    audience: Optional[str] = ""
    brand_materials: Optional[str] = ""
    delivery_expectation: Optional[str] = ""
    requested_due_at: Optional[str] = None
    urgency: Literal["normal", "urgent"] = "normal"
    impact: Optional[str] = ""
    submit: bool = False


class RequestPatch(BaseModel):
    project_id: Optional[str] = None
    title: Optional[str] = None
    type: Optional[str] = None
    channels: Optional[List[str]] = None
    format: Optional[str] = None
    purpose: Optional[str] = None
    audience: Optional[str] = None
    brand_materials: Optional[str] = None
    delivery_expectation: Optional[str] = None
    requested_due_at: Optional[str] = None
    urgency: Optional[Literal["normal", "urgent"]] = None
    impact: Optional[str] = None


def validate_brief(r):
    missing = []
    for f, label in (("title", "Başlık"), ("purpose", "Amaç"), ("audience", "Hedef kitle"),
                     ("format", "Boyut/format"), ("requested_due_at", "Teslim tarihi")):
        if not (r.get(f) or "").strip():
            missing.append(label)
    if not r.get("channels"):
        missing.append("Kanallar")
    if r.get("type") not in REQ_TYPES:
        missing.append("İş türü")
    if r.get("urgency") == "urgent" and not (r.get("impact") or "").strip():
        missing.append("Etki (acil talepler için)")
    if missing:
        raise HTTPException(status_code=422, detail="Eksik zorunlu alanlar: " + ", ".join(missing))


async def _client_sla(agency_id, client_id):
    c = await db.clients.find_one({"id": client_id, "agency_id": agency_id}, {"_id": 0}) or {}
    return c, merge_sla(c.get("sla"))


def _view(r):
    r["sla_view"] = sla_view(r)
    return r


async def _submit(p, r):
    c, cal = await _client_sla(p["agency_id"], r["client_id"])
    ts = now()
    upd = {"status": "submitted", "submitted_at": ts.isoformat(), "updated_at": ts.isoformat()}
    if cal.get("enabled"):
        prio = "P2" if r.get("urgency") == "urgent" else "P3"
        pol = cal["policies"][prio]
        upd["sla"] = {"started_at": ts.isoformat(), "priority": prio, "priority_confirmed": False,
                      "response_due_at": add_business_minutes(ts, pol["response_minutes"], cal).isoformat(),
                      "resolution_due_at": add_business_minutes(ts, pol["resolution_minutes"], cal).isoformat(),
                      "first_response_at": None, "resolved_at": None, "paused_at": None, "pause_reason": None,
                      "paused_minutes": 0, "pauses": []}
    await db.requests.update_one({"id": r["id"], "agency_id": p["agency_id"], "status": "draft"}, {"$set": upd})
    await audit(p, "request", r["id"], "submitted", None, {"urgency": r.get("urgency")})
    rec = await staff_for_client(p["agency_id"], r["client_id"])
    tag = "ACİL " if r.get("urgency") == "urgent" else ""
    await notify(p["agency_id"], [u for u in rec if u != p["user_id"]], "request.submitted",
                 f"{tag}Yeni talep: {r['number']} – {r['title']}", f"{c.get('name', '')} yeni bir talep gönderdi.",
                 f"/a/requests?id={r['id']}", dedupe=f"req-submitted:{r['id']}")


@router.post("/requests")
async def create_request(body: RequestIn, p: dict = Depends(require("request:create")),
                         idempotency_key: Optional[str] = Header(None)):
    if idempotency_key:
        ex = await db.requests.find_one({"agency_id": p["agency_id"], "creator_id": p["user_id"], "idempotency_key": idempotency_key},
                                        projection(p, "requests"))
        if ex:
            return _view(ex)
    data = body.model_dump()
    submit = data.pop("submit")
    if p["side"] == "client":
        data["client_id"] = p["client_id"]
    elif not data.get("client_id"):
        raise HTTPException(status_code=422, detail="Müşteri seçilmeli")
    else:
        await get_scoped(p, "clients", data["client_id"])
    if data.get("project_id"):
        pr = await get_scoped(p, "projects", data["project_id"])
        if pr["client_id"] != data["client_id"]:
            raise HTTPException(status_code=422, detail="Proje bu müşteriye ait değil")
    if submit:
        validate_brief(data)
    doc = {**data, "id": new_id(), "agency_id": p["agency_id"], "creator_id": p["user_id"],
           "creator_name": p.get("name") or p["email"], "source": "portal" if p["side"] == "client" else "agency",
           "status": "draft", "priority": None, "assignee_id": None, "task_ids": [], "idempotency_key": idempotency_key,
           "number": await next_number(p["agency_id"], "request", "TLP"), "created_at": now_iso(), "updated_at": now_iso()}
    await db.requests.insert_one(dict(doc))
    await audit(p, "request", doc["id"], "created", None, {"urgency": doc["urgency"]})
    if submit:
        await _submit(p, doc)
    return _view(await get_scoped(p, "requests", doc["id"]))


@router.get("/requests")
async def list_requests(status: Optional[str] = None, urgency: Optional[str] = None, client_id: Optional[str] = None,
                        open_only: bool = False, p: dict = Depends(require("request:read"))):
    extra = {}
    if status:
        extra["status"] = status
    if open_only:
        extra["status"] = {"$in": OPEN}
    if urgency:
        extra["urgency"] = urgency
    if client_id and p["side"] == "agency":
        extra["client_id"] = client_id
    if p["side"] == "agency":
        extra.setdefault("status", {"$ne": "draft"})
    items = await list_scoped(p, "requests", extra)
    names = {c["id"]: c["name"] for c in await db.clients.find({"agency_id": p["agency_id"]}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    for r in items:
        r["client_name"] = names.get(r["client_id"])
        _view(r)
    return items


@router.get("/requests/{rid}")
async def get_request(rid: str, p: dict = Depends(require("request:read"))):
    r = await get_scoped(p, "requests", rid)
    if p["side"] == "agency" and r["status"] == "draft" and r["creator_id"] != p["user_id"]:
        raise nf()
    r["tasks"] = await list_scoped(p, "tasks", {"request_id": rid}, sort=("created_at", 1))
    c = await db.clients.find_one({"id": r["client_id"], "agency_id": p["agency_id"]}, {"_id": 0, "name": 1})
    r["client_name"] = (c or {}).get("name")
    if r.get("assignee_id"):
        u = await db.users.find_one({"user_id": r["assignee_id"]}, {"_id": 0, "name": 1, "email": 1})
        r["assignee_name"] = (u or {}).get("name") or (u or {}).get("email")
    return _view(r)


async def _own_draft(p, rid):
    r = await get_scoped(p, "requests", rid)
    if r["status"] != "draft":
        raise HTTPException(status_code=409, detail="Yalnızca taslak talepler düzenlenebilir")
    if r["creator_id"] != p["user_id"] and p["role"] not in ("client_admin", "agency_admin"):
        raise forbidden()
    return r


@router.patch("/requests/{rid}")
async def update_draft(rid: str, body: RequestPatch, p: dict = Depends(require("request:create"))):
    r = await _own_draft(p, rid)
    upd = body.model_dump(exclude_unset=True)
    if upd.get("project_id"):
        pr = await get_scoped(p, "projects", upd["project_id"])
        if pr["client_id"] != r["client_id"]:
            raise HTTPException(status_code=422, detail="Proje bu müşteriye ait değil")
    upd["updated_at"] = now_iso()
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": upd})
    return _view(await get_scoped(p, "requests", rid))


@router.post("/requests/{rid}/submit")
async def submit_request(rid: str, p: dict = Depends(require("request:create"))):
    r = await _own_draft(p, rid)
    validate_brief(r)
    await _submit(p, r)
    return _view(await get_scoped(p, "requests", rid))


async def auto_assign(agency_id, client):
    """Rule-based routing: account owner first, then least-loaded team member."""
    team = await active_user_ids(agency_id, roles=["account_manager", "specialist"], side="agency",
                                 user_ids=client.get("team_user_ids", []))
    owner = client.get("account_owner_user_id")
    loads = {}
    for u in team:
        loads[u] = await db.tasks.count_documents({"agency_id": agency_id, "assignee_id": u,
                                                   "status": {"$nin": ["completed", "cancelled"]}})
    if owner in loads and loads[owner] < 8:
        return owner
    if loads:
        return min(loads, key=loads.get)
    return owner


class TriageIn(BaseModel):
    action: Literal["accept", "clarify", "decline"]
    priority: Optional[Literal["P1", "P2", "P3", "P4"]] = None
    note: Optional[str] = ""
    message_to_client: Optional[str] = ""


@router.post("/requests/{rid}/triage")
async def triage(rid: str, body: TriageIn, p: dict = Depends(require("request:triage"))):
    r = await get_scoped(p, "requests", rid)
    if r["status"] not in ("submitted", "triaged", "clarification_needed"):
        raise HTTPException(status_code=409, detail="Bu talep şu an sınıflandırılamaz")
    c, cal = await _client_sla(p["agency_id"], r["client_id"])
    ts = now()
    upd = {"updated_at": ts.isoformat(), "triage_note": body.note, "triaged_by": p["user_id"]}
    sla = r.get("sla")
    if sla and not sla.get("first_response_at"):
        upd["sla.first_response_at"] = ts.isoformat()
    if body.action == "accept" and sla and sla.get("paused_at"):
        await _resume(p, r, upd, ts)
        sla = {**sla, "paused_minutes": upd.get("sla.paused_minutes", sla.get("paused_minutes", 0))}
    if body.action == "accept":
        if not body.priority:
            raise HTTPException(status_code=422, detail="Öncelik seçilmeli")
        upd.update({"status": "accepted", "priority": body.priority})
        if sla:
            started = parse_dt(sla["started_at"])
            pol = cal["policies"][body.priority]
            due = add_business_minutes(started, pol["resolution_minutes"] + sla.get("paused_minutes", 0), cal)
            upd.update({"sla.priority": body.priority, "sla.priority_confirmed": True, "sla.resolution_due_at": due.isoformat()})
        if body.priority == "P1" and cal.get("enabled") and not r.get("assignee_id"):
            assignee = await auto_assign(p["agency_id"], c)
            if assignee:
                upd["assignee_id"] = assignee
                await notify(p["agency_id"], [assignee], "request.urgent_assigned", f"ACİL talep atandı: {r['number']}",
                             f"{r['title']} – SLA sayacı çalışıyor.", f"/a/requests?id={rid}", dedupe=f"urgent-assign:{rid}:{assignee}")
        await audit(p, "request", rid, "priority_confirmed", {"priority": r.get("priority")}, {"priority": body.priority})
        await notify(p["agency_id"], [r["creator_id"]], "request.accepted", f"Talebiniz kabul edildi: {r['number']}",
                     f"{r['title']} işleme alındı.", f"/c/requests?id={rid}", dedupe=f"req-accepted:{rid}")
    elif body.action == "clarify":
        upd["status"] = "clarification_needed"
        if sla and not sla.get("paused_at"):
            upd.update({"sla.paused_at": ts.isoformat(), "sla.pause_reason": "awaiting_client_info"})
        if body.message_to_client:
            await db.comments.insert_one({"id": new_id(), "agency_id": p["agency_id"], "client_id": r["client_id"],
                                          "entity_type": "request", "entity_id": rid, "author_id": p["user_id"],
                                          "author_name": p.get("name") or p["email"], "author_side": "agency",
                                          "visibility": "client", "body": body.message_to_client, "created_at": ts.isoformat()})
        await notify(p["agency_id"], [r["creator_id"]], "request.clarification", f"Talebiniz için ek bilgi gerekiyor: {r['number']}",
                     body.message_to_client or r["title"], f"/c/requests?id={rid}", dedupe=f"req-clarify:{rid}:{ts.isoformat()}")
        await audit(p, "request", rid, "clarification_requested", None, None)
    else:
        upd["status"] = "declined"
        if sla:
            upd["sla.resolved_at"] = ts.isoformat()
        await notify(p["agency_id"], [r["creator_id"]], "request.declined", f"Talebiniz reddedildi: {r['number']}",
                     r["title"], f"/c/requests?id={rid}", dedupe=f"req-declined:{rid}")
        await audit(p, "request", rid, "declined", None, None)
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": upd})
    return await get_request(rid, p)


class ReplyIn(BaseModel):
    message: str


@router.post("/requests/{rid}/reply")
async def client_reply(rid: str, body: ReplyIn, p: dict = Depends(require("request:create"))):
    r = await get_scoped(p, "requests", rid)
    if r["status"] != "clarification_needed":
        raise HTTPException(status_code=409, detail="Talep ek bilgi beklemiyor")
    if not body.message.strip():
        raise HTTPException(status_code=422, detail="Mesaj boş olamaz")
    ts = now()
    await db.comments.insert_one({"id": new_id(), "agency_id": p["agency_id"], "client_id": r["client_id"], "entity_type": "request",
                                  "entity_id": rid, "author_id": p["user_id"], "author_name": p.get("name") or p["email"],
                                  "author_side": p["side"], "visibility": "client", "body": body.message.strip(), "created_at": ts.isoformat()})
    upd = {"status": "triaged", "updated_at": ts.isoformat()}
    await _resume(p, r, upd, ts)
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": upd})
    rec = await staff_for_client(p["agency_id"], r["client_id"])
    await notify(p["agency_id"], rec + ([r["assignee_id"]] if r.get("assignee_id") else []), "request.replied",
                 f"Müşteri yanıt verdi: {r['number']}", body.message[:140], f"/a/requests?id={rid}", dedupe=f"req-reply:{rid}:{ts.isoformat()}")
    return await get_request(rid, p)


async def _resume(p, r, upd, ts):
    sla = r.get("sla")
    if sla and sla.get("paused_at"):
        _, cal = await _client_sla(p["agency_id"], r["client_id"])
        mins = business_minutes_between(parse_dt(sla["paused_at"]), ts, cal)
        due = add_business_minutes(parse_dt(sla["resolution_due_at"]), mins, cal) if mins else parse_dt(sla["resolution_due_at"])
        upd.update({"sla.paused_at": None, "sla.pause_reason": None, "sla.resolution_due_at": due.isoformat(),
                    "sla.paused_minutes": sla.get("paused_minutes", 0) + mins})
        if mins and not sla.get("first_response_at") and not upd.get("sla.first_response_at") and sla.get("response_due_at"):
            upd["sla.response_due_at"] = add_business_minutes(parse_dt(sla["response_due_at"]), mins, cal).isoformat()
        upd["sla.pauses"] = sla.get("pauses", []) + [{"from": sla["paused_at"], "to": ts.isoformat(), "reason": sla.get("pause_reason"), "minutes": mins}]


class PauseIn(BaseModel):
    reason: str


@router.post("/requests/{rid}/pause")
async def pause(rid: str, body: PauseIn, p: dict = Depends(require("request:triage"))):
    r = await get_scoped(p, "requests", rid)
    if body.reason not in PAUSE_REASONS:
        raise HTTPException(status_code=422, detail="Geçersiz bekletme nedeni")
    if not r.get("sla") or r["sla"].get("paused_at") or r["status"] not in OPEN:
        raise HTTPException(status_code=409, detail="SLA bekletilemez")
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]},
                                 {"$set": {"sla.paused_at": now_iso(), "sla.pause_reason": body.reason}})
    await audit(p, "request", rid, "sla_paused", None, {"reason": body.reason})
    return await get_request(rid, p)


@router.post("/requests/{rid}/resume")
async def resume(rid: str, p: dict = Depends(require("request:triage"))):
    r = await get_scoped(p, "requests", rid)
    upd = {}
    await _resume(p, r, upd, now())
    if not upd:
        raise HTTPException(status_code=409, detail="SLA bekletilmiyor")
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": upd})
    await audit(p, "request", rid, "sla_resumed", None, None)
    return await get_request(rid, p)


class AssignIn(BaseModel):
    assignee_id: str


@router.post("/requests/{rid}/assign")
async def assign(rid: str, body: AssignIn, p: dict = Depends(require("request:triage"))):
    r = await get_scoped(p, "requests", rid)
    if not await db.memberships.find_one({"agency_id": p["agency_id"], "side": "agency", "status": "active", "user_id": body.assignee_id}):
        raise HTTPException(status_code=422, detail="Atanan kişi ajans personeli olmalı")
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": {"assignee_id": body.assignee_id}})
    await audit(p, "request", rid, "assigned", {"assignee_id": r.get("assignee_id")}, {"assignee_id": body.assignee_id})
    await notify(p["agency_id"], [body.assignee_id], "request.assigned", f"Talep atandı: {r['number']}", r["title"],
                 f"/a/requests?id={rid}", dedupe=f"req-assign:{rid}:{body.assignee_id}")
    return await get_request(rid, p)


class RequestTaskIn(BaseModel):
    title: str
    project_id: Optional[str] = None
    assignee_id: Optional[str] = None
    due_at: Optional[str] = None
    visibility: Literal["internal", "client"] = "client"
    requires_approval: bool = False


@router.post("/requests/{rid}/tasks")
async def request_task(rid: str, body: RequestTaskIn, p: dict = Depends(require("request:triage")),
                       idempotency_key: Optional[str] = Header(None)):
    r = await get_scoped(p, "requests", rid)
    if r["status"] not in ("accepted", "linked_to_task", "triaged"):
        raise HTTPException(status_code=409, detail="Önce talebi kabul edin")
    if idempotency_key:
        ex = await db.tasks.find_one({"agency_id": p["agency_id"], "request_id": rid, "idempotency_key": idempotency_key}, {"_id": 0})
        if ex:
            return ex
    project_id = body.project_id or r.get("project_id")
    if not project_id:
        raise HTTPException(status_code=422, detail="Proje seçilmeli")
    pr = await get_scoped(p, "projects", project_id)
    if pr["client_id"] != r["client_id"]:
        raise HTTPException(status_code=422, detail="Proje bu müşteriye ait değil")
    t = await create_task_doc(p, {"project_id": project_id, "title": body.title, "description": r.get("purpose", ""),
                                  "assignee_id": body.assignee_id or r.get("assignee_id"), "status": "planned",
                                  "priority": r.get("priority") or "P3", "due_at": body.due_at or r.get("requested_due_at"),
                                  "tags": [r["type"]], "visibility": body.visibility, "internal_notes": "",
                                  "requires_approval": body.requires_approval, "content_item_id": None,
                                  "estimate_hours": None, "dependencies": [], "parent_task_id": None}, request_id=rid)
    if idempotency_key:
        await db.tasks.update_one({"id": t["id"]}, {"$set": {"idempotency_key": idempotency_key}})
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]},
                                 {"$set": {"status": "linked_to_task", "updated_at": now_iso()}, "$addToSet": {"task_ids": t["id"]}})
    return t


@router.post("/requests/{rid}/resolve")
async def resolve(rid: str, p: dict = Depends(require("request:triage"))):
    r = await get_scoped(p, "requests", rid)
    if r["status"] not in ("accepted", "linked_to_task", "triaged"):
        raise HTTPException(status_code=409, detail="Bu talep çözümlenemez")
    ts = now_iso()
    upd = {"status": "resolved", "resolved_at": ts, "updated_at": ts}
    if r.get("sla"):
        upd["sla.resolved_at"] = ts
        if r["sla"].get("paused_at"):
            upd["sla.paused_at"] = None
        if not r["sla"].get("first_response_at"):
            upd["sla.first_response_at"] = ts
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": upd})
    await audit(p, "request", rid, "resolved", None, None)
    await notify(p["agency_id"], [r["creator_id"]], "request.resolved", f"Talebiniz tamamlandı: {r['number']}", r["title"],
                 f"/c/requests?id={rid}", dedupe=f"req-resolved:{rid}")
    return await get_request(rid, p)


@router.post("/requests/{rid}/close")
async def close(rid: str, p: dict = Depends(principal)):
    if not (can(p, "request:triage") or can(p, "request:create")):
        raise forbidden()
    r = await get_scoped(p, "requests", rid)
    if r["status"] not in ("resolved", "declined"):
        raise HTTPException(status_code=409, detail="Yalnızca çözümlenen talepler kapatılabilir")
    await db.requests.update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": {"status": "closed", "closed_at": now_iso()}})
    await audit(p, "request", rid, "closed", None, None)
    return await get_request(rid, p)
