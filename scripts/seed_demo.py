"""Idempotent demo seed for the first tenant: 3 clearly labeled [DEMO] clients with projects, tasks,
campaigns, social posts and pending approvals. Run: /root/.venv/bin/python /app/scripts/seed_demo.py"""
import sys
import uuid
import hashlib
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
from core import put_object, APP_NAME, os  # noqa: E402
from pymongo import MongoClient  # noqa: E402
from sla import DEFAULT_SLA  # noqa: E402

db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
NOW = datetime.now(timezone.utc)
iso = lambda d: d.isoformat()  # noqa: E731
nid = lambda: str(uuid.uuid4())  # noqa: E731


def counter(aid, kind, prefix):
    doc = db.counters.find_one_and_update({"agency_id": aid, "kind": kind}, {"$inc": {"seq": 1}}, upsert=True, return_document=True)
    return f"{prefix}-{doc['seq']:04d}"


def svg(title, color):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1080"><rect width="100%" height="100%" fill="{color}"/>'
            f'<text x="80" y="540" font-family="Arial" font-size="72" fill="#fff" font-weight="bold">{title}</text>'
            f'<text x="80" y="640" font-family="Arial" font-size="36" fill="#ffffffaa">DEMO TASARIM</text></svg>').encode()


def main():
    agency = db.agencies.find_one({"slug": "blacklion"})
    if not agency:
        sys.exit("Agency not bootstrapped yet; start the backend first.")
    aid = agency["id"]
    if db.clients.find_one({"agency_id": aid, "demo": True}):
        print("Demo data already present")
        return
    staff = []
    for i, (name, role) in enumerate([("Deniz Yılmaz (Demo)", "account_manager"), ("Ece Kaya (Demo)", "specialist"),
                                      ("Mert Aydın (Demo)", "specialist"), ("Can Öz (Demo Freelancer)", "freelancer")]):
        uid = f"demo_staff_{i + 1}"
        db.users.update_one({"user_id": uid}, {"$setOnInsert": {"user_id": uid, "email": f"demo{i + 1}@demo.blacklion.local",
                                                               "emails": [f"demo{i + 1}@demo.blacklion.local"], "name": name,
                                                               "status": "active", "demo": True, "created_at": iso(NOW)}}, upsert=True)
        db.memberships.insert_one({"id": nid(), "agency_id": aid, "email": f"demo{i + 1}@demo.blacklion.local", "user_id": uid,
                                   "role": role, "side": "agency", "client_id": None, "status": "active", "demo": True,
                                   "invited_by": "demo-seed", "created_at": iso(NOW)})
        staff.append(uid)
    am, d1, d2, fl = staff
    clients = [("[DEMO] Nova Kozmetik", "Kozmetik", "#1d4ed8"), ("[DEMO] Atlas Lojistik", "Lojistik", "#0f172a"),
               ("[DEMO] Marmara Gıda", "Gıda", "#0369a1")]
    statuses = ["backlog", "planned", "in_progress", "internal_review", "client_review", "completed"]
    for ci, (cname, sector, color) in enumerate(clients):
        cid = nid()
        db.clients.insert_one({"id": cid, "agency_id": aid, "name": cname, "sector": sector, "contract_note": "Demo sözleşme",
                               "account_owner_user_id": am, "team_user_ids": [am, d1, d2], "sla": DEFAULT_SLA,
                               "internal_notes": "Demo iç not – müşteriye görünmez", "status": "active", "demo": True,
                               "created_at": iso(NOW - timedelta(days=30))})
        projects = []
        for pi, pname in enumerate(["Sosyal Medya Yönetimi", "Q4 Lansman Kampanyası"]):
            pid = nid()
            db.projects.insert_one({"id": pid, "agency_id": aid, "client_id": cid, "name": pname, "description": f"{cname} – {pname}",
                                    "visibility": "client", "member_ids": [d1, d2], "start_date": (NOW - timedelta(days=20)).date().isoformat(),
                                    "end_date": (NOW + timedelta(days=60)).date().isoformat(), "internal_notes": "", "status": "active",
                                    "created_by": "demo-seed", "demo": True, "created_at": iso(NOW - timedelta(days=20))})
            projects.append(pid)
        titles = ["Aylık içerik planı hazırlığı", "Instagram karusel tasarımı", "LinkedIn makale görseli", "Reels video kurgusu",
                  "Lansman banner seti", "Haftalık performans özeti", "Story şablonları", "Influencer brifi"]
        for ti, title in enumerate(titles):
            st = statuses[(ti + ci) % len(statuses)]
            due = NOW + timedelta(days=(ti - 2) * 2 + ci)
            db.tasks.insert_one({"id": nid(), "agency_id": aid, "client_id": cid, "project_id": projects[ti % 2], "parent_task_id": None,
                                 "title": title, "description": f"{cname} için {title.lower()}.", "assignee_id": [d1, d2, am, fl][ti % 4],
                                 "status": st, "priority": ["P2", "P3", "P3", "P1", "P4"][ti % 5], "due_at": iso(due), "tags": ["demo"],
                                 "visibility": "client" if ti % 3 else "internal", "internal_notes": "Demo iç not", "requires_approval": False,
                                 "content_item_id": None, "estimate_hours": 4, "dependencies": [], "request_id": None,
                                 "number": counter(aid, "task", "GRV"), "created_by": "demo-seed", "created_at": iso(NOW - timedelta(days=10 - ti)),
                                 "updated_at": iso(NOW), "version": 1, "completed_at": iso(NOW - timedelta(days=1)) if st == "completed" else None, "demo": True})
        camp = nid()
        db.campaigns.insert_one({"id": camp, "agency_id": aid, "client_id": cid, "name": "Kasım Lansmanı", "objective": "Bilinirlik ve satış",
                                 "period_start": NOW.date().isoformat(), "period_end": (NOW + timedelta(days=30)).date().isoformat(),
                                 "channels": ["instagram", "linkedin"], "budget": 150000, "visibility": "client", "internal_notes": "",
                                 "status": "planned", "plan_version": 1, "created_by": "demo-seed", "demo": True,
                                 "created_at": iso(NOW), "updated_at": iso(NOW)})
        for si, (title, ch, ctype) in enumerate([("Lansman duyurusu", "instagram", "carousel"), ("Ürün tanıtım reels", "instagram", "reel"),
                                                ("Sektör içgörüsü", "linkedin", "post"), ("Hafta sonu kampanyası", "facebook", "post")]):
            item = nid()
            pending = si < 2
            doc = {"id": item, "agency_id": aid, "client_id": cid, "campaign_id": camp, "project_id": projects[0], "title": title,
                   "channel": ch, "content_type": ctype, "publish_at": iso(NOW + timedelta(days=3 + si * 4 + ci)),
                   "caption": f"{title} – demo metin. #demo", "visibility": "client" if si < 3 else "internal", "internal_notes": "",
                   "status": "in_review" if pending else ("approved" if si == 2 else "draft"), "latest_version": 0,
                   "created_by": "demo-seed", "demo": True, "created_at": iso(NOW), "updated_at": iso(NOW)}
            db.content_items.insert_one(doc)
            if si <= 2:
                data = svg(title, color)
                path = f"{APP_NAME}/{aid}/{nid()}.svg"
                res = put_object(path, data, "image/svg+xml")
                fid = nid()
                db.files.insert_one({"id": fid, "agency_id": aid, "client_id": cid, "entity_type": "content_item", "entity_id": item,
                                     "visibility": "client", "storage_path": res["path"], "filename": f"{title}-v1.svg",
                                     "mime_type": "image/svg+xml", "size_bytes": len(data), "checksum": hashlib.sha256(data).hexdigest(),
                                     "uploader_id": d1, "uploader_name": "Ece Kaya (Demo)", "is_deleted": False, "created_at": iso(NOW), "demo": True})
                vid = nid()
                db.artifact_versions.insert_one({"id": vid, "agency_id": aid, "client_id": cid, "content_item_id": item, "version_no": 1,
                                                 "file_id": fid, "filename": f"{title}-v1.svg", "mime_type": "image/svg+xml", "note": "İlk versiyon",
                                                 "created_by": d1, "created_by_name": "Ece Kaya (Demo)", "created_at": iso(NOW), "demo": True})
                db.content_items.update_one({"id": item}, {"$set": {"latest_version": 1, **({"approved_version_id": vid} if si == 2 else {})}})
                db.approval_cycles.insert_one({"id": nid(), "agency_id": aid, "client_id": cid, "content_item_id": item, "artifact_version_id": vid,
                                               "version_no": 1, "status": "pending" if pending else "approved", "message": "Onayınıza sunulur.",
                                               "requested_by": am, "requested_at": iso(NOW - timedelta(hours=5 + si)),
                                               "closed_at": None if pending else iso(NOW - timedelta(hours=1)), "demo": True})
        if ci == 0:
            db.requests.insert_one({"id": nid(), "agency_id": aid, "client_id": cid, "project_id": projects[1], "title": "Acil: Basın bülteni görseli",
                                    "type": "banner", "channels": ["web", "linkedin"], "format": "1200x628", "purpose": "Basın duyurusu",
                                    "audience": "Medya", "brand_materials": "Kurumsal kit", "delivery_expectation": "Yarın sabah",
                                    "requested_due_at": iso(NOW + timedelta(days=1)), "urgency": "urgent", "impact": "Basın toplantısı",
                                    "creator_id": "demo-seed", "creator_name": "Demo Müşteri", "source": "portal", "status": "submitted",
                                    "priority": None, "assignee_id": None, "task_ids": [], "idempotency_key": None,
                                    "number": counter(aid, "request", "TLP"), "submitted_at": iso(NOW - timedelta(minutes=40)),
                                    "sla": {"started_at": iso(NOW - timedelta(minutes=40)), "priority": "P2", "priority_confirmed": False,
                                            "response_due_at": iso(NOW + timedelta(minutes=20)), "resolution_due_at": iso(NOW + timedelta(hours=15)),
                                            "first_response_at": None, "resolved_at": None, "paused_at": None, "pause_reason": None,
                                            "paused_minutes": 0, "pauses": []},
                                    "created_at": iso(NOW - timedelta(minutes=40)), "updated_at": iso(NOW), "demo": True})
    print("Demo data seeded")


if __name__ == "__main__":
    main()
