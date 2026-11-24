import asyncio
import re
from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, model_validator

from core import (db, now_iso, new_id, nf, forbidden, can, require, principal, current_user, scope, get_scoped,
                  list_scoped, audit, queue_email, AGENCY_ROLES, CLIENT_ROLES, RANK, projection, now,
                  require_platform_admin, platform_admin_emails, notify, delete_object)
from sla import merge_sla

router = APIRouter(prefix="/api")


# ---------- Me / workspaces ----------
@router.get("/me")
async def me(user: dict = Depends(current_user)):
    pending = await db.memberships.find({"email": {"$in": user["emails"]}, "status": "invited"}, {"_id": 0}).to_list(100)
    for m in pending:
        await db.memberships.update_one({"id": m["id"], "status": "invited"},
                                        {"$set": {"user_id": user["user_id"], "status": "active", "joined_at": now_iso()}})
        await db.audit_events.insert_one({"id": new_id(), "agency_id": m["agency_id"], "actor_id": user["user_id"],
                                          "actor_name": user.get("name"), "actor_role": m["role"], "entity_type": "membership",
                                          "entity_id": m["id"], "action": "invite_accepted", "old": None,
                                          "new": {"role": m["role"]}, "at": now_iso()})
    ms = await db.memberships.find({"user_id": user["user_id"], "status": "active"}, {"_id": 0}).to_list(100)
    out = []
    for m in ms:
        a = await db.agencies.find_one({"id": m["agency_id"], "status": "active"}, {"_id": 0, "name": 1, "id": 1})
        if not a:
            continue
        cname = None
        if m["side"] == "client":
            c = await db.clients.find_one({"id": m["client_id"], "agency_id": m["agency_id"], "status": "active"}, {"_id": 0, "name": 1})
            if not c:
                continue
            cname = c["name"]
        out.append({"id": m["id"], "agency_id": m["agency_id"], "agency_name": a["name"], "role": m["role"],
                    "side": m["side"], "client_id": m.get("client_id"), "client_name": cname})
    is_platform = bool(set(user.get("emails", [])) & platform_admin_emails())
    return {"user": {"user_id": user["user_id"], "email": user["email"], "name": user.get("name"),
                     "platform_role": "platform_super_admin" if is_platform else None}, "memberships": out}


# ---------- Platform (super admin: tenant metadata only, never client content) ----------
class AgencyIn(BaseModel):
    name: str
    timezone: str = "Europe/Istanbul"
    admin_email: EmailStr


@router.get("/platform/agencies")
async def platform_agencies(user: dict = Depends(require_platform_admin)):
    out = []
    for a in await db.agencies.find({}, {"_id": 0, "id": 1, "name": 1, "timezone": 1, "status": 1, "created_at": 1}).to_list(500):
        a["clients"] = await db.clients.count_documents({"agency_id": a["id"], "deleted_at": None})
        a["members"] = await db.memberships.count_documents({"agency_id": a["id"], "status": "active"})
        out.append(a)
    return out


@router.post("/platform/agencies")
async def platform_create_agency(body: AgencyIn, user: dict = Depends(require_platform_admin)):
    from routes_platform import check_tz
    if len(body.name.strip()) < 2:
        raise HTTPException(status_code=422, detail="Ajans adı en az 2 karakter olmalı")
    check_tz(body.timezone.strip())
    body.timezone = body.timezone.strip()
    a = {"id": new_id(), "name": body.name.strip(), "slug": body.name.strip().lower().replace(" ", "-"), "timezone": body.timezone,
         "status": "active", "digest": {"enabled": False, "weekday": 0, "hour": 9}, "created_at": now_iso()}
    await db.agencies.insert_one(dict(a))
    m = {"id": new_id(), "agency_id": a["id"], "email": body.admin_email.lower(), "user_id": None, "role": "agency_admin",
         "side": "agency", "client_id": None, "status": "invited", "invited_by": user["user_id"], "created_at": now_iso()}
    await db.memberships.insert_one(dict(m))
    await db.audit_events.insert_one({"id": new_id(), "agency_id": a["id"], "actor_id": user["user_id"], "actor_name": user.get("name"),
                                      "actor_role": "platform_super_admin", "entity_type": "agency", "entity_id": a["id"],
                                      "action": "tenant_created", "old": None, "new": {"name": a["name"]}, "at": now_iso()})
    return a


# ---------- Team & workload ----------
@router.get("/team/workload")
async def workload(p: dict = Depends(require("member:read"))):
    if p["side"] != "agency":
        raise forbidden()
    tq = await scope(p, "tasks")
    ts = now_iso()
    staff = await _with_names(await db.memberships.find({"agency_id": p["agency_id"], "side": "agency", "status": "active"}, {"_id": 0}).to_list(500))
    for s in staff:
        q = {**tq, "assignee_id": s["user_id"], "status": {"$nin": ["completed", "cancelled"]}}
        s["open"] = await db.tasks.count_documents(q) if s["user_id"] else 0
        s["overdue"] = await db.tasks.count_documents({**q, "due_at": {"$lt": ts, "$ne": None}}) if s["user_id"] else 0
        s["in_review"] = await db.tasks.count_documents({**q, "status": {"$in": ["internal_review", "client_review"]}}) if s["user_id"] else 0
    return sorted(staff, key=lambda x: -x["open"])


@router.get("/context")
async def context(p: dict = Depends(principal)):
    from core import PERMS
    return {**{k: p[k] for k in ("user_id", "email", "name", "membership_id", "agency_id", "role", "side", "client_id")},
            "permissions": sorted(PERMS.get(p["role"], []))}


# ---------- Members & invitations ----------
class InviteIn(BaseModel):
    email: EmailStr
    role: str
    client_id: Optional[str] = None


async def _visible_member_query(p):
    if p["side"] == "client":
        return {"agency_id": p["agency_id"], "side": "client", "client_id": p["client_id"]}
    if p["role"] == "agency_admin":
        return {"agency_id": p["agency_id"]}
    cq = await scope(p, "clients")
    cids = [c["id"] for c in await db.clients.find(cq, {"_id": 0, "id": 1}).to_list(1000)]
    if p["role"] == "account_manager":
        return {"agency_id": p["agency_id"], "$or": [{"side": "agency"}, {"side": "client", "client_id": {"$in": cids}}]}
    return {"agency_id": p["agency_id"], "side": "agency"}


async def _with_names(ms):
    uids = [m["user_id"] for m in ms if m.get("user_id")]
    users = {u["user_id"]: u for u in await db.users.find({"user_id": {"$in": uids}}, {"_id": 0, "user_id": 1, "name": 1}).to_list(2000)}
    return [{"id": m["id"], "email": m["email"], "role": m["role"], "side": m["side"], "client_id": m.get("client_id"),
             "status": m["status"], "user_id": m.get("user_id"), "name": users.get(m.get("user_id"), {}).get("name") or m["email"],
             "created_at": m.get("created_at")} for m in ms]


@router.get("/members")
async def list_members(client_id: Optional[str] = None, side: Optional[str] = None, p: dict = Depends(require("member:read"))):
    q = await _visible_member_query(p)
    q["status"] = {"$ne": "removed"}
    if client_id:
        q["client_id"] = client_id
    if side:
        q["side"] = side
    return await _with_names(await db.memberships.find(q, {"_id": 0}).sort("created_at", 1).to_list(1000))


@router.post("/members")
async def invite(body: InviteIn, p: dict = Depends(principal)):
    email, role = body.email.lower(), body.role
    if role in AGENCY_ROLES:
        if not can(p, "member:invite_agency"):
            raise forbidden()
        side, client_id = "agency", None
    elif role in CLIENT_ROLES:
        if not can(p, "member:invite_client"):
            raise forbidden()
        side = "client"
        client_id = p["client_id"] if p["side"] == "client" else body.client_id
        if not client_id:
            raise HTTPException(status_code=422, detail="Müşteri seçilmeli")
        await get_scoped(p, "clients", client_id)
    else:
        raise HTTPException(status_code=422, detail="Geçersiz rol")
    if RANK[role] > RANK[p["role"]]:
        raise forbidden("Kendi yetkinizden yüksek rol veremezsiniz")
    exists = await db.memberships.find_one({"agency_id": p["agency_id"], "email": email, "client_id": client_id,
                                            "status": {"$in": ["invited", "active", "suspended"]}}, {"_id": 0, "id": 1})
    if exists:
        raise HTTPException(status_code=409, detail="Bu kişi zaten bu çalışma alanında")
    m = {"id": new_id(), "agency_id": p["agency_id"], "email": email, "user_id": None, "role": role, "side": side,
         "client_id": client_id, "status": "invited", "invited_by": p["user_id"], "created_at": now_iso()}
    await db.memberships.insert_one(dict(m))
    await audit(p, "membership", m["id"], "invited", None, {"role": role, "client_id": client_id})
    await queue_email(p["agency_id"], email, "Marcofy çalışma alanına davet edildiniz",
                      [f"{p.get('name') or 'Bir yönetici'} sizi Marcofy platformuna davet etti.",
                       "Bu e-posta adresiyle kayıt olarak ya da Google ile giriş yaparak daveti kabul edebilirsiniz."],
                      "/sign-up", f"invite:{m['id']}")
    return (await _with_names([m]))[0]


class MemberPatch(BaseModel):
    role: Optional[str] = None
    status: Optional[Literal["active", "suspended", "removed"]] = None


@router.patch("/members/{mid}")
async def update_member(mid: str, body: MemberPatch, p: dict = Depends(principal)):
    q = await _visible_member_query(p)
    target = await db.memberships.find_one({**q, "id": mid}, {"_id": 0})
    if not target:
        raise nf()
    if target["side"] == "agency" and p["role"] != "agency_admin":
        raise forbidden()
    if target["side"] == "client" and not can(p, "member:invite_client"):
        raise forbidden()
    if target["id"] == p["membership_id"]:
        raise forbidden("Kendi üyeliğinizi değiştiremezsiniz")
    if RANK[target["role"]] > RANK[p["role"]]:
        raise forbidden()
    upd = {}
    if body.role and body.role != target["role"]:
        allowed = AGENCY_ROLES if target["side"] == "agency" else CLIENT_ROLES
        if body.role not in allowed or RANK[body.role] > RANK[p["role"]]:
            raise forbidden("Bu rol atanamaz")
        upd["role"] = body.role
    if body.status and body.status != target["status"]:
        if target["status"] == "invited" and body.status != "removed":
            raise HTTPException(status_code=409, detail="Davet henüz kabul edilmedi")
        upd["status"] = body.status
    if not upd:
        return (await _with_names([target]))[0]
    if target["role"] == "agency_admin" and (upd.get("role", "agency_admin") != "agency_admin" or upd.get("status", "active") != "active"):
        n = await db.memberships.count_documents({"agency_id": p["agency_id"], "role": "agency_admin", "status": "active"})
        if n <= 1:
            raise HTTPException(status_code=409, detail="En az bir aktif ajans yöneticisi kalmalı")
    await db.memberships.update_one({"id": mid, "agency_id": p["agency_id"]}, {"$set": upd})
    await audit(p, "membership", mid, "role_changed" if "role" in upd else f"status_{upd['status']}",
                {k: target[k] for k in upd}, upd)
    return (await _with_names([{**target, **upd}]))[0]


# ---------- Clients ----------
class SlaIn(BaseModel):
    enabled: bool = True
    timezone: str = "Europe/Istanbul"
    work_start: int = Field(9, ge=0, le=23)
    work_end: int = Field(18, ge=1, le=24)
    work_days: List[int] = [0, 1, 2, 3, 4]
    holidays: List[str] = []
    policies: Optional[dict] = None

    @model_validator(mode="after")
    def _check(self):
        from zoneinfo import ZoneInfo
        if self.work_start >= self.work_end:
            raise ValueError("Mesai başlangıcı bitişten önce olmalı")
        if not self.work_days or any(d < 0 or d > 6 for d in self.work_days):
            raise ValueError("Geçersiz çalışma günleri")
        try:
            ZoneInfo(self.timezone)
        except Exception:
            raise ValueError("Geçersiz saat dilimi")
        return self


class ClientIn(BaseModel):
    name: str
    sector: Optional[str] = ""
    contract_note: Optional[str] = ""
    account_owner_user_id: Optional[str] = None
    team_user_ids: List[str] = []
    sla: Optional[SlaIn] = None
    internal_notes: Optional[str] = ""


class ClientPatch(BaseModel):
    name: Optional[str] = None
    sector: Optional[str] = None
    contract_note: Optional[str] = None
    account_owner_user_id: Optional[str] = None
    team_user_ids: Optional[List[str]] = None
    sla: Optional[SlaIn] = None
    internal_notes: Optional[str] = None
    status: Optional[Literal["active", "suspended"]] = None


async def _check_staff(agency_id, uids):
    uids = [u for u in uids if u]
    if not uids:
        return
    n = await db.memberships.count_documents({"agency_id": agency_id, "side": "agency", "status": "active", "user_id": {"$in": uids}})
    if n != len(set(uids)):
        raise HTTPException(status_code=422, detail="Ekip üyeleri ajans personeli olmalı")


@router.post("/clients")
async def create_client(body: ClientIn, p: dict = Depends(require("client:manage"))):
    team = list({*body.team_user_ids, *([body.account_owner_user_id] if body.account_owner_user_id else [])})
    await _check_staff(p["agency_id"], team)
    doc = {"id": new_id(), "agency_id": p["agency_id"], "name": body.name.strip(), "sector": body.sector,
           "contract_note": body.contract_note, "account_owner_user_id": body.account_owner_user_id,
           "team_user_ids": team, "sla": merge_sla(body.sla.model_dump() if body.sla else None),
           "internal_notes": body.internal_notes, "status": "active", "created_at": now_iso()}
    from routes_customers import customer_defaults
    doc.update(await customer_defaults(p["agency_id"], body.sector))
    await db.clients.insert_one(dict(doc))
    await audit(p, "client", doc["id"], "created", None, {"name": doc["name"]})
    return doc


@router.get("/clients")
async def list_clients(p: dict = Depends(require("client:read"))):
    out = await list_scoped(p, "clients", sort=("name", 1))
    for c in out:
        c["open_tasks"] = await db.tasks.count_documents({"agency_id": p["agency_id"], "client_id": c["id"],
                                                          "status": {"$nin": ["completed", "cancelled"]}})
        c["open_requests"] = await db.requests.count_documents({"agency_id": p["agency_id"], "client_id": c["id"],
                                                                "status": {"$in": ["submitted", "triaged", "accepted", "clarification_needed", "linked_to_task"]}})
    return out


@router.get("/clients/{cid}")
async def get_client(cid: str, p: dict = Depends(principal)):
    if p["side"] == "agency" and not can(p, "client:read"):
        raise forbidden()
    c = await get_scoped(p, "clients", cid)
    if p["side"] == "client":
        return {k: c.get(k) for k in ("id", "name", "sector", "sla")}
    return c


@router.patch("/clients/{cid}")
async def update_client(cid: str, body: ClientPatch, p: dict = Depends(require("client:manage"))):
    c = await get_scoped(p, "clients", cid)
    upd = body.model_dump(exclude_unset=True)
    if "sla" in upd:
        upd["sla"] = merge_sla(upd["sla"])
    if "team_user_ids" in upd or "account_owner_user_id" in upd:
        team = upd.get("team_user_ids", c.get("team_user_ids", []))
        owner = upd.get("account_owner_user_id", c.get("account_owner_user_id"))
        upd["team_user_ids"] = list({*team, *([owner] if owner else [])})
        await _check_staff(p["agency_id"], upd["team_user_ids"])
    await db.clients.update_one({"id": cid, "agency_id": p["agency_id"]}, {"$set": upd})
    await audit(p, "client", cid, "updated", {k: c.get(k) for k in upd if k != "sla"}, {k: v for k, v in upd.items() if k != "sla"})
    return await get_scoped(p, "clients", cid)


# ---------- Projects ----------
class ProjectIn(BaseModel):
    client_id: str
    name: str
    description: Optional[str] = ""
    visibility: Literal["internal", "client"] = "client"
    member_ids: List[str] = []
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    internal_notes: Optional[str] = ""


class ProjectPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    visibility: Optional[Literal["internal", "client"]] = None
    member_ids: Optional[List[str]] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    internal_notes: Optional[str] = None
    status: Optional[Literal["active", "on_hold", "completed", "archived"]] = None


@router.post("/projects")
async def create_project(body: ProjectIn, p: dict = Depends(require("project:manage"))):
    await get_scoped(p, "clients", body.client_id)
    await _check_staff(p["agency_id"], body.member_ids)
    doc = {**body.model_dump(), "id": new_id(), "agency_id": p["agency_id"], "status": "active",
           "created_by": p["user_id"], "created_at": now_iso()}
    await db.projects.insert_one(dict(doc))
    await audit(p, "project", doc["id"], "created", None, {"name": doc["name"], "visibility": doc["visibility"]})
    return doc


@router.get("/projects")
async def list_projects(client_id: Optional[str] = None, p: dict = Depends(require("project:read"))):
    extra = {"client_id": client_id} if client_id and p["side"] == "agency" else {}
    if client_id and p["side"] == "agency":
        await get_scoped(p, "clients", client_id)
    out = await list_scoped(p, "projects", extra)
    names = {c["id"]: c["name"] for c in await db.clients.find({"agency_id": p["agency_id"]}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    for pr in out:
        pr["client_name"] = names.get(pr["client_id"])
        tq = {**(await scope(p, "tasks")), "project_id": pr["id"]}
        pr["task_count"] = await db.tasks.count_documents(tq)
        pr["done_count"] = await db.tasks.count_documents({**tq, "status": "completed"})
    return out


@router.delete("/projects/{pid}")
async def delete_project(pid: str, p: dict = Depends(require("project:manage"))):
    pr = await get_scoped(p, "projects", pid)
    ts = now_iso()
    await db.projects.update_one({"id": pid, "agency_id": p["agency_id"]}, {"$set": {"deleted_at": ts, "deleted_by": p["user_id"]}})
    await db.tasks.update_many({"agency_id": p["agency_id"], "project_id": pid, "deleted_at": None}, {"$set": {"deleted_at": ts, "deleted_by": p["user_id"]}})
    await audit(p, "project", pid, "deleted", {"name": pr["name"]}, None)
    return {"ok": True}


CLIENT_OWNED = ("projects", "tasks", "campaigns", "content_items", "requests", "files", "artifact_versions",
                "approval_cycles", "plan_versions", "plan_imports", "comments", "customer_contacts", "customer_billing_entities")
SUMMARY_KEYS = {"projects": "projects", "tasks": "tasks", "campaigns": "campaigns", "content_items": "content_items",
                "approval_cycles": "approvals", "requests": "requests", "files": "files"}


async def _client_admin_scope(cid, p):
    if p["role"] != "agency_admin" or p["side"] != "agency":
        raise forbidden()
    return await get_scoped(p, "clients", cid)


async def _owned_counts(aid, cid):
    return {SUMMARY_KEYS[c]: await db[c].count_documents({"agency_id": aid, "client_id": cid}) for c in SUMMARY_KEYS}


@router.get("/clients/{cid}/delete-summary")
async def client_delete_summary(cid: str, p: dict = Depends(require("client:manage"))):
    c = await _client_admin_scope(cid, p)
    counts = await _owned_counts(p["agency_id"], cid)
    counts["client_users"] = await db.memberships.count_documents({"agency_id": p["agency_id"], "client_id": cid, "side": "client"})
    return {"id": cid, "name": c["name"], "counts": counts}


class ClientDeleteIn(BaseModel):
    confirm_name: str


@router.delete("/clients/{cid}")
async def delete_client(cid: str, body: ClientDeleteIn, p: dict = Depends(require("client:manage"))):
    c = await _client_admin_scope(cid, p)
    if body.confirm_name.strip() != c["name"].strip():
        raise HTTPException(status_code=422, detail="Müşteri adı eşleşmiyor")
    summary = await purge_client(p, c)
    await notify(p["agency_id"], [p["user_id"]], "client_deleted", "Müşteri silindi",
                 f"{c['name']} ve bağlı tüm veriler kalıcı olarak silindi.", "/a/clients", email=False)
    return {"ok": True, "summary": summary}


async def purge_client(p, c):
    aid, cid = p["agency_id"], c["id"]
    q = {"agency_id": aid, "client_id": cid}
    counts = await _owned_counts(aid, cid)
    ids = {cid}
    mids = [m["id"] for m in await db.memberships.find({**q, "side": "client"}, {"_id": 0, "id": 1}).to_list(10000)]
    ids.update(mids)
    for coll in ("projects", "tasks", "campaigns", "content_items", "requests", "approval_cycles", "files", "plan_imports",
                 "comments", "artifact_versions"):
        ids.update(d["id"] for d in await db[coll].find(q, {"_id": 0, "id": 1}).to_list(100000))
    cycle_ids = [d["id"] for d in await db.approval_cycles.find(q, {"_id": 0, "id": 1}).to_list(100000)]
    paths = [f["storage_path"] for f in await db.files.find(q, {"_id": 0, "storage_path": 1}).to_list(100000) if f.get("storage_path")]
    removed = 0
    removed += (await db.approval_decisions.delete_many({"agency_id": aid, "approval_cycle_id": {"$in": cycle_ids}})).deleted_count
    for coll in CLIENT_OWNED:
        removed += (await db[coll].delete_many(q)).deleted_count
    id_list = list(ids)
    for i in range(0, len(id_list), 200):
        rx = "|".join(re.escape(x) for x in id_list[i:i + 200])
        for coll in ("notifications", "notification_deliveries"):
            removed += (await db[coll].delete_many({"agency_id": aid, "link": {"$regex": rx}})).deleted_count
    removed += (await db.notification_deliveries.delete_many({"agency_id": aid, "dedupe_key": {"$in": [f"invite:{m}" for m in mids]}})).deleted_count
    removed += (await db.audit_events.delete_many({"agency_id": aid, "action": {"$ne": "exported"}, "$or": [
        {"entity_id": {"$in": id_list}}, {"new.client_id": cid}, {"old.client_id": cid}]})).deleted_count
    users = (await db.memberships.delete_many({"agency_id": aid, "client_id": cid, "side": "client"})).deleted_count
    await db.clients.delete_one({"id": cid, "agency_id": aid})
    from blobstore import delete_blobs
    removed += await delete_blobs(aid, cid)
    for path in paths:
        await asyncio.to_thread(delete_object, path)
    summary = {**counts, "client_users": users, "records_removed": removed + users + 1}
    await audit(p, "client", cid, "permanently_deleted", None, {"name": c["name"], **summary})
    return summary


@router.get("/projects/{pid}")
async def get_project(pid: str, p: dict = Depends(require("project:read"))):
    pr = await get_scoped(p, "projects", pid)
    c = await db.clients.find_one({"id": pr["client_id"], "agency_id": p["agency_id"]}, {"_id": 0, "name": 1})
    pr["client_name"] = (c or {}).get("name")
    return pr


@router.patch("/projects/{pid}")
async def update_project(pid: str, body: ProjectPatch, p: dict = Depends(require("project:manage"))):
    pr = await get_scoped(p, "projects", pid)
    upd = body.model_dump(exclude_unset=True)
    if "member_ids" in upd:
        await _check_staff(p["agency_id"], upd["member_ids"])
    await db.projects.update_one({"id": pid, "agency_id": p["agency_id"]}, {"$set": upd})
    await audit(p, "project", pid, "visibility_changed" if "visibility" in upd else "updated",
                {k: pr.get(k) for k in upd}, upd)
    return await get_scoped(p, "projects", pid)


# ---------- Agency settings (timezone, weekly digest) ----------
class SettingsIn(BaseModel):
    timezone: str = "Europe/Istanbul"
    digest_enabled: bool = True
    digest_weekday: int = 0
    digest_hour: int = 9


@router.get("/settings")
async def get_settings(p: dict = Depends(require("settings:manage"))):
    a = await db.agencies.find_one({"id": p["agency_id"]}, {"_id": 0})
    return {"name": a["name"], "timezone": a.get("timezone"), **a.get("digest", {})}


@router.put("/settings")
async def put_settings(body: SettingsIn, p: dict = Depends(require("settings:manage"))):
    await db.agencies.update_one({"id": p["agency_id"]}, {"$set": {
        "timezone": body.timezone, "digest.enabled": body.digest_enabled,
        "digest.weekday": body.digest_weekday, "digest.hour": body.digest_hour}})
    await audit(p, "agency", p["agency_id"], "settings_updated", None, body.model_dump())
    return await get_settings(p)


@router.post("/settings/digest/test")
async def digest_test(p: dict = Depends(require("settings:manage"))):
    from workers import build_digest
    lines = await build_digest(p)
    await queue_email(p["agency_id"], p["email"], "Haftalık özet (test)", lines, "/", f"digest-test:{new_id()}")
    return {"queued": True, "lines": lines}


# ---------- Audit ----------
@router.get("/audit")
async def list_audit(entity_type: Optional[str] = None, limit: int = Query(200, le=1000), p: dict = Depends(require("audit:read"))):
    q = {"agency_id": p["agency_id"]}
    if entity_type:
        q["entity_type"] = entity_type
    return await db.audit_events.find(q, {"_id": 0}).sort("at", -1).to_list(limit)


# ---------- Notifications ----------
@router.get("/notifications")
async def list_notifications(p: dict = Depends(principal)):
    q = {"agency_id": p["agency_id"], "recipient_id": p["user_id"]}
    items = await db.notifications.find(q, {"_id": 0, "dedupe_key": 0}).sort("created_at", -1).to_list(50)
    return {"items": items, "unread": await db.notifications.count_documents({**q, "read": False})}


@router.post("/notifications/read")
async def read_notifications(p: dict = Depends(principal)):
    await db.notifications.update_many({"agency_id": p["agency_id"], "recipient_id": p["user_id"]}, {"$set": {"read": True}})
    return {"ok": True}


# ---------- Search ----------
@router.get("/search")
async def search(q: str = Query(..., min_length=2), p: dict = Depends(require("search"))):
    rx = {"$regex": re.escape(q), "$options": "i"}
    out = {"tasks": [], "requests": [], "content": []}
    if can(p, "task:read"):
        out["tasks"] = await list_scoped(p, "tasks", {"title": rx}, limit=10)
    if can(p, "request:read"):
        out["requests"] = await list_scoped(p, "requests", {"$or": [{"title": rx}, {"number": rx}]}, limit=10)
    if can(p, "content:read"):
        out["content"] = await list_scoped(p, "content_items", {"title": rx}, limit=10)
    return {k: [{"id": d["id"], "title": d.get("title"), "number": d.get("number"), "status": d.get("status")} for d in v]
            for k, v in out.items()}
