from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from pymongo import ReturnDocument

from core import (db, now_iso, new_id, nf, forbidden, require, principal, get_scoped, list_scoped, audit, notify,
                  staff_for_client, active_user_ids, projection, scope)
from routes_work import store_file

router = APIRouter(prefix="/api")

CHANNELS = ["instagram", "linkedin", "x", "youtube", "tiktok", "facebook", "web", "email", "print"]


# ---------- Content items ----------
class ContentIn(BaseModel):
    client_id: str
    title: str
    channel: str = "instagram"
    content_type: str = "post"
    publish_at: Optional[str] = None
    caption: Optional[str] = ""
    campaign_id: Optional[str] = None
    project_id: Optional[str] = None
    visibility: Literal["internal", "client"] = "internal"
    internal_notes: Optional[str] = ""


class ContentPatch(BaseModel):
    title: Optional[str] = None
    channel: Optional[str] = None
    content_type: Optional[str] = None
    publish_at: Optional[str] = None
    caption: Optional[str] = None
    campaign_id: Optional[str] = None
    visibility: Optional[Literal["internal", "client"]] = None
    internal_notes: Optional[str] = None
    status: Optional[Literal["draft", "in_production", "published", "archived"]] = None


async def _check_links(p, client_id, campaign_id=None, project_id=None):
    if campaign_id:
        cp = await get_scoped(p, "campaigns", campaign_id)
        if cp["client_id"] != client_id:
            raise HTTPException(status_code=422, detail="Kampanya bu müşteriye ait değil")
    if project_id:
        pr = await get_scoped(p, "projects", project_id)
        if pr["client_id"] != client_id:
            raise HTTPException(status_code=422, detail="Proje bu müşteriye ait değil")


@router.post("/content")
async def create_content(body: ContentIn, p: dict = Depends(require("content:manage"))):
    await get_scoped(p, "clients", body.client_id)
    await _check_links(p, body.client_id, body.campaign_id, body.project_id)
    doc = {**body.model_dump(), "id": new_id(), "agency_id": p["agency_id"], "status": "draft", "latest_version": 0,
           "created_by": p["user_id"], "created_at": now_iso(), "updated_at": now_iso()}
    await db.content_items.insert_one(dict(doc))
    await audit(p, "content_item", doc["id"], "created", None, {"title": doc["title"], "visibility": doc["visibility"]})
    return doc


@router.get("/content")
async def list_content(client_id: Optional[str] = None, campaign_id: Optional[str] = None, status: Optional[str] = None,
                       date_from: Optional[str] = None, date_to: Optional[str] = None, p: dict = Depends(require("content:read"))):
    extra = {}
    if client_id and p["side"] == "agency":
        extra["client_id"] = client_id
    if campaign_id:
        extra["campaign_id"] = campaign_id
    if status:
        extra["status"] = status
    if date_from or date_to:
        extra["publish_at"] = {k: v for k, v in (("$gte", date_from), ("$lte", date_to)) if v}
    items = await list_scoped(p, "content_items", extra, sort=("publish_at", 1), limit=1000)
    names = {c["id"]: c["name"] for c in await db.clients.find({"agency_id": p["agency_id"]}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    for i in items:
        i["client_name"] = names.get(i["client_id"])
    return items


async def _content_detail(p, cid):
    ci = await get_scoped(p, "content_items", cid)
    ci["versions"] = await db.artifact_versions.find({"agency_id": p["agency_id"], "content_item_id": cid}, {"_id": 0}).sort("version_no", -1).to_list(100)
    cycles = await db.approval_cycles.find({"agency_id": p["agency_id"], "content_item_id": cid}, {"_id": 0}).sort("requested_at", -1).to_list(100)
    for cy in cycles:
        cy["decisions"] = await db.approval_decisions.find({"agency_id": p["agency_id"], "approval_cycle_id": cy["id"]}, {"_id": 0}).to_list(50)
    ci["cycles"] = cycles
    c = await db.clients.find_one({"id": ci["client_id"], "agency_id": p["agency_id"]}, {"_id": 0, "name": 1})
    ci["client_name"] = (c or {}).get("name")
    return ci


@router.get("/content/{cid}")
async def get_content(cid: str, p: dict = Depends(require("content:read"))):
    return await _content_detail(p, cid)


@router.patch("/content/{cid}")
async def update_content(cid: str, body: ContentPatch, p: dict = Depends(require("content:manage"))):
    ci = await get_scoped(p, "content_items", cid)
    upd = body.model_dump(exclude_unset=True)
    if upd.get("campaign_id"):
        await _check_links(p, ci["client_id"], upd["campaign_id"])
    if upd.get("visibility") == "internal" and ci["status"] in ("in_review", "approved", "revision_requested", "completed"):
        raise HTTPException(status_code=409, detail="Onay sürecindeki içerik gizlenemez")
    upd["updated_at"] = now_iso()
    await db.content_items.update_one({"id": cid, "agency_id": p["agency_id"]}, {"$set": upd})
    await audit(p, "content_item", cid, "visibility_changed" if "visibility" in upd else "updated",
                {k: ci.get(k) for k in upd if k != "updated_at"}, {k: v for k, v in upd.items() if k != "updated_at"})
    return await _content_detail(p, cid)


@router.post("/content/{cid}/versions")
async def add_version(cid: str, file: UploadFile = File(...), note: str = Form(""), p: dict = Depends(require("content:manage"))):
    ci = await get_scoped(p, "content_items", cid)
    f = await store_file(p, file, "content_item", ci, "client")
    doc = await db.content_items.find_one_and_update({"id": cid, "agency_id": p["agency_id"]},
                                                     {"$inc": {"latest_version": 1}, "$set": {"updated_at": now_iso()}},
                                                     projection={"_id": 0, "latest_version": 1, "status": 1}, return_document=ReturnDocument.AFTER)
    v = {"id": new_id(), "agency_id": p["agency_id"], "client_id": ci["client_id"], "content_item_id": cid,
         "version_no": doc["latest_version"], "file_id": f["id"], "filename": f["filename"], "mime_type": f["mime_type"],
         "note": note, "created_by": p["user_id"], "created_by_name": p.get("name") or p["email"], "created_at": now_iso()}
    await db.artifact_versions.insert_one(dict(v))
    await db.approval_cycles.update_many({"agency_id": p["agency_id"], "content_item_id": cid, "status": "pending"},
                                         {"$set": {"status": "cancelled", "closed_at": now_iso()}})
    if doc["status"] != "completed":
        await db.content_items.update_one({"id": cid}, {"$set": {"status": "in_production", "internal_approved_version_id": None}})
    await audit(p, "content_item", cid, "version_added", None, {"version_no": v["version_no"]})
    return v


class ApprovalRequestIn(BaseModel):
    message: Optional[str] = ""


@router.post("/content/{cid}/request-approval")
async def request_approval(cid: str, body: ApprovalRequestIn, p: dict = Depends(require("approval:request"))):
    ci = await get_scoped(p, "content_items", cid)
    v = await db.artifact_versions.find_one({"agency_id": p["agency_id"], "content_item_id": cid, "version_no": ci["latest_version"]}, {"_id": 0})
    if not v:
        raise HTTPException(status_code=409, detail="Önce bir versiyon yükleyin")
    if ci.get("status") != "internal_approved" or ci.get("internal_approved_version_id") != v["id"]:
        raise HTTPException(status_code=409, detail="Müşteri onayından önce bu versiyon iç incelemeden onay almalı")
    if await db.approval_cycles.find_one({"agency_id": p["agency_id"], "artifact_version_id": v["id"], "status": {"$ne": "cancelled"}}):
        raise HTTPException(status_code=409, detail="Bu versiyon için onay süreci zaten açıldı")
    cy = {"id": new_id(), "agency_id": p["agency_id"], "client_id": ci["client_id"], "content_item_id": cid,
          "artifact_version_id": v["id"], "version_no": v["version_no"], "status": "pending", "message": body.message,
          "requested_by": p["user_id"], "requested_at": now_iso(), "closed_at": None}
    await db.approval_cycles.insert_one(dict(cy))
    await db.content_items.update_one({"id": cid}, {"$set": {"status": "in_review", "visibility": "client", "updated_at": now_iso()}})
    await db.tasks.update_many({"agency_id": p["agency_id"], "content_item_id": cid, "status": "internal_review"},
                               {"$set": {"status": "client_review", "updated_at": now_iso()}, "$inc": {"version": 1}})
    await audit(p, "approval", cy["id"], "approval_requested", None, {"version_no": v["version_no"]})
    rec = await active_user_ids(p["agency_id"], roles=["client_approver", "client_admin"], side="client", client_id=ci["client_id"])
    await notify(p["agency_id"], rec, "approval.requested", f"Onayınız bekleniyor: {ci['title']} (v{v['version_no']})",
                 body.message or "Yeni bir tasarım versiyonu onayınıza sunuldu.", f"/c/approvals/{cy['id']}", dedupe=f"appr-req:{cy['id']}")
    return cy


# ---------- Internal review & completion ----------
async def _latest_version(p, ci):
    v = await db.artifact_versions.find_one({"agency_id": p["agency_id"], "content_item_id": ci["id"], "version_no": ci["latest_version"]}, {"_id": 0})
    if not v:
        raise HTTPException(status_code=409, detail="Önce bir versiyon yükleyin")
    return v


@router.post("/content/{cid}/internal-review")
async def submit_internal_review(cid: str, p: dict = Depends(require("approval:request"))):
    ci = await get_scoped(p, "content_items", cid)
    if ci["status"] not in ("draft", "in_production", "revision_requested", "rejected"):
        raise HTTPException(status_code=409, detail="Bu içerik şu an iç incelemeye gönderilemez")
    v = await _latest_version(p, ci)
    await db.content_items.update_one({"id": cid, "agency_id": p["agency_id"]}, {"$set": {"status": "internal_review", "updated_at": now_iso()}})
    await audit(p, "content_item", cid, "internal_review_requested", None, {"version_no": v["version_no"]})
    rec = await staff_for_client(p["agency_id"], ci["client_id"])
    await notify(p["agency_id"], [u for u in rec if u != p["user_id"]], "content.internal_review", f"İç inceleme: {ci['title']} v{v['version_no']}",
                 "Bir versiyon iç onayınızı bekliyor.", "/a/calendar", dedupe=f"int-rev:{v['id']}")
    return await _content_detail(p, cid)


class InternalDecisionIn(BaseModel):
    decision: Literal["approved", "changes_requested"]
    comment: Optional[str] = ""


@router.post("/content/{cid}/internal-decision")
async def internal_decision(cid: str, body: InternalDecisionIn, p: dict = Depends(require("approval:internal"))):
    ci = await get_scoped(p, "content_items", cid)
    if ci["status"] != "internal_review":
        raise HTTPException(status_code=409, detail="İçerik iç incelemede değil")
    if body.decision == "changes_requested" and not (body.comment or "").strip():
        raise HTTPException(status_code=422, detail="Değişiklik talebi için yorum zorunludur")
    v = await _latest_version(p, ci)
    review = {"id": new_id(), "version_no": v["version_no"], "artifact_version_id": v["id"], "decision": body.decision,
              "comment": body.comment, "reviewer_id": p["user_id"], "reviewer_name": p.get("name") or p["email"], "decided_at": now_iso()}
    upd = {"status": "internal_approved" if body.decision == "approved" else "in_production", "updated_at": now_iso(),
           "internal_approved_version_id": v["id"] if body.decision == "approved" else None}
    res = await db.content_items.update_one({"id": cid, "agency_id": p["agency_id"], "status": "internal_review"},
                                            {"$set": upd, "$push": {"internal_reviews": review}})
    if not res.modified_count:
        raise HTTPException(status_code=409, detail="Bu inceleme zaten sonuçlandı")
    await audit(p, "content_item", cid, f"internal_{body.decision}", {"status": "internal_review"}, {"status": upd["status"], "version_no": v["version_no"]})
    if body.decision == "changes_requested":
        await notify(p["agency_id"], [v["created_by"]], "content.internal_changes", f"İç inceleme: değişiklik istendi – {ci['title']}",
                     body.comment, "/a/calendar", dedupe=f"int-chg:{review['id']}")
    return await _content_detail(p, cid)


@router.post("/content/{cid}/complete")
async def complete_content(cid: str, p: dict = Depends(require("content:manage"))):
    ci = await get_scoped(p, "content_items", cid)
    if ci["status"] != "approved":
        raise HTTPException(status_code=409, detail="Yalnızca müşteri onaylı içerik tamamlanabilir")
    await db.content_items.update_one({"id": cid, "agency_id": p["agency_id"]}, {"$set": {"status": "completed", "completed_at": now_iso(), "updated_at": now_iso()}})
    await audit(p, "content_item", cid, "completed", {"status": "approved"}, {"status": "completed"})
    return await _content_detail(p, cid)


# ---------- Approvals ----------
@router.get("/approvals")
async def list_approvals(status: Optional[str] = "pending", p: dict = Depends(require("approval:read"))):
    cq = await scope(p, "content_items")
    items = {c["id"]: c for c in await db.content_items.find(cq, {"_id": 0, "id": 1, "title": 1, "client_id": 1, "channel": 1,
                                                                  "publish_at": 1, "latest_version": 1}).to_list(2000)}
    q = {"agency_id": p["agency_id"], "content_item_id": {"$in": list(items)}}
    if status and status != "all":
        q["status"] = status
    cycles = await db.approval_cycles.find(q, {"_id": 0}).sort("requested_at", -1).to_list(500)
    names = {c["id"]: c["name"] for c in await db.clients.find({"agency_id": p["agency_id"]}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    for cy in cycles:
        ci = items[cy["content_item_id"]]
        cy.update({"content_title": ci["title"], "channel": ci.get("channel"), "publish_at": ci.get("publish_at"),
                   "client_name": names.get(ci["client_id"]), "is_latest": cy["version_no"] == ci["latest_version"]})
    return cycles


@router.get("/approvals/{aid}")
async def get_approval(aid: str, p: dict = Depends(require("approval:read"))):
    cy = await db.approval_cycles.find_one({"agency_id": p["agency_id"], "id": aid}, {"_id": 0})
    if not cy:
        raise nf()
    ci = await _content_detail(p, cy["content_item_id"])
    cy["decisions"] = await db.approval_decisions.find({"agency_id": p["agency_id"], "approval_cycle_id": aid}, {"_id": 0}).to_list(50)
    cy["version"] = next((v for v in ci["versions"] if v["id"] == cy["artifact_version_id"]), None)
    cy["content"] = ci
    return cy


class DecisionIn(BaseModel):
    decision: Literal["approved", "revision_requested", "rejected"]
    comment: Optional[str] = ""


@router.post("/approvals/{aid}/decisions")
async def decide(aid: str, body: DecisionIn, p: dict = Depends(require("approval:decide"))):
    cy = await db.approval_cycles.find_one({"agency_id": p["agency_id"], "id": aid}, {"_id": 0})
    if not cy:
        raise nf()
    ci = await get_scoped(p, "content_items", cy["content_item_id"])
    if cy["version_no"] != ci["latest_version"]:
        raise HTTPException(status_code=409, detail="Bu versiyon güncel değil; karar verilemez")
    if body.decision != "approved" and not (body.comment or "").strip():
        raise HTTPException(status_code=422, detail="Revizyon veya ret için yorum zorunludur")
    ts = now_iso()
    res = await db.approval_cycles.find_one_and_update({"agency_id": p["agency_id"], "id": aid, "status": "pending"},
                                                       {"$set": {"status": body.decision, "closed_at": ts}},
                                                       projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    if not res:
        raise HTTPException(status_code=409, detail="Bu onay adımı zaten sonuçlandı")
    d = {"id": new_id(), "agency_id": p["agency_id"], "approval_cycle_id": aid, "artifact_version_id": cy["artifact_version_id"],
         "version_no": cy["version_no"], "approver_id": p["user_id"], "approver_name": p.get("name") or p["email"],
         "decision": body.decision, "comment": body.comment, "decided_at": ts}
    await db.approval_decisions.insert_one(dict(d))
    status = {"approved": "approved", "revision_requested": "revision_requested", "rejected": "rejected"}[body.decision]
    cupd = {"status": status, "updated_at": ts}
    if status == "approved":
        cupd["approved_version_id"] = cy["artifact_version_id"]
    await db.content_items.update_one({"id": ci["id"], "agency_id": p["agency_id"]}, {"$set": cupd})
    if body.decision == "revision_requested":
        await db.tasks.update_many({"agency_id": p["agency_id"], "content_item_id": ci["id"], "status": "client_review"},
                                   {"$set": {"status": "in_progress", "updated_at": ts}, "$inc": {"version": 1}})
    await audit(p, "approval", aid, f"decision_{body.decision}", {"status": "pending"}, {"status": body.decision, "version_no": cy["version_no"]})
    tasks = await db.tasks.find({"agency_id": p["agency_id"], "content_item_id": ci["id"]}, {"_id": 0, "assignee_id": 1}).to_list(50)
    rec = await staff_for_client(p["agency_id"], ci["client_id"]) + [t["assignee_id"] for t in tasks if t.get("assignee_id")] + [cy["requested_by"]]
    label = {"approved": "onaylandı", "revision_requested": "revizyon istendi", "rejected": "reddedildi"}[body.decision]
    await notify(p["agency_id"], rec, "approval.decided", f"{ci['title']} v{cy['version_no']} {label}",
                 body.comment or "", f"/a/approvals/{aid}", dedupe=f"appr-dec:{aid}")
    return d


# ---------- Campaigns / marketing plan ----------
CAMPAIGN_TRANS = {"draft": {"planned", "archived"}, "planned": {"draft", "active", "archived"},
                  "active": {"completed", "archived"}, "completed": {"archived"}, "archived": set()}


class CampaignIn(BaseModel):
    client_id: str
    name: str
    objective: Optional[str] = ""
    period_start: str
    period_end: str
    channels: List[str] = []
    budget: Optional[float] = None
    visibility: Literal["internal", "client"] = "client"
    internal_notes: Optional[str] = ""


class CampaignPatch(BaseModel):
    name: Optional[str] = None
    objective: Optional[str] = None
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    channels: Optional[List[str]] = None
    budget: Optional[float] = None
    visibility: Optional[Literal["internal", "client"]] = None
    internal_notes: Optional[str] = None
    status: Optional[str] = None


def _check_period(s, e):
    if s and e and s > e:
        raise HTTPException(status_code=422, detail="Bitiş tarihi başlangıçtan önce olamaz")


@router.post("/campaigns")
async def create_campaign(body: CampaignIn, p: dict = Depends(require("campaign:manage"))):
    await get_scoped(p, "clients", body.client_id)
    _check_period(body.period_start, body.period_end)
    doc = {**body.model_dump(), "id": new_id(), "agency_id": p["agency_id"], "status": "draft", "plan_version": 1,
           "created_by": p["user_id"], "created_at": now_iso(), "updated_at": now_iso()}
    await db.campaigns.insert_one(dict(doc))
    await db.plan_versions.insert_one({"id": new_id(), "agency_id": p["agency_id"], "client_id": body.client_id, "campaign_id": doc["id"],
                                       "version_no": 1, "snapshot": {k: doc[k] for k in ("name", "objective", "period_start", "period_end", "channels", "status")},
                                       "created_by": p["user_id"], "created_at": now_iso()})
    await audit(p, "campaign", doc["id"], "created", None, {"name": doc["name"]})
    return doc


@router.get("/campaigns")
async def list_campaigns(client_id: Optional[str] = None, status: Optional[str] = None, p: dict = Depends(require("campaign:read"))):
    extra = {}
    if client_id and p["side"] == "agency":
        extra["client_id"] = client_id
    if status:
        extra["status"] = status
    items = await list_scoped(p, "campaigns", extra, sort=("period_start", 1))
    names = {c["id"]: c["name"] for c in await db.clients.find({"agency_id": p["agency_id"]}, {"_id": 0, "id": 1, "name": 1}).to_list(1000)}
    cq = await scope(p, "content_items")
    for c in items:
        c["client_name"] = names.get(c["client_id"])
        c["content_count"] = await db.content_items.count_documents({**cq, "campaign_id": c["id"]})
    return items


@router.get("/campaigns/{cid}")
async def get_campaign(cid: str, p: dict = Depends(require("campaign:read"))):
    c = await get_scoped(p, "campaigns", cid)
    c["content"] = await list_scoped(p, "content_items", {"campaign_id": cid}, sort=("publish_at", 1))
    if p["side"] == "agency":
        c["versions"] = await db.plan_versions.find({"agency_id": p["agency_id"], "campaign_id": cid}, {"_id": 0}).sort("version_no", -1).to_list(100)
    return c


@router.patch("/campaigns/{cid}")
async def update_campaign(cid: str, body: CampaignPatch, p: dict = Depends(require("campaign:manage"))):
    c = await get_scoped(p, "campaigns", cid)
    upd = body.model_dump(exclude_unset=True)
    if "status" in upd and upd["status"] != c["status"] and upd["status"] not in CAMPAIGN_TRANS.get(c["status"], set()):
        raise HTTPException(status_code=409, detail=f"Geçersiz durum geçişi: {c['status']} → {upd['status']}")
    _check_period(upd.get("period_start", c["period_start"]), upd.get("period_end", c["period_end"]))
    merged = {**c, **upd}
    upd.update({"updated_at": now_iso(), "plan_version": c.get("plan_version", 1) + 1})
    await db.campaigns.update_one({"id": cid, "agency_id": p["agency_id"]}, {"$set": upd})
    await db.plan_versions.insert_one({"id": new_id(), "agency_id": p["agency_id"], "client_id": c["client_id"], "campaign_id": cid,
                                       "version_no": upd["plan_version"],
                                       "snapshot": {k: merged.get(k) for k in ("name", "objective", "period_start", "period_end", "channels", "status")},
                                       "created_by": p["user_id"], "created_at": now_iso()})
    await audit(p, "campaign", cid, "updated", None, {k: v for k, v in upd.items() if k not in ("updated_at", "internal_notes")})
    return await get_campaign(cid, p)
