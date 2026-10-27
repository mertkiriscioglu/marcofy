import hashlib
import asyncio
from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Response
from pydantic import BaseModel
from pymongo import ReturnDocument

from core import (db, now_iso, new_id, nf, forbidden, can, require, principal, get_scoped, list_scoped, get_entity,
                  audit, notify, put_object, get_object, APP_NAME, projection, next_number)

router = APIRouter(prefix="/api")

TASK_STATUSES = ["backlog", "planned", "in_progress", "internal_review", "client_review", "completed", "blocked", "cancelled"]
TRANSITIONS = {
    "backlog": {"planned", "in_progress", "blocked", "cancelled"},
    "planned": {"backlog", "in_progress", "blocked", "cancelled"},
    "in_progress": {"planned", "internal_review", "blocked", "cancelled"},
    "internal_review": {"in_progress", "client_review", "completed", "blocked"},
    "client_review": {"in_progress", "completed", "blocked"},
    "blocked": {"backlog", "planned", "in_progress", "cancelled"},
    "completed": {"in_progress"},
    "cancelled": {"backlog"},
}
LIMITED_FIELDS = {"status", "description", "internal_notes", "tags", "version"}


class TaskIn(BaseModel):
    project_id: str
    title: str
    description: Optional[str] = ""
    parent_task_id: Optional[str] = None
    assignee_id: Optional[str] = None
    status: Literal["backlog", "planned", "in_progress"] = "backlog"
    priority: Literal["P1", "P2", "P3", "P4"] = "P3"
    due_at: Optional[str] = None
    tags: List[str] = []
    visibility: Literal["internal", "client"] = "internal"
    internal_notes: Optional[str] = ""
    requires_approval: bool = False
    content_item_id: Optional[str] = None
    estimate_hours: Optional[float] = None
    dependencies: List[str] = []


class TaskPatch(BaseModel):
    version: int
    title: Optional[str] = None
    description: Optional[str] = None
    assignee_id: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[Literal["P1", "P2", "P3", "P4"]] = None
    due_at: Optional[str] = None
    tags: Optional[List[str]] = None
    visibility: Optional[Literal["internal", "client"]] = None
    internal_notes: Optional[str] = None
    requires_approval: Optional[bool] = None
    content_item_id: Optional[str] = None
    estimate_hours: Optional[float] = None
    dependencies: Optional[List[str]] = None


async def _check_assignee(agency_id, uid):
    if uid and not await db.memberships.find_one({"agency_id": agency_id, "side": "agency", "status": "active", "user_id": uid}):
        raise HTTPException(status_code=422, detail="Atanan kişi aktif ajans personeli olmalı")


async def create_task_doc(p, data: dict, request_id=None):
    proj = await get_scoped(p, "projects", data["project_id"])
    await _check_assignee(p["agency_id"], data.get("assignee_id"))
    if data.get("parent_task_id"):
        par = await get_scoped(p, "tasks", data["parent_task_id"])
        if par["project_id"] != proj["id"]:
            raise HTTPException(status_code=422, detail="Üst görev aynı projede olmalı")
    if data.get("content_item_id"):
        ci = await get_scoped(p, "content_items", data["content_item_id"])
        if ci["client_id"] != proj["client_id"]:
            raise HTTPException(status_code=422, detail="İçerik aynı müşteriye ait olmalı")
    for dep in data.get("dependencies", []):
        await get_scoped(p, "tasks", dep)
    doc = {**data, "id": new_id(), "agency_id": p["agency_id"], "client_id": proj["client_id"], "request_id": request_id,
           "created_by": p["user_id"], "created_at": now_iso(), "updated_at": now_iso(), "version": 1, "completed_at": None}
    doc["number"] = await next_number(p["agency_id"], "task", "GRV")
    await db.tasks.insert_one(dict(doc))
    await audit(p, "task", doc["id"], "created", None, {"title": doc["title"], "visibility": doc["visibility"], "assignee_id": doc.get("assignee_id")})
    if doc.get("assignee_id") and doc["assignee_id"] != p["user_id"]:
        await notify(p["agency_id"], [doc["assignee_id"]], "task.assigned", f"Yeni görev: {doc['title']}",
                     f"{doc['number']} size atandı.", f"/a/tasks?task={doc['id']}", dedupe=f"assign:{doc['id']}:{doc['assignee_id']}")
    doc.pop("_id", None)
    return doc


async def _names(agency_id):
    uids = [m["user_id"] for m in await db.memberships.find({"agency_id": agency_id, "user_id": {"$ne": None}}, {"_id": 0, "user_id": 1}).to_list(5000)]
    users = await db.users.find({"user_id": {"$in": uids}}, {"_id": 0, "user_id": 1, "name": 1, "email": 1}).to_list(5000)
    return {u["user_id"]: u.get("name") or u.get("email") for u in users}


@router.post("/tasks")
async def create_task(body: TaskIn, p: dict = Depends(require("task:create"))):
    return await create_task_doc(p, body.model_dump())


@router.get("/tasks")
async def list_tasks(client_id: Optional[str] = None, project_id: Optional[str] = None, status: Optional[str] = None,
                     assignee_id: Optional[str] = None, priority: Optional[str] = None, q: Optional[str] = None,
                     mine: bool = False, p: dict = Depends(require("task:read"))):
    extra = {"assignee_id": p["user_id"]} if mine else {}
    for k, v in (("client_id", client_id), ("project_id", project_id), ("status", status), ("assignee_id", assignee_id), ("priority", priority)):
        if v:
            extra[k] = v
    if q:
        import re
        extra["title"] = {"$regex": re.escape(q), "$options": "i"}
    items = await list_scoped(p, "tasks", extra, sort=("created_at", -1), limit=1000)
    names = await _names(p["agency_id"])
    for t in items:
        t["assignee_name"] = names.get(t.get("assignee_id"))
    return items


@router.get("/tasks/{tid}")
async def get_task(tid: str, p: dict = Depends(require("task:read"))):
    t = await get_scoped(p, "tasks", tid)
    names = await _names(p["agency_id"])
    t["assignee_name"] = names.get(t.get("assignee_id"))
    t["subtasks"] = await list_scoped(p, "tasks", {"parent_task_id": tid}, sort=("created_at", 1))
    pr = await db.projects.find_one({"id": t["project_id"], "agency_id": p["agency_id"]}, {"_id": 0, "name": 1})
    c = await db.clients.find_one({"id": t["client_id"], "agency_id": p["agency_id"]}, {"_id": 0, "name": 1})
    t["project_name"], t["client_name"] = (pr or {}).get("name"), (c or {}).get("name")
    return t


async def apply_task_update(p, t, upd):
    """Optimistic-locked update; upd must contain 'version'."""
    version = upd.pop("version")
    if "status" in upd and upd["status"] != t["status"]:
        if upd["status"] not in TRANSITIONS.get(t["status"], set()):
            raise HTTPException(status_code=409, detail=f"Geçersiz durum geçişi: {t['status']} → {upd['status']}")
        if upd["status"] == "completed":
            if t.get("requires_approval") or upd.get("requires_approval"):
                ci_id = upd.get("content_item_id") or t.get("content_item_id")
                ci = ci_id and await db.content_items.find_one({"id": ci_id, "agency_id": p["agency_id"]}, {"_id": 0, "status": 1})
                if not ci or ci["status"] != "approved":
                    raise HTTPException(status_code=409, detail="Bu görev müşteri onayı olmadan tamamlanamaz")
            upd["completed_at"] = now_iso()
    if "assignee_id" in upd:
        await _check_assignee(p["agency_id"], upd["assignee_id"])
    if upd.get("content_item_id"):
        ci = await get_scoped(p, "content_items", upd["content_item_id"])
        if ci["client_id"] != t["client_id"]:
            raise HTTPException(status_code=422, detail="İçerik aynı müşteriye ait olmalı")
    for dep in upd.get("dependencies") or []:
        await get_scoped(p, "tasks", dep)
    upd["updated_at"] = now_iso()
    new = await db.tasks.find_one_and_update({"id": t["id"], "agency_id": p["agency_id"], "version": version},
                                             {"$set": upd, "$inc": {"version": 1}},
                                             projection=projection(p, "tasks"), return_document=ReturnDocument.AFTER)
    if not new:
        raise HTTPException(status_code=409, detail="Bu görev başka biri tarafından güncellendi. Sayfayı yenileyin.")
    changed = {k: v for k, v in upd.items() if k != "updated_at" and t.get(k) != v}
    action = "visibility_changed" if "visibility" in changed else ("status_changed" if "status" in changed else "updated")
    if "priority" in changed:
        action = "priority_changed"
    await audit(p, "task", t["id"], action, {k: t.get(k) for k in changed}, changed)
    if changed.get("assignee_id") and changed["assignee_id"] != p["user_id"]:
        await notify(p["agency_id"], [changed["assignee_id"]], "task.assigned", f"Görev atandı: {new['title']}",
                     f"{new.get('number', '')} size atandı.", f"/a/tasks?task={t['id']}", dedupe=f"assign:{t['id']}:{changed['assignee_id']}:{new['version']}")
    return {k: v for k, v in new.items() if k != "_id"}


@router.patch("/tasks/{tid}")
async def update_task(tid: str, body: TaskPatch, p: dict = Depends(require("task:update"))):
    t = await get_scoped(p, "tasks", tid)
    upd = body.model_dump(exclude_unset=True)
    if not can(p, "task:update_all"):
        bad = set(upd) - LIMITED_FIELDS
        if bad:
            raise forbidden("Bu alanları güncelleme yetkiniz yok: " + ", ".join(sorted(bad)))
    return await apply_task_update(p, t, upd)


@router.delete("/tasks/{tid}")
async def delete_task(tid: str, p: dict = Depends(require("task:delete"))):
    t = await get_scoped(p, "tasks", tid)
    await db.tasks.update_one({"id": tid, "agency_id": p["agency_id"]}, {"$set": {"deleted_at": now_iso(), "deleted_by": p["user_id"]}})
    await audit(p, "task", tid, "deleted", {"title": t["title"]}, None)
    return {"ok": True}


# ---------- Comments ----------
class CommentIn(BaseModel):
    entity_type: Literal["task", "request", "content_item", "campaign"]
    entity_id: str
    body: str
    visibility: Literal["internal", "client"] = "client"


@router.get("/comments")
async def list_comments(entity_type: str, entity_id: str, p: dict = Depends(principal)):
    await get_entity(p, entity_type, entity_id)
    q = {"agency_id": p["agency_id"], "entity_type": entity_type, "entity_id": entity_id}
    if p["side"] == "client":
        q["visibility"] = "client"
    return await db.comments.find(q, {"_id": 0}).sort("created_at", 1).to_list(500)


@router.post("/comments")
async def add_comment(body: CommentIn, p: dict = Depends(require("comment:create"))):
    ent = await get_entity(p, body.entity_type, body.entity_id)
    vis = "client" if p["side"] == "client" else body.visibility
    if vis == "internal" and not can(p, "comment:internal"):
        raise forbidden()
    if not body.body.strip():
        raise HTTPException(status_code=422, detail="Yorum boş olamaz")
    doc = {"id": new_id(), "agency_id": p["agency_id"], "client_id": ent.get("client_id"), "entity_type": body.entity_type,
           "entity_id": body.entity_id, "author_id": p["user_id"], "author_name": p.get("name") or p["email"],
           "author_side": p["side"], "visibility": vis, "body": body.body.strip(), "created_at": now_iso()}
    await db.comments.insert_one(dict(doc))
    if p["side"] == "client":
        from core import staff_for_client
        rec = await staff_for_client(p["agency_id"], ent["client_id"])
        if ent.get("assignee_id"):
            rec.append(ent["assignee_id"])
        await notify(p["agency_id"], [u for u in rec if u != p["user_id"]], "comment.client", "Müşteriden yeni yorum",
                     f"{ent.get('title', '')}: {doc['body'][:120]}", "/a/overview", email=False)
    return doc


# ---------- Files (private storage, authorized download) ----------
ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp", "pdf", "svg", "mp4", "mov", "psd", "ai", "zip", "doc", "docx",
               "xls", "xlsx", "csv", "txt", "ppt", "pptx"}
MAX_BYTES = 25 * 1024 * 1024


async def store_file(p, upload: UploadFile, entity_type, entity, visibility):
    ext = upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=422, detail="Desteklenmeyen dosya türü")
    data = await upload.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Dosya 25 MB sınırını aşıyor")
    if not data:
        raise HTTPException(status_code=422, detail="Dosya boş")
    path = f"{APP_NAME}/{p['agency_id']}/{new_id()}.{ext}"
    mime = upload.content_type or "application/octet-stream"
    try:
        res = await asyncio.to_thread(put_object, path, data, mime)
    except Exception as e:
        __import__("logging").getLogger("blacklion").error(f"storage put failed: {e}")
        raise HTTPException(status_code=502, detail="Dosya depolama geçici olarak yanıt vermiyor, lütfen tekrar deneyin")
    doc = {"id": new_id(), "agency_id": p["agency_id"], "client_id": entity.get("client_id"), "entity_type": entity_type,
           "entity_id": entity["id"], "visibility": visibility, "storage_path": res["path"], "filename": upload.filename,
           "mime_type": mime, "size_bytes": len(data), "checksum": hashlib.sha256(data).hexdigest(),
           "uploader_id": p["user_id"], "uploader_name": p.get("name") or p["email"], "is_deleted": False, "created_at": now_iso()}
    await db.files.insert_one(dict(doc))
    doc.pop("storage_path")
    return doc


@router.post("/files")
async def upload_file(file: UploadFile = File(...), entity_type: str = Form(...), entity_id: str = Form(...),
                      visibility: str = Form("internal"), p: dict = Depends(require("file:upload"))):
    ent = await get_entity(p, entity_type, entity_id)
    vis = "client" if p["side"] == "client" else ("client" if visibility == "client" else "internal")
    doc = await store_file(p, file, entity_type, ent, vis)
    await audit(p, "file", doc["id"], "uploaded", None, {"entity_type": entity_type, "entity_id": entity_id, "visibility": vis})
    return doc


@router.get("/files")
async def list_files(entity_type: str, entity_id: str, p: dict = Depends(principal)):
    await get_entity(p, entity_type, entity_id)
    q = {"agency_id": p["agency_id"], "entity_type": entity_type, "entity_id": entity_id, "is_deleted": False}
    if p["side"] == "client":
        q["visibility"] = "client"
    return await db.files.find(q, {"_id": 0, "storage_path": 0}).sort("created_at", -1).to_list(200)


@router.get("/files/{fid}/download")
async def download_file(fid: str, p: dict = Depends(principal)):
    f = await db.files.find_one({"id": fid, "agency_id": p["agency_id"], "is_deleted": False}, {"_id": 0})
    if not f or (p["side"] == "client" and f["visibility"] != "client"):
        raise nf()
    await get_entity(p, f["entity_type"], f["entity_id"])
    data, _ = await asyncio.to_thread(get_object, f["storage_path"])
    from urllib.parse import quote
    return Response(content=data, media_type=f["mime_type"],
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(f['filename'])}",
                             "Cache-Control": "private, no-store"})


@router.delete("/files/{fid}")
async def delete_file(fid: str, p: dict = Depends(require("file:upload"))):
    f = await db.files.find_one({"id": fid, "agency_id": p["agency_id"], "is_deleted": False}, {"_id": 0})
    if not f or (p["side"] == "client" and f["visibility"] != "client"):
        raise nf()
    await get_entity(p, f["entity_type"], f["entity_id"])
    if f["uploader_id"] != p["user_id"] and p["role"] not in ("agency_admin", "account_manager"):
        raise forbidden()
    await db.files.update_one({"id": fid}, {"$set": {"is_deleted": True, "deleted_at": now_iso()}})
    await audit(p, "file", fid, "deleted", None, None)
    return {"ok": True}
