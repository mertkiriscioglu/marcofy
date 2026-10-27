import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from core import db, now, now_iso, require, principal, scope, list_scoped, can
from sla import sla_view
from routes_requests import OPEN
from routes_content import list_approvals

router = APIRouter(prefix="/api")
DONE = ["completed", "cancelled"]


@router.get("/overview")
async def overview(p: dict = Depends(principal)):
    ts = now_iso()
    out = {}
    if can(p, "task:read"):
        tq = await scope(p, "tasks")
        out["delayed_tasks"] = await db.tasks.find({**tq, "due_at": {"$lt": ts, "$ne": None}, "status": {"$nin": DONE}},
                                                   {"_id": 0, "internal_notes": 0, "cost": 0, "estimate_hours": 0}).sort("due_at", 1).to_list(10)
        out["delayed_count"] = await db.tasks.count_documents({**tq, "due_at": {"$lt": ts, "$ne": None}, "status": {"$nin": DONE}})
        out["open_tasks"] = await db.tasks.count_documents({**tq, "status": {"$nin": DONE}})
        out["my_tasks"] = await db.tasks.find({**tq, "assignee_id": p["user_id"], "status": {"$nin": DONE}},
                                               {"_id": 0, "internal_notes": 0, "cost": 0, "estimate_hours": 0}).sort("due_at", 1).to_list(10)
        out["planned_tasks"] = await db.tasks.find({**tq, "status": {"$nin": DONE}}, {"_id": 0, "internal_notes": 0, "cost": 0, "estimate_hours": 0}).sort("due_at", 1).to_list(10)
        if p["side"] == "agency":
            rows = await db.tasks.aggregate([{"$match": {**tq, "status": {"$nin": DONE}, "assignee_id": {"$ne": None}}},
                                             {"$group": {"_id": "$assignee_id", "open": {"$sum": 1}}}]).to_list(200)
            users = {u["user_id"]: u.get("name") or u.get("email") for u in await db.users.find(
                {"user_id": {"$in": [r["_id"] for r in rows]}}, {"_id": 0, "user_id": 1, "name": 1, "email": 1}).to_list(200)}
            out["team_load"] = sorted([{"user_id": r["_id"], "name": users.get(r["_id"], "—"), "open": r["open"]} for r in rows],
                                      key=lambda x: -x["open"])
    if can(p, "request:read"):
        rq = await scope(p, "requests")
        urgent = await db.requests.find({**rq, "status": {"$in": OPEN}, "$or": [{"urgency": "urgent"}, {"priority": "P1"}]},
                                        {"_id": 0, "internal_notes": 0, "triage_note": 0}).sort("submitted_at", 1).to_list(20)
        for r in urgent:
            r["sla_view"] = sla_view(r)
        out["urgent_queue"] = urgent
        out["open_requests"] = await db.requests.count_documents({**rq, "status": {"$in": OPEN}})
        if p["side"] == "client":
            mine = await list_scoped(p, "requests", {}, limit=8)
            for r in mine:
                r["sla_view"] = sla_view(r)
            out["my_requests"] = mine
    if can(p, "approval:read"):
        pending = await list_approvals(status="pending", p=p)
        out["pending_approvals"] = pending[:10]
        out["pending_approvals_count"] = len(pending)
    if can(p, "campaign:read"):
        today = ts[:10]
        out["upcoming_campaigns"] = await list_scoped(p, "campaigns", {"period_end": {"$gte": today}, "status": {"$in": ["draft", "planned", "active"]}},
                                                    sort=("period_start", 1), limit=6)
    if can(p, "content:read"):
        out["delivered"] = await list_scoped(p, "content_items", {"status": "approved"}, sort=("updated_at", -1), limit=8)
        out["upcoming_content"] = await list_scoped(p, "content_items", {"publish_at": {"$gte": ts}}, sort=("publish_at", 1), limit=8)
    return out


async def build_report(p, client_id=None, date_from=None, date_to=None):
    cq = await scope(p, "clients")
    if client_id:
        cq["id"] = client_id
    clients = await db.clients.find(cq, {"_id": 0, "id": 1, "name": 1}).sort("name", 1).to_list(1000)
    period = {k: v for k, v in (("$gte", date_from), ("$lte", (date_to + "T23:59:59") if date_to else None)) if v}
    ts = now_iso()
    rows = []
    for c in clients:
        base = {"agency_id": p["agency_id"], "client_id": c["id"]}
        tf = {**base, **({"created_at": period} if period else {})}
        tasks = await db.tasks.find(tf, {"_id": 0, "status": 1, "due_at": 1, "completed_at": 1}).to_list(10000)
        completed = [t for t in tasks if t["status"] == "completed"]
        ontime = [t for t in completed if not t.get("due_at") or (t.get("completed_at") or "") <= t["due_at"]]
        overdue = [t for t in tasks if t["status"] not in DONE and t.get("due_at") and t["due_at"] < ts]
        rf = {**base, "status": {"$ne": "draft"}, **({"submitted_at": period} if period else {})}
        reqs = await db.requests.find(rf, {"_id": 0}).to_list(10000)
        met = breached = 0
        res_hours = []
        for r in reqs:
            v = sla_view(r)
            st = (v or {}).get("resolution") or {}
            if st.get("state") == "met":
                met += 1
            elif st.get("state") in ("missed", "breached"):
                breached += 1
            if r.get("resolved_at") and r.get("submitted_at"):
                from core import parse_dt
                res_hours.append((parse_dt(r["resolved_at"]) - parse_dt(r["submitted_at"])).total_seconds() / 3600)
        af = {**base, "status": {"$in": ["approved", "revision_requested", "rejected"]}, **({"closed_at": period} if period else {})}
        cycles = await db.approval_cycles.find(af, {"_id": 0, "status": 1, "version_no": 1}).to_list(10000)
        approved = [x for x in cycles if x["status"] == "approved"]
        first_pass = [x for x in approved if x["version_no"] == 1]
        sla_total = met + breached
        rows.append({
            "client_id": c["id"], "client_name": c["name"], "tasks_total": len(tasks), "tasks_completed": len(completed),
            "tasks_overdue": len(overdue), "on_time_rate": round(100 * len(ontime) / len(completed), 1) if completed else None,
            "requests_total": len(reqs), "requests_urgent": len([r for r in reqs if r.get("urgency") == "urgent"]),
            "sla_met": met, "sla_breached": breached, "sla_rate": round(100 * met / sla_total, 1) if sla_total else None,
            "avg_resolution_hours": round(sum(res_hours) / len(res_hours), 1) if res_hours else None,
            "approvals_approved": len(approved), "approvals_revision": len([x for x in cycles if x["status"] == "revision_requested"]),
            "approvals_rejected": len([x for x in cycles if x["status"] == "rejected"]),
            "first_pass_rate": round(100 * len(first_pass) / len(approved), 1) if approved else None,
        })
    return rows


@router.get("/reports/operations")
async def report(client_id: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None,
                 p: dict = Depends(require("report:read"))):
    return {"rows": await build_report(p, client_id, date_from, date_to), "generated_at": now().isoformat()}


CSV_COLS = [("client_name", "Müşteri"), ("tasks_total", "Görev"), ("tasks_completed", "Tamamlanan"), ("tasks_overdue", "Geciken"),
            ("on_time_rate", "Zamanında %"), ("requests_total", "Talep"), ("requests_urgent", "Acil talep"), ("sla_met", "SLA karşılandı"),
            ("sla_breached", "SLA aşıldı"), ("sla_rate", "SLA %"), ("avg_resolution_hours", "Ort. çözüm (saat)"),
            ("approvals_approved", "Onaylanan"), ("approvals_revision", "Revizyon"), ("approvals_rejected", "Reddedilen"),
            ("first_pass_rate", "İlk seferde onay %")]


@router.get("/reports/operations.csv")
async def report_csv(client_id: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None,
                     p: dict = Depends(require("report:read"))):
    rows = await build_report(p, client_id, date_from, date_to)
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf, delimiter=";")
    w.writerow([h for _, h in CSV_COLS])
    for r in rows:
        w.writerow(["" if r[k] is None else r[k] for k, _ in CSV_COLS])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=operasyon-raporu.csv"})
