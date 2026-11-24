import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from core import db, now_iso, new_id, nf, require_platform_admin, queue_email, delete_object
from routes_org import purge_client, _owned_counts
from sla import merge_sla

router = APIRouter(prefix="/api/platform")


def _actor(user, aid):
    return {"agency_id": aid, "user_id": user["user_id"], "name": user.get("name"), "role": "platform_super_admin"}


async def _audit(user, aid, entity_type, entity_id, action, new=None):
    await db.audit_events.insert_one({"id": new_id(), "agency_id": aid, "actor_id": user["user_id"], "actor_name": user.get("name"),
                                      "actor_role": "platform_super_admin", "entity_type": entity_type, "entity_id": entity_id,
                                      "action": action, "old": None, "new": new, "at": now_iso()})


async def _agency(aid):
    a = await db.agencies.find_one({"id": aid}, {"_id": 0})
    if not a:
        raise nf()
    return a


class ConfirmIn(BaseModel):
    confirm_name: str


def _check_name(given, real, label):
    if given.strip() != real.strip():
        raise HTTPException(status_code=422, detail=f"{label} adı eşleşmiyor")


def check_tz(tz):
    from zoneinfo import ZoneInfo
    try:
        ZoneInfo(tz)
    except Exception:
        raise HTTPException(status_code=422, detail="Geçersiz saat dilimi")


# ---------- Agency ----------
class AgencyPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    timezone: Optional[str] = None


@router.patch("/agencies/{aid}")
async def update_agency(aid: str, body: AgencyPatch, user: dict = Depends(require_platform_admin)):
    await _agency(aid)
    upd = {k: v.strip() for k, v in body.model_dump(exclude_unset=True).items() if v and v.strip()}
    if "name" in upd and len(upd["name"]) < 2:
        raise HTTPException(status_code=422, detail="Ajans adı en az 2 karakter olmalı")
    if "timezone" in upd:
        check_tz(upd["timezone"])
    if upd:
        await db.agencies.update_one({"id": aid}, {"$set": upd})
        await _audit(user, aid, "agency", aid, "tenant_updated", upd)
    return await _agency(aid)


@router.get("/agencies/{aid}/delete-summary")
async def agency_delete_summary(aid: str, user: dict = Depends(require_platform_admin)):
    a = await _agency(aid)
    q = {"agency_id": aid}
    counts = {c: await db[c].count_documents(q) for c in ("clients", "projects", "tasks", "content_items", "requests", "files", "memberships")}
    return {"id": aid, "name": a["name"], "counts": counts}


@router.delete("/agencies/{aid}")
async def delete_agency(aid: str, body: ConfirmIn, user: dict = Depends(require_platform_admin)):
    a = await _agency(aid)
    _check_name(body.confirm_name, a["name"], "Ajans")
    q = {"agency_id": aid}
    paths = [f["storage_path"] for f in await db.files.find(q, {"_id": 0, "storage_path": 1}).to_list(100000) if f.get("storage_path")]
    removed = 0
    for coll in await db.list_collection_names():
        if coll not in ("agencies", "users") and not coll.startswith("blobs."):
            removed += (await db[coll].delete_many(q)).deleted_count
    await db.agencies.delete_one({"id": aid})
    from blobstore import delete_blobs
    removed += await delete_blobs(aid)
    for path in paths:
        await asyncio.to_thread(delete_object, path)
    await _audit(user, "__platform__", "agency", aid, "tenant_permanently_deleted", {"name": a["name"], "records_removed": removed + 1})
    return {"ok": True, "records_removed": removed + 1}


# ---------- Agency admins ----------
async def _with_user(ms):
    users = {u["user_id"]: u for u in await db.users.find({"user_id": {"$in": [m["user_id"] for m in ms if m.get("user_id")]}},
                                                            {"_id": 0, "user_id": 1, "name": 1, "email": 1}).to_list(1000)}
    return [{"id": m["id"], "email": (users.get(m.get("user_id")) or {}).get("email") or m.get("email"),
             "name": (users.get(m.get("user_id")) or {}).get("name"), "status": m["status"], "created_at": m.get("created_at")} for m in ms]


@router.get("/agencies/{aid}/admins")
async def list_admins(aid: str, user: dict = Depends(require_platform_admin)):
    await _agency(aid)
    ms = await db.memberships.find({"agency_id": aid, "side": "agency", "role": "agency_admin", "status": {"$in": ["active", "invited"]}},
                                   {"_id": 0}).sort("created_at", 1).to_list(200)
    return await _with_user(ms)


class EmailIn(BaseModel):
    email: EmailStr


async def _invite(user, aid, email, role, side, client_id=None):
    email = email.lower()
    known = await db.users.find_one({"emails": email}, {"_id": 0, "user_id": 1})
    dup = {"agency_id": aid, "side": side, "client_id": client_id, "status": {"$in": ["active", "invited"]},
           "$or": [{"email": email}] + ([{"user_id": known["user_id"]}] if known else [])}
    if await db.memberships.find_one(dup, {"_id": 0, "id": 1}):
        raise HTTPException(status_code=409, detail="Bu kişi zaten bu çalışma alanında")
    m = {"id": new_id(), "agency_id": aid, "email": email, "user_id": None, "role": role, "side": side, "client_id": client_id,
         "status": "invited", "invited_by": user["user_id"], "created_at": now_iso()}
    await db.memberships.insert_one(dict(m))
    await _audit(user, aid, "membership", m["id"], "invited", {"role": role, "client_id": client_id})
    await queue_email(aid, email, "Marcofy çalışma alanına davet edildiniz",
                      ["Marcofy platformuna davet edildiniz.",
                       "Bu e-posta adresiyle kayıt olarak ya da Google ile giriş yaparak daveti kabul edebilirsiniz."],
                      "/sign-up", f"invite:{m['id']}")
    return m


@router.post("/agencies/{aid}/admins")
async def add_admin(aid: str, body: EmailIn, user: dict = Depends(require_platform_admin)):
    await _agency(aid)
    m = await _invite(user, aid, body.email, "agency_admin", "agency")
    return (await _with_user([m]))[0]


@router.delete("/agencies/{aid}/admins/{mid}")
async def remove_admin(aid: str, mid: str, user: dict = Depends(require_platform_admin)):
    q = {"agency_id": aid, "side": "agency", "role": "agency_admin", "status": {"$in": ["active", "invited"]}}
    m = await db.memberships.find_one({**q, "id": mid}, {"_id": 0})
    if not m:
        raise nf()
    if m["status"] == "active" and await db.memberships.count_documents({**q, "status": "active"}) <= 1:
        raise HTTPException(status_code=422, detail="Aktif tek yönetici kaldırılamaz; önce başka bir yöneticinin daveti kabul etmesi gerekir")
    if await db.memberships.count_documents(q) <= 1:
        raise HTTPException(status_code=422, detail="Ajansın en az bir yöneticisi olmalı")
    await db.memberships.delete_one({"id": mid, "agency_id": aid})
    await _audit(user, aid, "membership", mid, "admin_removed", {"email": "•••"})
    return {"ok": True}


# ---------- Client workspaces (metadata only) ----------
@router.get("/agencies/{aid}/clients")
async def list_clients(aid: str, user: dict = Depends(require_platform_admin)):
    await _agency(aid)
    out = await db.clients.find({"agency_id": aid, "deleted_at": None},
                                {"_id": 0, "id": 1, "name": 1, "sector": 1, "status": 1, "created_at": 1}).sort("name", 1).to_list(1000)
    for c in out:
        c["client_users"] = await db.memberships.count_documents({"agency_id": aid, "client_id": c["id"], "side": "client",
                                                                 "status": {"$in": ["active", "invited"]}})
    return out


class PlatformClientIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    sector: Optional[str] = ""
    admin_email: Optional[EmailStr] = None


@router.post("/agencies/{aid}/clients")
async def create_client(aid: str, body: PlatformClientIn, user: dict = Depends(require_platform_admin)):
    await _agency(aid)
    doc = {"id": new_id(), "agency_id": aid, "name": body.name.strip(), "sector": body.sector or "", "contract_note": "",
           "account_owner_user_id": None, "team_user_ids": [], "sla": merge_sla(None), "internal_notes": "",
           "status": "active", "created_at": now_iso()}
    from routes_customers import customer_defaults
    doc.update(await customer_defaults(aid, body.sector))
    await db.clients.insert_one(dict(doc))
    await _audit(user, aid, "client", doc["id"], "created", {"name": doc["name"]})
    if body.admin_email:
        await _invite(user, aid, body.admin_email, "client_admin", "client", doc["id"])
    return {k: doc[k] for k in ("id", "name", "sector", "status", "created_at")}


async def _client(aid, cid):
    c = await db.clients.find_one({"agency_id": aid, "id": cid, "deleted_at": None}, {"_id": 0})
    if not c:
        raise nf()
    return c


@router.get("/agencies/{aid}/clients/{cid}/delete-summary")
async def client_summary(aid: str, cid: str, user: dict = Depends(require_platform_admin)):
    c = await _client(aid, cid)
    counts = await _owned_counts(aid, cid)
    counts["client_users"] = await db.memberships.count_documents({"agency_id": aid, "client_id": cid, "side": "client"})
    return {"id": cid, "name": c["name"], "counts": counts}


@router.delete("/agencies/{aid}/clients/{cid}")
async def delete_client(aid: str, cid: str, body: ConfirmIn, user: dict = Depends(require_platform_admin)):
    c = await _client(aid, cid)
    _check_name(body.confirm_name, c["name"], "Müşteri")
    summary = await purge_client(_actor(user, aid), c)
    return {"ok": True, "summary": summary}
