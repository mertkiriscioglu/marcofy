import asyncio
from datetime import timedelta
from zoneinfo import ZoneInfo

from core import db, now, now_iso, logger, notify, send_email, email_template, EmailPaused, scope, queue_email, staff_for_client, active_user_ids, parse_dt
from sla import sla_view
from routes_requests import OPEN


async def process_deliveries():
    from core import EMAIL_DELIVERY_ENABLED
    if not EMAIL_DELIVERY_ENABLED:
        return
    ts = now()
    q = {"status": {"$in": ["pending", "retry"]}, "$or": [{"next_attempt_at": None}, {"next_attempt_at": {"$exists": False}},
                                                          {"next_attempt_at": {"$lte": ts.isoformat()}}]}
    for d in await db.notification_deliveries.find(q, {"_id": 0}).to_list(50):
        claimed = await db.notification_deliveries.find_one_and_update({"id": d["id"], "status": d["status"]}, {"$set": {"status": "sending"}})
        if not claimed:
            continue
        try:
            html = email_template(d["subject"], d.get("lines", []), d.get("link") or "/")
            mid = await send_email(to=d["to"], subject=d["subject"], html=html)
            await db.notification_deliveries.update_one({"id": d["id"]}, {"$set": {"status": "sent", "sent_at": now_iso(), "provider_id": mid}})
        except EmailPaused as e:
            await db.notification_deliveries.update_one({"id": d["id"]}, {"$set": {"status": "retry", "error": str(e),
                                                        "next_attempt_at": (ts + timedelta(hours=1)).isoformat()}})
        except Exception as e:
            attempts = d.get("attempts", 0) + 1
            st = "failed" if attempts >= 5 else "retry"
            await db.notification_deliveries.update_one({"id": d["id"]}, {"$set": {
                "status": st, "attempts": attempts, "error": str(e)[:300],
                "next_attempt_at": (ts + timedelta(minutes=2 ** attempts)).isoformat()}})


async def check_sla():
    ts = now()
    for r in await db.requests.find({"status": {"$in": OPEN}, "sla": {"$ne": None}}, {"_id": 0}).to_list(2000):
        v = sla_view(r, ts)
        if not v:
            continue
        aid = r["agency_id"]
        c = await db.clients.find_one({"id": r["client_id"], "agency_id": aid}, {"_id": 0}) or {}
        owner = [x for x in [r.get("assignee_id")] if x]
        backup = [x for x in [c.get("account_owner_user_id")] if x]
        admins = await active_user_ids(aid, roles=["agency_admin"], side="agency")
        for kind, label in (("response", "İlk yanıt"), ("resolution", "Teslim")):
            st = (v.get(kind) or {}).get("state")
            link = f"/a/requests?id={r['id']}"
            if st == "at_risk":
                await notify(aid, owner or backup, "sla.at_risk", f"SLA riski: {r['number']} ({label})",
                             f"{r['title']} için {label.lower()} süresi dolmak üzere.", link, dedupe=f"sla:{r['id']}:{kind}:risk")
            elif st == "breached":
                await notify(aid, owner + backup, "sla.breached", f"SLA aşıldı: {r['number']} ({label})",
                             f"{r['title']} için {label.lower()} süresi aşıldı.", link, dedupe=f"sla:{r['id']}:{kind}:breach")
                due = parse_dt(v[kind]["due_at"])
                if ts - due > timedelta(hours=2):
                    await notify(aid, admins, "sla.escalated", f"Eskalasyon: {r['number']} ({label})",
                                 f"{r['title']} SLA süresini 2 saatten fazla aştı.", link, dedupe=f"sla:{r['id']}:{kind}:escalate")


async def check_approvals_and_due():
    ts = now()
    for cy in await db.approval_cycles.find({"status": "pending"}, {"_id": 0}).to_list(2000):
        age = ts - parse_dt(cy["requested_at"])
        ci = await db.content_items.find_one({"id": cy["content_item_id"]}, {"_id": 0, "title": 1}) or {}
        if age > timedelta(days=2):
            rec = await active_user_ids(cy["agency_id"], roles=["client_approver", "client_admin"], side="client", client_id=cy["client_id"])
            await notify(cy["agency_id"], rec, "approval.reminder", f"Hatırlatma: {ci.get('title', '')} onayınızı bekliyor",
                         "Onay talebine henüz yanıt verilmedi.", f"/c/approvals/{cy['id']}", dedupe=f"appr:{cy['id']}:remind")
        if age > timedelta(days=4):
            rec = await staff_for_client(cy["agency_id"], cy["client_id"])
            await notify(cy["agency_id"], rec, "approval.no_response", f"Yanıtsız onay: {ci.get('title', '')}",
                         "Müşteri 4 gündür yanıt vermedi.", f"/a/approvals/{cy['id']}", dedupe=f"appr:{cy['id']}:escalate")
    soon = (ts + timedelta(hours=24)).isoformat()
    for t in await db.tasks.find({"status": {"$nin": ["completed", "cancelled"]}, "assignee_id": {"$ne": None},
                                  "due_at": {"$gte": ts.isoformat(), "$lte": soon}}, {"_id": 0}).to_list(2000):
        await notify(t["agency_id"], [t["assignee_id"]], "task.due_soon", f"Teslim yaklaşıyor: {t['title']}",
                     f"{t.get('number', '')} 24 saat içinde teslim edilmeli.", f"/a/tasks?task={t['id']}",
                     dedupe=f"due:{t['id']}:{t['due_at']}", email=False)


async def build_digest(p):
    tq, rq = await scope(p, "tasks"), await scope(p, "requests")
    cq = await scope(p, "content_items")
    ts = now()
    week_ago = (ts - timedelta(days=7)).isoformat()
    done = await db.tasks.count_documents({**tq, "status": "completed", "completed_at": {"$gte": week_ago}})
    open_t = await db.tasks.count_documents({**tq, "status": {"$nin": ["completed", "cancelled"]}})
    late = await db.tasks.count_documents({**tq, "status": {"$nin": ["completed", "cancelled"]}, "due_at": {"$lt": ts.isoformat(), "$ne": None}})
    new_r = await db.requests.count_documents({**rq, "submitted_at": {"$gte": week_ago}})
    open_r = await db.requests.count_documents({**rq, "status": {"$in": OPEN}})
    ids = [c["id"] for c in await db.content_items.find(cq, {"_id": 0, "id": 1}).to_list(5000)]
    pend = await db.approval_cycles.count_documents({"agency_id": p["agency_id"], "content_item_id": {"$in": ids}, "status": "pending"})
    appr = await db.approval_cycles.count_documents({"agency_id": p["agency_id"], "content_item_id": {"$in": ids}, "status": "approved",
                                                     "closed_at": {"$gte": week_ago}})
    return [f"Son 7 günde tamamlanan görev: {done}", f"Açık görev: {open_t} (geciken: {late})",
            f"Yeni talep: {new_r} · Açık talep: {open_r}", f"Onay bekleyen içerik: {pend} · Bu hafta onaylanan: {appr}"]


async def weekly_digest():
    ts = now()
    for a in await db.agencies.find({"status": "active"}, {"_id": 0}).to_list(100):
        dg = a.get("digest") or {}
        if not dg.get("enabled"):
            continue
        local = ts.astimezone(ZoneInfo(a.get("timezone") or "Europe/Istanbul"))
        if local.weekday() != dg.get("weekday", 0) or local.hour != dg.get("hour", 9):
            continue
        week = f"{local.isocalendar().year}-W{local.isocalendar().week}"
        for m in await db.memberships.find({"agency_id": a["id"], "status": "active", "user_id": {"$ne": None},
                                            "role": {"$in": ["agency_admin", "account_manager", "client_admin"]}}, {"_id": 0}).to_list(1000):
            u = await db.users.find_one({"user_id": m["user_id"]}, {"_id": 0}) or {}
            if not u.get("email"):
                continue
            p = {"user_id": m["user_id"], "email": u["email"], "name": u.get("name"), "membership_id": m["id"],
                 "agency_id": a["id"], "role": m["role"], "side": m["side"], "client_id": m.get("client_id")}
            lines = await build_digest(p)
            link = "/a/overview" if m["side"] == "agency" else "/c/home"
            await queue_email(a["id"], u["email"], f"Haftalık özet – {week}", lines, link, f"digest:{m['id']}:{week}")
        await db.agencies.update_one({"id": a["id"]}, {"$set": {"digest.last_run_at": now_iso(), "digest.last_week": week}})


async def worker_loop():
    tick = 0
    while True:
        try:
            await process_deliveries()
            if tick % 4 == 0:
                await check_sla()
                await check_approvals_and_due()
            if tick % 20 == 0:
                await weekly_digest()
        except Exception as e:
            logger.error(f"worker error: {e}")
        tick += 1
        await asyncio.sleep(15)
