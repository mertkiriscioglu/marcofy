import os
import re
import uuid
import asyncio
import logging
import ipaddress
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlparse
from datetime import datetime, timezone
from pathlib import Path

import httpx
import requests
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument

load_dotenv(Path(__file__).parent / ".env")

from clerk_auth import require_user  # noqa: E402

logger = logging.getLogger("blacklion")
client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]

ENV = "live" if os.environ.get("CLERK_PUBLISHABLE_KEY", "").startswith("pk_live_") else "preview"


def now():
    return datetime.now(timezone.utc)


def now_iso():
    return now().isoformat()


def new_id():
    return str(uuid.uuid4())


def parse_dt(v):
    if not v:
        return None
    d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def nf(detail="Bulunamadı"):
    return HTTPException(status_code=404, detail=detail)


def forbidden(detail="Bu işlem için yetkiniz yok"):
    return HTTPException(status_code=403, detail=detail)


# ---------- Roles & permissions ----------
AGENCY_ROLES = ["agency_admin", "account_manager", "specialist", "freelancer"]
CLIENT_ROLES = ["client_admin", "client_approver", "client_contributor"]
RANK = {"agency_admin": 10, "account_manager": 8, "specialist": 5, "freelancer": 2,
        "client_admin": 6, "client_approver": 4, "client_contributor": 3}

_ALL = {"client:manage", "client:read", "member:invite_agency", "member:invite_client", "member:read",
        "project:manage", "project:read", "task:create", "task:update", "task:update_all", "task:read", "task:delete",
        "request:create", "request:triage", "request:read", "approval:request", "approval:read",
        "content:manage", "content:read", "campaign:manage", "campaign:read", "report:read", "audit:read",
        "settings:manage", "file:upload", "comment:create", "comment:internal", "search", "approval:internal", "ai:use"}

PERMS = {
    "agency_admin": _ALL,
    "account_manager": _ALL - {"client:manage", "member:invite_agency", "audit:read", "settings:manage"},
    "specialist": {"client:read", "member:read", "project:read", "task:create", "task:update", "task:read",
                   "request:read", "approval:request", "approval:read", "content:manage", "content:read",
                   "campaign:read", "file:upload", "comment:create", "comment:internal", "search", "ai:use"},
    "freelancer": {"member:read", "task:read", "task:update", "file:upload", "comment:create", "comment:internal"},
    "client_admin": {"member:invite_client", "member:read", "project:read", "task:read", "request:create",
                     "request:read", "approval:decide", "approval:read", "content:read", "campaign:read",
                     "file:upload", "comment:create", "search"},
    "client_approver": {"project:read", "task:read", "request:read", "approval:decide", "approval:read",
                        "content:read", "campaign:read", "comment:create", "search"},
    "client_contributor": {"project:read", "task:read", "request:create", "request:read", "approval:read",
                           "content:read", "campaign:read", "file:upload", "comment:create", "search"},
}

# Fields never returned to client-side users (enforced in the Mongo projection).
CLIENT_HIDDEN = {
    "tasks": ["internal_notes", "estimate_hours", "cost"],
    "requests": ["internal_notes", "assignee_id", "triage_note"],
    "projects": ["internal_notes", "budget", "member_ids"],
    "campaigns": ["internal_notes", "budget"],
    "content_items": ["internal_notes", "internal_reviews", "internal_approved_version_id"],
    "clients": ["team_user_ids", "internal_notes"],
}


def projection(p, coll):
    proj = {"_id": 0}
    if p["side"] == "client":
        for f in CLIENT_HIDDEN.get(coll, []):
            proj[f] = 0
    return proj


# ---------- Principal ----------
def _clerk_profile(user_id):
    r = requests.get(f"https://api.clerk.com/v1/users/{user_id}", timeout=10,
                     headers={"Authorization": f"Bearer {os.environ['CLERK_SECRET_KEY']}", "User-Agent": "blacklion-ops"})
    r.raise_for_status()
    data = r.json()
    emails = [e["email_address"].lower() for e in data.get("email_addresses", [])
              if (e.get("verification") or {}).get("status") == "verified"]
    name = " ".join(x for x in [data.get("first_name"), data.get("last_name")] if x) or (emails[0] if emails else "")
    return emails, name


async def current_user(user: dict = Depends(require_user)) -> dict:
    uid = user["user_id"]
    doc = await db.users.find_one({"user_id": uid}, {"_id": 0})
    if not doc or not doc.get("emails"):
        emails, name = await asyncio.to_thread(_clerk_profile, uid)
        if not emails:
            raise HTTPException(status_code=403, detail="E-posta adresiniz doğrulanmamış")
        doc = await db.users.find_one_and_update(
            {"user_id": uid},
            {"$set": {"emails": emails, "email": emails[0], "name": name, "env": ENV},
             "$setOnInsert": {"user_id": uid, "created_at": now_iso(), "status": "active"}},
            upsert=True, projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    if doc.get("status") == "suspended":
        raise HTTPException(status_code=403, detail="Hesabınız askıya alındı")
    return doc


async def principal(request: Request, user: dict = Depends(current_user)) -> dict:
    mid = request.headers.get("x-membership-id")
    if not mid:
        raise HTTPException(status_code=400, detail="Çalışma alanı seçilmedi")
    m = await db.memberships.find_one({"id": mid, "user_id": user["user_id"], "status": "active"}, {"_id": 0})
    if not m:
        raise HTTPException(status_code=403, detail="Bu çalışma alanına erişiminiz yok")
    agency = await db.agencies.find_one({"id": m["agency_id"], "status": "active"}, {"_id": 0})
    if not agency:
        raise HTTPException(status_code=403, detail="Ajans aktif değil")
    if m["side"] == "client":
        c = await db.clients.find_one({"id": m["client_id"], "agency_id": m["agency_id"], "status": "active"}, {"_id": 0, "id": 1})
        if not c:
            raise HTTPException(status_code=403, detail="Müşteri hesabı aktif değil")
    return {"user_id": user["user_id"], "email": user["email"], "name": user.get("name", ""),
            "membership_id": m["id"], "agency_id": m["agency_id"], "role": m["role"], "side": m["side"],
            "client_id": m.get("client_id"), "agency_tz": agency.get("timezone", "Europe/Istanbul")}


def platform_admin_emails():
    return {e.strip().lower() for e in os.environ.get("PLATFORM_ADMIN_EMAIL", "").split(",") if e.strip()}


async def require_platform_admin(user: dict = Depends(current_user)) -> dict:
    if not set(user.get("emails", [])) & platform_admin_emails():
        raise forbidden()
    return user


EMAIL_DELIVERY_ENABLED = os.environ.get("EMAIL_DELIVERY_ENABLED", "false").lower() == "true"


def can(p, action):
    return action in PERMS.get(p["role"], set())


def require(action):
    async def dep(p: dict = Depends(principal)):
        if not can(p, action):
            raise forbidden()
        return p
    return dep


# ---------- Scope predicates (tenant + relationship), applied inside every query ----------
async def staff_client_ids(p):
    if p["role"] == "agency_admin":
        return None
    if p["role"] in ("account_manager", "specialist"):
        docs = await db.clients.find({"agency_id": p["agency_id"], "team_user_ids": p["user_id"]}, {"_id": 0, "id": 1}).to_list(1000)
        return [d["id"] for d in docs]
    return []


async def scope(p, coll):
    """Wrapped in $and so caller filters can only narrow, never replace, the scope."""
    return {"$and": [await _scope_raw(p, coll)]}


async def _scope_raw(p, coll):
    base = {"agency_id": p["agency_id"], "deleted_at": None}
    if p["side"] == "client":
        base["client_id"] = p["client_id"]
        if coll == "clients":
            return {"agency_id": p["agency_id"], "id": p["client_id"], "deleted_at": None}
        if coll in ("tasks", "projects", "campaigns", "content_items"):
            base["visibility"] = "client"
        return base
    cids = await staff_client_ids(p)
    if coll == "clients":
        return base if cids is None else {**base, "id": {"$in": cids}}
    if p["role"] == "freelancer":
        if coll == "tasks":
            return {**base, "assignee_id": p["user_id"]}
        return {**base, "id": "__none__"}
    if cids is not None:
        base["client_id"] = {"$in": cids}
    if p["role"] == "specialist":
        if coll == "projects":
            base["member_ids"] = p["user_id"]
        elif coll == "tasks":
            pids = [d["id"] for d in await db.projects.find({**base, "member_ids": p["user_id"]}, {"_id": 0, "id": 1}).to_list(1000)]
            return {"agency_id": p["agency_id"], "deleted_at": None,
                    "$or": [{"assignee_id": p["user_id"]}, {**base, "project_id": {"$in": pids}}]}
    return base


async def get_scoped(p, coll, rid):
    doc = await db[coll].find_one({**(await scope(p, coll)), "id": rid}, projection(p, coll))
    if not doc:
        raise nf()
    return {k: v for k, v in doc.items() if k != "_id"}


async def list_scoped(p, coll, extra=None, sort=("created_at", -1), limit=500):
    q = {**(await scope(p, coll)), **(extra or {})}
    cur = db[coll].find(q, projection(p, coll))
    if sort:
        cur = cur.sort(*sort)
    return await cur.to_list(limit)


ENTITY_COLL = {"task": "tasks", "request": "requests", "content_item": "content_items",
               "campaign": "campaigns", "project": "projects"}


async def get_entity(p, entity_type, entity_id):
    coll = ENTITY_COLL.get(entity_type)
    if not coll:
        raise HTTPException(status_code=400, detail="Geçersiz kayıt türü")
    return await get_scoped(p, coll, entity_id)


# ---------- Audit ----------
_REDACT = {"internal_notes", "body", "caption", "email", "emails", "description"}


def _mask(d):
    if not d:
        return d
    return {k: ("•••" if k in _REDACT else v) for k, v in d.items()}


async def audit(p, entity_type, entity_id, action, old=None, new=None):
    await db.audit_events.insert_one({
        "id": new_id(), "agency_id": p["agency_id"], "actor_id": p["user_id"], "actor_name": p.get("name"),
        "actor_role": p.get("role"), "entity_type": entity_type, "entity_id": entity_id, "action": action,
        "old": _mask(old), "new": _mask(new), "at": now_iso()})


async def next_number(agency_id, kind, prefix):
    doc = await db.counters.find_one_and_update({"agency_id": agency_id, "kind": kind}, {"$inc": {"seq": 1}},
                                                upsert=True, return_document=ReturnDocument.AFTER)
    return f"{prefix}-{doc['seq']:04d}"


# ---------- Email (Emergent managed) ----------
EMAIL_BASE_URL = "https://integrations.emergentagent.com"
EMAIL_KEY = os.environ["EMERGENT_EMAIL_KEY"]
EMAIL_FROM_NAME = os.environ["EMAIL_FROM_NAME"]
EMAIL_REPLY_TO = os.environ.get("EMAIL_REPLY_TO")
APP_PUBLIC_URL = os.environ["APP_PUBLIC_URL"].rstrip("/")

_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan()
    scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for ph in _CRED_ASK:
        if ph in body:
            raise ValueError(f"Email asks the recipient for credentials: {ph!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} != real link host {real!r} (G3)")


class EmailPaused(Exception):
    pass


async def send_email(*, to: str, subject: str, html: str) -> str | None:
    _assert_safe_email(subject, html)
    payload = {"to": [to], "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if EMAIL_REPLY_TO:
        payload["contact_email"] = EMAIL_REPLY_TO
    async with httpx.AsyncClient(timeout=30) as c:
        resp = await c.post(f"{EMAIL_BASE_URL}/api/v1/email/send", headers={"X-Email-Key": EMAIL_KEY}, json=payload)
    if resp.status_code in (402, 403, 409):
        try:
            code = resp.json().get("code", "")
        except ValueError:
            code = ""
        if code in ("insufficient_credits", "integration_disabled", "daily_limit_reached"):
            logger.warning(f"Email paused: {code}")
            raise EmailPaused(code)
    resp.raise_for_status()
    return resp.json().get("id")


def email_template(title: str, lines: list[str], link_path: str, cta: str = "Platformda görüntüle") -> str:
    link = f"{APP_PUBLIC_URL}{link_path}"
    body = "".join(f'<p style="margin:0 0 12px;color:#1f2937">{escape(x)}</p>' for x in lines)
    return (f'<table role="presentation" width="100%" style="background:#f3f4f6"><tr><td style="padding:24px;font-family:Arial,sans-serif">'
            f'<table role="presentation" width="560" align="center" style="background:#ffffff;border-radius:8px"><tr><td style="padding:28px">'
            f'<p style="margin:0 0 4px;font-size:12px;letter-spacing:2px;color:#b45309">BLACKLION OPERATIONS</p>'
            f'<h2 style="margin:0 0 16px;color:#0b1120">{escape(title)}</h2>{body}'
            f'<p style="margin:20px 0"><a href="{escape(link)}" style="background:#f59e0b;color:#0b1120;padding:10px 18px;border-radius:6px;text-decoration:none;font-weight:bold">{escape(cta)}</a></p>'
            f'<p style="font-size:12px;color:#6b7280">Bu e-posta {escape(EMAIL_FROM_NAME)} tarafından gönderildi. Sizden asla e-posta ile şifre veya kod istemeyiz.</p>'
            f'</td></tr></table></td></tr></table>')


# ---------- Notifications (in-app + idempotent email deliveries / outbox) ----------
async def notify(agency_id, user_ids, kind, title, body, link, dedupe=None, email=True):
    for uid in {u for u in user_ids if u}:
        key = f"{dedupe}:{uid}" if dedupe else f"{new_id()}:{uid}"
        res = await db.notifications.update_one(
            {"dedupe_key": key},
            {"$setOnInsert": {"id": new_id(), "agency_id": agency_id, "recipient_id": uid, "kind": kind, "title": title,
                              "body": body, "link": link, "read": False, "created_at": now_iso(), "dedupe_key": key}},
            upsert=True)
        if res.upserted_id is None or not email:
            continue
        u = await db.users.find_one({"user_id": uid}, {"_id": 0, "email": 1})
        if u and u.get("email"):
            await db.notification_deliveries.update_one(
                {"dedupe_key": key + ":email"},
                {"$setOnInsert": {"id": new_id(), "agency_id": agency_id, "recipient_id": uid, "to": u["email"],
                                  "channel": "email", "subject": title, "lines": [body], "link": link,
                                  "status": "pending", "attempts": 0, "created_at": now_iso(),
                                  "dedupe_key": key + ":email"}}, upsert=True)


async def queue_email(agency_id, to, subject, lines, link, dedupe):
    await db.notification_deliveries.update_one(
        {"dedupe_key": dedupe},
        {"$setOnInsert": {"id": new_id(), "agency_id": agency_id, "recipient_id": None, "to": to, "channel": "email",
                          "subject": subject, "lines": lines, "link": link, "status": "pending", "attempts": 0,
                          "created_at": now_iso(), "dedupe_key": dedupe}}, upsert=True)


async def active_user_ids(agency_id, roles=None, client_id=None, side=None, user_ids=None):
    q = {"agency_id": agency_id, "status": "active", "user_id": {"$ne": None}}
    if roles:
        q["role"] = {"$in": roles}
    if side:
        q["side"] = side
    if client_id is not None:
        q["client_id"] = client_id
    if user_ids is not None:
        q["user_id"] = {"$in": list(user_ids)}
    return [m["user_id"] for m in await db.memberships.find(q, {"_id": 0, "user_id": 1}).to_list(1000)]


async def staff_for_client(agency_id, client_id):
    c = await db.clients.find_one({"agency_id": agency_id, "id": client_id}, {"_id": 0}) or {}
    admins = await active_user_ids(agency_id, roles=["agency_admin"], side="agency")
    team = await active_user_ids(agency_id, roles=["account_manager"], side="agency", user_ids=c.get("team_user_ids", []))
    return list({*admins, *team, *([c["account_owner_user_id"]] if c.get("account_owner_user_id") else [])})


# ---------- Object storage (private, served via authorized backend) ----------
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
APP_NAME = "blacklion-ops"
_storage_key = None


def init_storage(force=False):
    global _storage_key
    if _storage_key and not force:
        return _storage_key
    resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": os.environ["EMERGENT_LLM_KEY"]}, timeout=30)
    resp.raise_for_status()
    _storage_key = resp.json()["storage_key"]
    return _storage_key


def put_object(path, data, content_type):
    resp = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage(), "Content-Type": content_type},
                        data=data, timeout=120)
    if resp.status_code == 404:
        resp = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage(True), "Content-Type": content_type},
                            data=data, timeout=120)
    resp.raise_for_status()
    return resp.json()


def delete_object(path):
    try:
        requests.delete(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage()}, timeout=30)
    except Exception as e:
        logging.getLogger("blacklion").warning(f"storage delete failed: {e}")


def get_object(path):
    resp = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage()}, timeout=60)
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")
