import csv
import io
import re
from datetime import date
from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse, Response
from openpyxl import Workbook
from pydantic import BaseModel, EmailStr, Field, field_validator

from core import db, now_iso, new_id, nf, forbidden, require, can, scope, get_scoped, audit, next_number
from blobstore import put_blob, get_blob, delete_blob
from sla import merge_sla

router = APIRouter(prefix="/api")

STATUSES = ["prospect", "negotiation", "onboarding", "active", "on_hold", "inactive", "lost", "archived"]
PRIORITIES = ["low", "normal", "high", "strategic", "vip"]
PRIORITY_RANK = {k: i for i, k in enumerate(PRIORITIES)}
SEGMENTS = {"active": ["active", "onboarding"], "prospect": ["prospect", "negotiation"],
            "inactive": ["on_hold", "inactive", "lost", "archived"]}
CONTACT_ROLES = ["primary_contact", "ceo", "c_level", "marketing_director", "marketing_manager", "project_manager",
                 "decision_maker", "content_approver", "financial_approver", "procurement", "accounting", "contract_rep",
                 "authorized_signatory", "legal_rep", "technical_rep", "other"]
DEFAULT_SETTINGS = {
    "code_prefix": None, "custom_statuses": [],
    "industries": ["Teknoloji", "Perakende", "Gıda & İçecek", "Kozmetik", "Lojistik", "Sağlık", "Finans", "Eğitim",
                   "Otomotiv", "Turizm", "Enerji", "İnşaat", "Üretim", "Medya", "Diğer"],
    "categories": ["Kurumsal", "KOBİ", "Girişim", "Kamu", "STK"],
    "tags": [], "sources": ["Referans", "Web sitesi", "Sosyal medya", "Etkinlik", "Teklif talebi", "Soğuk arama", "Diğer"],
    "currencies": ["TRY", "USD", "EUR", "GBP"],
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LIST_FIELDS = {"_id": 0, "sla": 0, "internal_notes": 0, "contract_note": 0}


def _date(v):
    if v in (None, ""):
        return None
    if not DATE_RE.match(v):
        raise ValueError("Tarih YYYY-AA-GG biçiminde olmalı")
    date.fromisoformat(v)
    return v


def _url(v):
    if v in (None, ""):
        return ""
    v = v.strip()
    if not re.match(r"^https?://[^\s]+\.[^\s]+$", v):
        raise ValueError("Geçersiz web adresi (https:// ile başlamalı)")
    return v


def _agency_only(p):
    if p["side"] != "agency":
        raise forbidden()


def _billing_reader(p):
    return p["side"] == "agency" and p["role"] in ("agency_admin", "account_manager")


async def get_settings(aid):
    s = await db.customer_settings.find_one({"agency_id": aid}, {"_id": 0}) or {}
    out = {**DEFAULT_SETTINGS, **{k: v for k, v in s.items() if k in DEFAULT_SETTINGS}}
    if not out["code_prefix"]:
        a = await db.agencies.find_one({"id": aid}, {"_id": 0, "name": 1}) or {}
        letters = re.sub(r"[^A-Za-z]", "", (a.get("name") or "MRC").translate(str.maketrans("ÇĞİÖŞÜçğıöşü", "CGIOSUcgiosu")))
        out["code_prefix"] = (letters[:3] or "MRC").upper()
    return out


# ---------- Models ----------
class CompanyIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    legal_name: Optional[str] = ""
    description: Optional[str] = Field("", max_length=4000)
    company_type: Optional[str] = ""
    customer_type: Optional[str] = ""
    industry: str = Field(min_length=1, max_length=80)
    sub_industry: Optional[str] = ""
    website: Optional[str] = ""
    employees: Optional[int] = Field(None, ge=0, le=10_000_000)
    company_size: Optional[Literal["micro", "small", "medium", "large", "enterprise", ""]] = ""
    revenue_range: Optional[str] = ""
    established_on: Optional[str] = None
    country: Optional[str] = ""
    city: Optional[str] = ""
    district: Optional[str] = ""
    postal_code: Optional[str] = ""
    address: Optional[str] = ""
    phone: Optional[str] = ""
    email: Optional[EmailStr] = None
    parent_company: Optional[str] = ""
    subsidiaries: List[str] = []
    acquisition_source: Optional[str] = ""
    referred_by: Optional[str] = ""
    acquired_on: Optional[str] = None
    lifecycle_status: str
    priority: Literal["low", "normal", "high", "strategic", "vip"] = "normal"
    category: Optional[str] = ""
    tags: List[str] = []
    internal_notes: Optional[str] = Field("", max_length=8000)
    account_owner_user_id: Optional[str] = None

    _d = field_validator("established_on", "acquired_on")(lambda cls, v: _date(v))
    _u = field_validator("website")(lambda cls, v: _url(v))


class CompanyPatch(CompanyIn):
    name: Optional[str] = Field(None, min_length=2, max_length=160)
    industry: Optional[str] = Field(None, min_length=1, max_length=80)
    lifecycle_status: Optional[str] = None
    priority: Optional[Literal["low", "normal", "high", "strategic", "vip"]] = None


class ContactIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    job_title: Optional[str] = ""
    department: Optional[str] = ""
    company_name: Optional[str] = ""
    email: Optional[EmailStr] = None
    email2: Optional[EmailStr] = None
    office_phone: Optional[str] = ""
    mobile_phone: Optional[str] = ""
    linkedin_url: Optional[str] = ""
    language: Optional[Literal["tr", "en", "de", "fr", "ar", "other", ""]] = "tr"
    channel: Optional[Literal["email", "phone", "whatsapp", "meeting", "portal", ""]] = "email"
    decision_authority: Optional[Literal["none", "influencer", "decision_maker", "final_approver", ""]] = "none"
    is_primary: bool = False
    status: Literal["active", "inactive"] = "active"
    portal_access: bool = False
    roles: List[str] = []
    internal_notes: Optional[str] = Field("", max_length=4000)

    _u = field_validator("linkedin_url")(lambda cls, v: _url(v))

    @field_validator("roles")
    @classmethod
    def _roles(cls, v):
        bad = [r for r in v if r not in CONTACT_ROLES]
        if bad:
            raise ValueError("Geçersiz kişi rolü")
        return list(dict.fromkeys(v))


class ContactPatch(ContactIn):
    first_name: Optional[str] = Field(None, min_length=1, max_length=80)
    last_name: Optional[str] = Field(None, min_length=1, max_length=80)
    is_primary: Optional[bool] = None
    status: Optional[Literal["active", "inactive"]] = None
    portal_access: Optional[bool] = None
    roles: Optional[List[str]] = None


class BillingIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    tax_id: Optional[str] = Field("", max_length=20)
    tax_office: Optional[str] = ""
    trade_registry_no: Optional[str] = ""
    vat_no: Optional[str] = ""
    country: Optional[str] = ""
    city: Optional[str] = ""
    address: Optional[str] = ""
    postal_code: Optional[str] = ""
    email: Optional[EmailStr] = None
    accounting_contact_name: Optional[str] = ""
    accounting_contact_email: Optional[EmailStr] = None
    accounting_contact_phone: Optional[str] = ""
    currency: str = "TRY"
    payment_method: Optional[Literal["bank_transfer", "credit_card", "direct_debit", "check", "other", ""]] = "bank_transfer"
    payment_terms: Optional[str] = ""
    po_required: bool = False
    e_invoice: Optional[str] = ""
    notes: Optional[str] = Field("", max_length=4000)
    is_default: bool = False

    @field_validator("tax_id")
    @classmethod
    def _tax(cls, v):
        if v and not re.fullmatch(r"\d{10,11}", v.strip()):
            raise ValueError("Vergi kimlik numarası 10 veya 11 haneli olmalı")
        return (v or "").strip()


class BillingPatch(BillingIn):
    company_name: Optional[str] = Field(None, min_length=2, max_length=200)
    currency: Optional[str] = None
    po_required: Optional[bool] = None
    is_default: Optional[bool] = None


class CustomerCreate(BaseModel):
    mode: Literal["quick", "advanced"] = "quick"
    company: CompanyIn
    contacts: List[ContactIn] = []
    billing: List[BillingIn] = []
    draft_id: Optional[str] = None


# ---------- helpers ----------
async def _validate_company(p, data, settings):
    st = data.get("lifecycle_status")
    if st is not None and st not in STATUSES + [s["key"] for s in settings["custom_statuses"]]:
        raise HTTPException(status_code=422, detail="Geçersiz müşteri durumu")
    owner = data.get("account_owner_user_id")
    if owner and not await db.memberships.find_one({"agency_id": p["agency_id"], "side": "agency", "status": "active", "user_id": owner}):
        raise HTTPException(status_code=422, detail="Müşteri sorumlusu ajans personeli olmalı")
    data["tags"] = list(dict.fromkeys(t.strip() for t in data.get("tags") or [] if t.strip()))[:30] if "tags" in data else data.get("tags")
    if "tags" not in data or data["tags"] is None:
        data.pop("tags", None)


def _check_currency(cur, settings):
    if cur is not None and cur not in settings["currencies"]:
        raise HTTPException(status_code=422, detail="Desteklenmeyen para birimi")


def _contact_doc(p, cid, body):
    d = body.model_dump()
    d.update({"id": new_id(), "agency_id": p["agency_id"], "client_id": cid, "full_name": f"{d['first_name']} {d['last_name']}".strip(),
              "photo_blob_id": None, "deleted_at": None, "created_at": now_iso(), "created_by": p["user_id"],
              "updated_at": now_iso(), "updated_by": p["user_id"]})
    return d


def _billing_doc(p, cid, body):
    d = body.model_dump()
    d.update({"id": new_id(), "agency_id": p["agency_id"], "client_id": cid, "deleted_at": None, "created_at": now_iso(),
              "created_by": p["user_id"], "updated_at": now_iso(), "updated_by": p["user_id"]})
    return d


async def _only_one(coll, aid, cid, field, keep_id):
    await db[coll].update_many({"agency_id": aid, "client_id": cid, field: True, "id": {"$ne": keep_id}}, {"$set": {field: False}})


async def _customer(p, cid):
    _agency_only(p)
    return await get_scoped(p, "clients", cid)


# ---------- Settings ----------
class SettingsIn(BaseModel):
    code_prefix: Optional[str] = Field(None, pattern=r"^[A-Z]{2,5}$")
    custom_statuses: Optional[List[dict]] = None
    industries: Optional[List[str]] = None
    categories: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    sources: Optional[List[str]] = None
    currencies: Optional[List[str]] = None


@router.get("/customer-settings")
async def read_settings(p: dict = Depends(require("client:read"))):
    _agency_only(p)
    return {**await get_settings(p["agency_id"]), "statuses": STATUSES, "priorities": PRIORITIES, "contact_roles": CONTACT_ROLES}


@router.put("/customer-settings")
async def write_settings(body: SettingsIn, p: dict = Depends(require("settings:manage"))):
    upd = {}
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is None:
            continue
        if k == "custom_statuses":
            clean = []
            for s in v[:20]:
                key = re.sub(r"[^a-z0-9_]", "", str(s.get("key", "")).lower())[:30]
                label = str(s.get("label", "")).strip()[:40]
                if key and label and key not in STATUSES:
                    clean.append({"key": key, "label": label})
            v = clean
        elif k == "currencies":
            v = list(dict.fromkeys(c.strip().upper() for c in v if re.fullmatch(r"[A-Za-z]{3}", c.strip())))
            if not v:
                raise HTTPException(status_code=422, detail="En az bir para birimi gerekli")
        elif k != "code_prefix":
            v = list(dict.fromkeys(x.strip()[:60] for x in v if x.strip()))[:200]
        upd[k] = v
    await db.customer_settings.update_one({"agency_id": p["agency_id"]}, {"$set": upd, "$setOnInsert": {"agency_id": p["agency_id"]}}, upsert=True)
    await audit(p, "customer_settings", p["agency_id"], "updated", None, {k: (v if k == "code_prefix" else len(v)) for k, v in upd.items()})
    return await read_settings(p)


# ---------- List / export ----------
SORTS = {"name": "name", "code": "code", "created_at": "created_at", "status": "lifecycle_status",
         "priority": "priority_rank", "city": "city", "acquired_on": "acquired_on", "industry": "industry"}


async def _list_query(p, q, segment, status, priority, industry, category, tag, owner, city):
    base = await scope(p, "clients")
    base["deleted_at"] = None
    if segment in SEGMENTS:
        base["lifecycle_status"] = {"$in": SEGMENTS[segment]}
    for field, val in (("lifecycle_status", status), ("priority", priority), ("industry", industry), ("category", category),
                       ("account_owner_user_id", owner), ("city", city)):
        if val:
            base[field] = {"$in": val.split(",")}
    if tag:
        base["tags"] = {"$in": tag.split(",")}
    if q:
        rx = {"$regex": re.escape(q.strip()[:80]), "$options": "i"}
        contact_ids = await db.customer_contacts.distinct("client_id", {"agency_id": p["agency_id"], "deleted_at": None,
                                                                        "$or": [{"full_name": rx}, {"email": rx}]})
        base["$or"] = [{"name": rx}, {"legal_name": rx}, {"code": rx}, {"city": rx}, {"tags": rx}, {"email": rx}, {"id": {"$in": contact_ids}}]
    return base


async def _enrich(p, items):
    ids = [c["id"] for c in items]
    prim = {c["client_id"]: c for c in await db.customer_contacts.find(
        {"agency_id": p["agency_id"], "client_id": {"$in": ids}, "is_primary": True, "deleted_at": None},
        {"_id": 0, "client_id": 1, "full_name": 1, "email": 1, "mobile_phone": 1}).to_list(1000)}
    owners = {u["user_id"]: u.get("name") for u in await db.users.find(
        {"user_id": {"$in": [c.get("account_owner_user_id") for c in items if c.get("account_owner_user_id")]}},
        {"_id": 0, "user_id": 1, "name": 1}).to_list(1000)}
    tasks = {r["_id"]: r["n"] for r in await db.tasks.aggregate([
        {"$match": {"agency_id": p["agency_id"], "client_id": {"$in": ids}, "deleted_at": None, "status": {"$nin": ["completed", "cancelled"]}}},
        {"$group": {"_id": "$client_id", "n": {"$sum": 1}}}]).to_list(None)}
    for c in items:
        pc = prim.get(c["id"]) or {}
        c["primary_contact_name"] = pc.get("full_name", "")
        c["primary_contact_email"] = pc.get("email") or ""
        c["account_owner_name"] = owners.get(c.get("account_owner_user_id"), "")
        c["has_logo"] = bool(c.pop("logo_blob_id", None))
        c["open_tasks"] = tasks.get(c["id"], 0)
    return items


@router.get("/customers")
async def list_customers(p: dict = Depends(require("client:read")), q: str = "", segment: str = "", status: str = "",
                         priority: str = "", industry: str = "", category: str = "", tag: str = "", owner: str = "", city: str = "",
                         sort: str = "name", order: Literal["asc", "desc"] = "asc",
                         page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100)):
    _agency_only(p)
    query = await _list_query(p, q, segment, status, priority, industry, category, tag, owner, city)
    total = await db.clients.count_documents(query)
    cur = db.clients.find(query, LIST_FIELDS).sort(SORTS.get(sort, "name"), 1 if order == "asc" else -1).skip((page - 1) * page_size).limit(page_size)
    items = await _enrich(p, await cur.to_list(page_size))
    base = {**(await scope(p, "clients")), "deleted_at": None}
    by_status = {r["_id"]: r["n"] for r in await db.clients.aggregate([{"$match": base}, {"$group": {"_id": "$lifecycle_status", "n": {"$sum": 1}}}]).to_list(None)}
    counts = {k: sum(by_status.get(s, 0) for s in v) for k, v in SEGMENTS.items()}
    counts["all"] = sum(by_status.values())
    drafts = await db.customer_drafts.count_documents({"agency_id": p["agency_id"]}) if can(p, "client:manage") else 0
    return {"items": items, "total": total, "page": page, "page_size": page_size, "segment_counts": counts, "drafts": drafts}


EXPORT_COLS = [("code", "Müşteri Kodu"), ("name", "Firma"), ("legal_name", "Ticari Ünvan"), ("lifecycle_status", "Durum"),
               ("priority", "Öncelik"), ("industry", "Sektör"), ("category", "Kategori"), ("tags", "Etiketler"),
               ("city", "Şehir"), ("country", "Ülke"), ("website", "Web"), ("phone", "Telefon"), ("email", "E-posta"),
               ("primary_contact_name", "Ana Yetkili"), ("primary_contact_email", "Ana Yetkili E-posta"),
               ("account_owner_name", "Müşteri Sorumlusu"), ("acquisition_source", "Kazanım Kaynağı"),
               ("acquired_on", "Kazanım Tarihi"), ("open_tasks", "Açık Görev"), ("created_at", "Oluşturulma")]


def _safe_cell(v):
    if isinstance(v, list):
        v = ", ".join(map(str, v))
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        v = "'" + v
    return v if v is not None else ""


@router.get("/customers/export")
async def export_customers(p: dict = Depends(require("client:read")), format: Literal["csv", "xlsx"] = "csv", q: str = "",
                           segment: str = "", status: str = "", priority: str = "", industry: str = "", category: str = "",
                           tag: str = "", owner: str = "", city: str = "", columns: str = ""):
    _agency_only(p)
    query = await _list_query(p, q, segment, status, priority, industry, category, tag, owner, city)
    items = await _enrich(p, await db.clients.find(query, LIST_FIELDS).sort("name", 1).to_list(5000))
    wanted = [c for c in EXPORT_COLS if not columns or c[0] in columns.split(",")] or EXPORT_COLS
    rows = [[_safe_cell(it.get(k)) for k, _ in wanted] for it in items]
    await audit(p, "client", "export", "customers_exported", None, {"format": format, "rows": len(rows)})
    stamp = now_iso()[:10]
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([h for _, h in wanted])
        w.writerows(rows)
        return Response(content="\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="musteriler_{stamp}.csv"'})
    wb = Workbook()
    ws = wb.active
    ws.title = "Müşteriler"
    ws.append([h for _, h in wanted])
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"
    out = io.BytesIO()
    wb.save(out)
    return Response(content=out.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="musteriler_{stamp}.xlsx"'})


# ---------- Create / read / update ----------
@router.post("/customers")
async def create_customer(body: CustomerCreate, p: dict = Depends(require("client:manage"))):
    settings = await get_settings(p["agency_id"])
    company = body.company.model_dump()
    await _validate_company(p, company, settings)
    for b in body.billing:
        _check_currency(b.currency, settings)
    seq = await next_number(p["agency_id"], "customer_code", settings["code_prefix"])
    owner = company.get("account_owner_user_id")
    doc = {**company, "id": new_id(), "agency_id": p["agency_id"], "code": seq, "sector": company["industry"],
           "priority_rank": PRIORITY_RANK[company["priority"]], "registration_mode": body.mode, "logo_blob_id": None,
           "contract_note": "", "team_user_ids": [owner] if owner else [], "sla": merge_sla(None), "status": "active",
           "deleted_at": None, "created_at": now_iso(), "created_by": p["user_id"], "updated_at": now_iso(), "updated_by": p["user_id"]}
    await db.clients.insert_one(dict(doc))
    contacts = [_contact_doc(p, doc["id"], c) for c in body.contacts]
    if contacts and not any(c["is_primary"] for c in contacts):
        contacts[0]["is_primary"] = True
    seen = False
    for c in contacts:
        c["is_primary"], seen = (c["is_primary"] and not seen), seen or c["is_primary"]
    billing = [_billing_doc(p, doc["id"], b) for b in body.billing]
    if billing and not any(b["is_default"] for b in billing):
        billing[0]["is_default"] = True
    seen = False
    for b in billing:
        b["is_default"], seen = (b["is_default"] and not seen), seen or b["is_default"]
    if contacts:
        await db.customer_contacts.insert_many([dict(c) for c in contacts])
    if billing:
        await db.customer_billing_entities.insert_many([dict(b) for b in billing])
    if body.draft_id:
        await db.customer_drafts.delete_one({"id": body.draft_id, "agency_id": p["agency_id"]})
    await audit(p, "client", doc["id"], "created", None, {"name": doc["name"], "code": seq, "mode": body.mode,
                                                         "contacts": len(contacts), "billing": len(billing)})
    return {"id": doc["id"], "code": seq}


@router.get("/customers/{cid}")
async def get_customer(cid: str, p: dict = Depends(require("client:read"))):
    c = await _customer(p, cid)
    c.pop("_id", None)
    c["has_logo"] = bool(c.get("logo_blob_id"))
    aid = p["agency_id"]
    contacts = await db.customer_contacts.find({"agency_id": aid, "client_id": cid, "deleted_at": None}, {"_id": 0}).sort(
        [("is_primary", -1), ("full_name", 1)]).to_list(500)
    billing = await db.customer_billing_entities.find({"agency_id": aid, "client_id": cid, "deleted_at": None}, {"_id": 0}).sort(
        "is_default", -1).to_list(100) if _billing_reader(p) else None
    q = {"agency_id": aid, "client_id": cid, "deleted_at": None}
    stats = {
        "active_projects": await db.projects.count_documents({**q, "status": "active"}),
        "open_tasks": await db.tasks.count_documents({**q, "status": {"$nin": ["completed", "cancelled"]}}),
        "overdue_tasks": await db.tasks.count_documents({**q, "status": {"$nin": ["completed", "cancelled"]}, "due_at": {"$lt": now_iso(), "$ne": None}}),
        "open_requests": await db.requests.count_documents({"agency_id": aid, "client_id": cid, "status": {"$in": ["submitted", "triaged", "accepted", "clarification_needed", "linked_to_task"]}}),
        "pending_approvals": await db.approval_cycles.count_documents({"agency_id": aid, "client_id": cid, "status": {"$in": ["pending", "in_review"]}}),
        "portal_users": await db.memberships.count_documents({"agency_id": aid, "client_id": cid, "side": "client", "status": {"$in": ["active", "invited"]}}),
    }
    ref_ids = [cid] + [x["id"] for x in contacts] + [b["id"] for b in billing or []]
    activity = await db.audit_events.find({"agency_id": aid, "entity_id": {"$in": ref_ids}},
                                          {"_id": 0, "old": 0}).sort("at", -1).to_list(25)
    owner = await db.users.find_one({"user_id": c.get("account_owner_user_id")}, {"_id": 0, "name": 1}) if c.get("account_owner_user_id") else None
    c["account_owner_name"] = (owner or {}).get("name", "")
    return {"customer": c, "contacts": contacts, "billing": billing, "billing_visible": billing is not None,
            "stats": stats, "activity": activity}


@router.patch("/customers/{cid}")
async def update_customer(cid: str, body: CompanyPatch, p: dict = Depends(require("client:manage"))):
    c = await _customer(p, cid)
    upd = body.model_dump(exclude_unset=True)
    for k in ("name", "industry", "lifecycle_status", "priority"):
        if k in upd and upd[k] is None:
            upd.pop(k)
    await _validate_company(p, upd, await get_settings(p["agency_id"]))
    if not upd:
        return {"ok": True}
    if "industry" in upd:
        upd["sector"] = upd["industry"]
    if "priority" in upd:
        upd["priority_rank"] = PRIORITY_RANK[upd["priority"]]
    if upd.get("account_owner_user_id"):
        await db.clients.update_one({"id": cid, "agency_id": p["agency_id"]}, {"$addToSet": {"team_user_ids": upd["account_owner_user_id"]}})
    upd.update({"updated_at": now_iso(), "updated_by": p["user_id"]})
    await db.clients.update_one({"id": cid, "agency_id": p["agency_id"]}, {"$set": upd})
    changed = {k: v for k, v in upd.items() if k not in ("updated_at", "updated_by", "internal_notes")}
    action = "status_changed" if "lifecycle_status" in upd and upd["lifecycle_status"] != c.get("lifecycle_status") else "updated"
    await audit(p, "client", cid, action, {k: c.get(k) for k in changed}, changed)
    return {"ok": True}


# ---------- Images (logo / contact photo) ----------
IMAGE_SIGS = {b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg", b"RIFF": "image/webp"}


async def _read_image(file: UploadFile):
    data = await file.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Görsel en fazla 2 MB olabilir")
    for sig, mime in IMAGE_SIGS.items():
        if data.startswith(sig) and (mime != "image/webp" or data[8:12] == b"WEBP"):
            return data, mime
    raise HTTPException(status_code=415, detail="Yalnızca PNG, JPG veya WEBP görsel yüklenebilir")


async def _set_image(p, coll, rid, cid, file, kind):
    data, mime = await _read_image(file)
    doc = await db[coll].find_one({"id": rid, "agency_id": p["agency_id"]}, {"_id": 0, "logo_blob_id": 1, "photo_blob_id": 1})
    field = "logo_blob_id" if coll == "clients" else "photo_blob_id"
    blob = await put_blob(data, file.filename or kind, mime, agency_id=p["agency_id"], client_id=cid, kind=kind, ref_id=rid)
    await db[coll].update_one({"id": rid, "agency_id": p["agency_id"]}, {"$set": {field: blob["blob_id"], "updated_at": now_iso()}})
    if doc and doc.get(field):
        await delete_blob(doc[field], p["agency_id"])
    await audit(p, "client" if coll == "clients" else "customer_contact", rid, f"{kind}_uploaded", None, {"size": blob["size_bytes"]})
    return {"ok": True}


async def _get_image(p, coll, rid):
    doc = await db[coll].find_one({"id": rid, "agency_id": p["agency_id"]}, {"_id": 0, "logo_blob_id": 1, "photo_blob_id": 1})
    bid = (doc or {}).get("logo_blob_id") or (doc or {}).get("photo_blob_id")
    if not bid:
        raise nf()
    data, mime = await get_blob(bid, p["agency_id"])
    if data is None:
        raise nf()
    return Response(content=data, media_type=mime, headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.post("/customers/{cid}/logo")
async def upload_logo(cid: str, file: UploadFile = File(...), p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    return await _set_image(p, "clients", cid, cid, file, "logo")


@router.get("/customers/{cid}/logo")
async def read_logo(cid: str, p: dict = Depends(require("client:read"))):
    await _customer(p, cid)
    return await _get_image(p, "clients", cid)


async def _contact(p, cid, ctid):
    doc = await db.customer_contacts.find_one({"agency_id": p["agency_id"], "client_id": cid, "id": ctid, "deleted_at": None}, {"_id": 0})
    if not doc:
        raise nf()
    return doc


@router.post("/customers/{cid}/contacts/{ctid}/photo")
async def upload_photo(cid: str, ctid: str, file: UploadFile = File(...), p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    await _contact(p, cid, ctid)
    return await _set_image(p, "customer_contacts", ctid, cid, file, "photo")


@router.get("/customers/{cid}/contacts/{ctid}/photo")
async def read_photo(cid: str, ctid: str, p: dict = Depends(require("client:read"))):
    await _customer(p, cid)
    await _contact(p, cid, ctid)
    return await _get_image(p, "customer_contacts", ctid)


# ---------- Contacts ----------
@router.post("/customers/{cid}/contacts")
async def add_contact(cid: str, body: ContactIn, p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    d = _contact_doc(p, cid, body)
    if not await db.customer_contacts.count_documents({"agency_id": p["agency_id"], "client_id": cid, "deleted_at": None}):
        d["is_primary"] = True
    await db.customer_contacts.insert_one(dict(d))
    if d["is_primary"]:
        await _only_one("customer_contacts", p["agency_id"], cid, "is_primary", d["id"])
    await audit(p, "customer_contact", d["id"], "created", None, {"client_id": cid, "name": d["full_name"]})
    d.pop("_id", None)
    return d


@router.get("/customers/{cid}/contacts/{ctid}")
async def contact_profile(cid: str, ctid: str, p: dict = Depends(require("client:read"))):
    c = await _customer(p, cid)
    ct = await _contact(p, cid, ctid)
    member = None
    if ct.get("email"):
        member = await db.memberships.find_one({"agency_id": p["agency_id"], "client_id": cid, "side": "client", "email": ct["email"].lower(),
                                                "status": {"$in": ["active", "invited"]}}, {"_id": 0, "role": 1, "status": 1})
    activity = await db.audit_events.find({"agency_id": p["agency_id"], "entity_id": ctid}, {"_id": 0, "old": 0}).sort("at", -1).to_list(50)
    return {"contact": ct, "customer": {"id": c["id"], "name": c["name"], "code": c.get("code")}, "portal_membership": member, "activity": activity}


@router.patch("/customers/{cid}/contacts/{ctid}")
async def update_contact(cid: str, ctid: str, body: ContactPatch, p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    ct = await _contact(p, cid, ctid)
    upd = {k: v for k, v in body.model_dump(exclude_unset=True).items() if not (v is None and k in ("first_name", "last_name", "roles", "status", "is_primary", "portal_access"))}
    if not upd:
        return ct
    if "first_name" in upd or "last_name" in upd:
        upd["full_name"] = f"{upd.get('first_name', ct['first_name'])} {upd.get('last_name', ct['last_name'])}".strip()
    upd.update({"updated_at": now_iso(), "updated_by": p["user_id"]})
    await db.customer_contacts.update_one({"id": ctid, "agency_id": p["agency_id"]}, {"$set": upd})
    if upd.get("is_primary"):
        await _only_one("customer_contacts", p["agency_id"], cid, "is_primary", ctid)
    elif upd.get("is_primary") is False and ct.get("is_primary"):
        nxt = await db.customer_contacts.find_one({"agency_id": p["agency_id"], "client_id": cid, "deleted_at": None, "id": {"$ne": ctid}}, {"_id": 0, "id": 1})
        if nxt:
            await db.customer_contacts.update_one({"id": nxt["id"]}, {"$set": {"is_primary": True}})
    await audit(p, "customer_contact", ctid, "updated", None, {k: v for k, v in upd.items() if k not in ("internal_notes", "updated_at", "updated_by")})
    return await _contact(p, cid, ctid)


@router.delete("/customers/{cid}/contacts/{ctid}")
async def delete_contact(cid: str, ctid: str, p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    ct = await _contact(p, cid, ctid)
    await db.customer_contacts.update_one({"id": ctid, "agency_id": p["agency_id"]}, {"$set": {"deleted_at": now_iso(), "is_primary": False, "updated_by": p["user_id"]}})
    if ct.get("is_primary"):
        nxt = await db.customer_contacts.find_one({"agency_id": p["agency_id"], "client_id": cid, "deleted_at": None}, {"_id": 0, "id": 1})
        if nxt:
            await db.customer_contacts.update_one({"id": nxt["id"]}, {"$set": {"is_primary": True}})
    await audit(p, "customer_contact", ctid, "deleted", {"name": ct["full_name"]}, None)
    return {"ok": True}


# ---------- Billing entities ----------
def _require_billing(p):
    if not _billing_reader(p):
        raise forbidden()


@router.post("/customers/{cid}/billing")
async def add_billing(cid: str, body: BillingIn, p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    _check_currency(body.currency, await get_settings(p["agency_id"]))
    d = _billing_doc(p, cid, body)
    if not await db.customer_billing_entities.count_documents({"agency_id": p["agency_id"], "client_id": cid, "deleted_at": None}):
        d["is_default"] = True
    await db.customer_billing_entities.insert_one(dict(d))
    if d["is_default"]:
        await _only_one("customer_billing_entities", p["agency_id"], cid, "is_default", d["id"])
    await audit(p, "customer_billing", d["id"], "created", None, {"client_id": cid, "company_name": d["company_name"]})
    d.pop("_id", None)
    return d


@router.patch("/customers/{cid}/billing/{bid}")
async def update_billing(cid: str, bid: str, body: BillingPatch, p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    q = {"agency_id": p["agency_id"], "client_id": cid, "id": bid, "deleted_at": None}
    if not await db.customer_billing_entities.find_one(q, {"_id": 1}):
        raise nf()
    upd = {k: v for k, v in body.model_dump(exclude_unset=True).items() if not (v is None and k in ("company_name", "currency", "po_required", "is_default"))}
    if "currency" in upd:
        _check_currency(upd["currency"], await get_settings(p["agency_id"]))
    upd.update({"updated_at": now_iso(), "updated_by": p["user_id"]})
    await db.customer_billing_entities.update_one(q, {"$set": upd})
    if upd.get("is_default"):
        await _only_one("customer_billing_entities", p["agency_id"], cid, "is_default", bid)
    await audit(p, "customer_billing", bid, "updated", None, {k: v for k, v in upd.items() if k not in ("updated_at", "updated_by", "notes")})
    return await db.customer_billing_entities.find_one(q, {"_id": 0})


@router.delete("/customers/{cid}/billing/{bid}")
async def delete_billing(cid: str, bid: str, p: dict = Depends(require("client:manage"))):
    await _customer(p, cid)
    r = await db.customer_billing_entities.update_one({"agency_id": p["agency_id"], "client_id": cid, "id": bid, "deleted_at": None},
                                                      {"$set": {"deleted_at": now_iso(), "is_default": False, "updated_by": p["user_id"]}})
    if not r.matched_count:
        raise nf()
    await audit(p, "customer_billing", bid, "deleted", None, None)
    return {"ok": True}


# ---------- Drafts ----------
class DraftIn(BaseModel):
    mode: Literal["quick", "advanced"] = "advanced"
    step: int = Field(0, ge=0, le=20)
    data: dict


def _draft_title(data):
    return (((data or {}).get("company") or {}).get("name") or "").strip()[:160] or "Adsız taslak"


@router.get("/customer-drafts")
async def list_drafts(p: dict = Depends(require("client:manage"))):
    return await db.customer_drafts.find({"agency_id": p["agency_id"]}, {"_id": 0, "data": 0}).sort("updated_at", -1).to_list(200)


@router.get("/customer-drafts/{did}")
async def get_draft(did: str, p: dict = Depends(require("client:manage"))):
    d = await db.customer_drafts.find_one({"agency_id": p["agency_id"], "id": did}, {"_id": 0})
    if not d:
        raise nf()
    return d


async def _check_draft_size(body):
    import json
    if len(json.dumps(body.data, default=str)) > 200_000:
        raise HTTPException(status_code=413, detail="Taslak çok büyük")


@router.post("/customer-drafts")
async def create_draft(body: DraftIn, p: dict = Depends(require("client:manage"))):
    await _check_draft_size(body)
    d = {"id": new_id(), "agency_id": p["agency_id"], "mode": body.mode, "step": body.step, "data": body.data,
         "title": _draft_title(body.data), "created_by": p["user_id"], "created_by_name": p.get("name"),
         "created_at": now_iso(), "updated_at": now_iso()}
    await db.customer_drafts.insert_one(dict(d))
    return {"id": d["id"]}


@router.put("/customer-drafts/{did}")
async def save_draft(did: str, body: DraftIn, p: dict = Depends(require("client:manage"))):
    await _check_draft_size(body)
    r = await db.customer_drafts.update_one({"agency_id": p["agency_id"], "id": did},
                                            {"$set": {"mode": body.mode, "step": body.step, "data": body.data,
                                                      "title": _draft_title(body.data), "updated_at": now_iso()}})
    if not r.matched_count:
        raise nf()
    return {"id": did}


@router.delete("/customer-drafts/{did}")
async def delete_draft(did: str, p: dict = Depends(require("client:manage"))):
    r = await db.customer_drafts.delete_one({"agency_id": p["agency_id"], "id": did})
    if not r.deleted_count:
        raise nf()
    return {"ok": True}


# ---------- Saved list views (per user) ----------
class ViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    filters: dict = {}
    columns: List[str] = []
    view_mode: Literal["table", "cards"] = "table"
    sort: str = "name"
    order: Literal["asc", "desc"] = "asc"


@router.get("/customer-views")
async def list_views(p: dict = Depends(require("client:read"))):
    _agency_only(p)
    return await db.customer_views.find({"agency_id": p["agency_id"], "user_id": p["user_id"]}, {"_id": 0}).sort("name", 1).to_list(100)


@router.post("/customer-views")
async def create_view(body: ViewIn, p: dict = Depends(require("client:read"))):
    _agency_only(p)
    allowed = {"q", "segment", "status", "priority", "industry", "category", "tag", "owner", "city"}
    d = {**body.model_dump(), "filters": {k: str(v)[:200] for k, v in body.filters.items() if k in allowed},
         "id": new_id(), "agency_id": p["agency_id"], "user_id": p["user_id"], "created_at": now_iso()}
    await db.customer_views.insert_one(dict(d))
    d.pop("_id", None)
    return d


@router.delete("/customer-views/{vid}")
async def delete_view(vid: str, p: dict = Depends(require("client:read"))):
    r = await db.customer_views.delete_one({"agency_id": p["agency_id"], "user_id": p["user_id"], "id": vid})
    if not r.deleted_count:
        raise nf()
    return {"ok": True}


# ---------- Migration (idempotent, non-destructive) ----------
async def customer_defaults(agency_id, sector=""):
    s = await get_settings(agency_id)
    return {"code": await next_number(agency_id, "customer_code", s["code_prefix"]), "lifecycle_status": "active",
            "industry": sector or "", "priority": "normal", "priority_rank": PRIORITY_RANK["normal"], "tags": [], "deleted_at": None}


async def migrate_customers_v1():
    mig = "customer360_v1"
    if await db.schema_migrations.find_one({"id": mig}):
        return
    async for c in db.clients.find({"code": {"$exists": False}}, {"_id": 0, "id": 1, "agency_id": 1, "status": 1, "sector": 1, "created_at": 1}).sort("created_at", 1):
        s = await get_settings(c["agency_id"])
        await db.clients.update_one({"id": c["id"], "code": {"$exists": False}}, {"$set": {
            "code": await next_number(c["agency_id"], "customer_code", s["code_prefix"]),
            "lifecycle_status": "active" if c.get("status", "active") == "active" else "inactive",
            "industry": c.get("sector") or "", "priority": "normal", "priority_rank": PRIORITY_RANK["normal"], "tags": []}})
    await db.clients.update_many({"deleted_at": {"$exists": False}}, {"$set": {"deleted_at": None}})
    await db.schema_migrations.insert_one({"id": mig, "applied_at": now_iso()})


async def customer_indexes():
    await db.clients.create_index([("agency_id", 1), ("code", 1)], unique=True, partialFilterExpression={"code": {"$type": "string"}})
    await db.clients.create_index([("agency_id", 1), ("lifecycle_status", 1), ("name", 1)])
    for coll in ("customer_contacts", "customer_billing_entities"):
        await db[coll].create_index([("agency_id", 1), ("client_id", 1), ("deleted_at", 1)])
        await db[coll].create_index([("agency_id", 1), ("id", 1)], unique=True)
    await db.customer_contacts.create_index([("agency_id", 1), ("email", 1)])
    await db.customer_drafts.create_index([("agency_id", 1), ("updated_at", -1)])
    await db.customer_views.create_index([("agency_id", 1), ("user_id", 1)])
    await db.customer_settings.create_index("agency_id", unique=True)
    await db["blobs.files"].create_index([("metadata.agency_id", 1), ("metadata.client_id", 1)])
