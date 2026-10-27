# Phase 2 regression: SLA/response-time E2E, content approval workflow, AI brief helper + plan import
# Run WITHOUT xdist (sequential, long-running ~6 min because it waits for real SLA breaches + worker ticks):
#   python -m pytest test_phase2.py -p no:xdist -v
import io
import time
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pymongo
import pytest

import sys
sys.path.insert(0, "/app/backend")
from sla import add_business_minutes, business_minutes_between, merge_sla  # noqa: E402

FAST = {"enabled": True, "work_start": 0, "work_end": 24, "work_days": [0, 1, 2, 3, 4, 5, 6], "timezone": "Europe/Istanbul",
        "policies": {"P1": {"response_minutes": 1, "resolution_minutes": 3}, "P2": {"response_minutes": 2, "resolution_minutes": 4},
                     "P3": {"response_minutes": 5, "resolution_minutes": 10}, "P4": {"response_minutes": 10, "resolution_minutes": 20}}}


def P(s):
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def brief(**kw):
    b = {"title": "TEST_sla " + uuid.uuid4().hex[:5], "type": "social_post", "channels": ["instagram"], "format": "1080x1080",
         "purpose": "TEST purpose", "audience": "TEST audience", "urgency": "urgent", "impact": "TEST impact",
         "requested_due_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(), "submit": True}
    b.update(kw)
    return b


@pytest.fixture(scope="module")
def W(C, users):
    ad = C["admin"]
    cl = {c["name"]: c for c in ad.get("/clients").json()}
    cA = cl["TEST_Müşteri A"]
    orig = {"sla": cA.get("sla"), "account_owner_user_id": cA.get("account_owner_user_id")}
    r = ad.patch(f"/clients/{cA['id']}", json={"sla": FAST, "account_owner_user_id": users["am"]["user_id"]})
    assert r.status_code == 200, r.text
    w = {"cA": cA["id"], "am": users["am"]["user_id"], "spec": users["specialist"]["user_id"]}
    # long-running requests created first so their clocks run while other tests execute
    rb = C["ca_admin"].post("/requests", json=brief(title="TEST_sla_breach"))
    assert rb.status_code == 200, rb.text
    w["breach"] = rb.json()
    acc = ad.post(f"/requests/{w['breach']['id']}/triage", json={"action": "accept", "priority": "P1"})
    assert acc.status_code == 200, acc.text
    w["breach_acc"] = acc.json()
    w["resp"] = C["ca_admin"].post("/requests", json=brief(title="TEST_sla_resp_breach")).json()
    yield w
    sla = orig["sla"] or merge_sla(None)
    ad.patch(f"/clients/{cA['id']}", json={"sla": {k: sla[k] for k in ("enabled", "timezone", "work_start", "work_end", "work_days", "holidays", "policies")},
                                         "account_owner_user_id": orig["account_owner_user_id"]})


# ---------- SLA calendar validation ----------
class TestSlaConfig:
    def test_invalid_sla_422(self, C):
        ad = C["admin"]
        assert ad.post("/clients", json={"name": "TEST_bad", "sla": {**FAST, "work_start": 10, "work_end": 9}}).status_code == 422
        assert ad.post("/clients", json={"name": "TEST_bad", "sla": {**FAST, "timezone": "Mars/Base"}}).status_code == 422
        assert ad.post("/clients", json={"name": "TEST_bad", "sla": {**FAST, "work_end": 25}}).status_code == 422
        assert ad.post("/clients", json={"name": "TEST_bad", "sla": {**FAST, "work_days": [7]}}).status_code == 422

    def test_work_end_24_persisted(self, C, W):
        c = C["admin"].get(f"/clients/{W['cA']}").json()
        assert c["sla"]["work_end"] == 24 and c["sla"]["work_start"] == 0
        assert c["sla"]["policies"]["P1"] == {"response_minutes": 1, "resolution_minutes": 3}


# ---------- SLA math (deterministic) ----------
class TestSlaMath:
    cal = merge_sla(None)  # 09-18 Mon-Fri Istanbul

    def test_after_hours_next_day(self):
        ist = ZoneInfo("Europe/Istanbul")
        start = datetime(2026, 1, 13, 19, 30, tzinfo=ist)  # Tuesday 19:30
        due = add_business_minutes(start, 30, self.cal).astimezone(ist)
        assert (due.day, due.hour, due.minute) == (14, 9, 30)

    def test_friday_evening_to_monday(self):
        ist = ZoneInfo("Europe/Istanbul")
        due = add_business_minutes(datetime(2026, 1, 16, 17, 0, tzinfo=ist), 120, self.cal).astimezone(ist)
        assert (due.weekday(), due.hour) == (0, 10)

    def test_between(self):
        ist = ZoneInfo("Europe/Istanbul")
        a, b = datetime(2026, 1, 13, 17, 0, tzinfo=ist), datetime(2026, 1, 14, 10, 0, tzinfo=ist)
        assert business_minutes_between(a, b, self.cal) == 120

    def test_24h_calendar(self):
        cal = merge_sla(FAST)
        s = datetime(2026, 1, 13, 23, 59, tzinfo=timezone.utc)
        assert add_business_minutes(s, 3, cal) == s + timedelta(minutes=3)


# ---------- SLA end-to-end ----------
class TestSlaFlow:
    def test_submit_running(self, W):
        r = W["resp"]
        v = r["sla_view"]
        assert r["status"] == "submitted" and v["priority"] == "P2"
        assert v["response"]["state"] in ("running", "at_risk") and v["resolution"]["state"] == "running"
        assert abs((P(v["response"]["due_at"]) - P(r["submitted_at"])).total_seconds() - 120) < 5
        assert abs((P(v["resolution"]["due_at"]) - P(r["submitted_at"])).total_seconds() - 240) < 5

    def test_client_hidden_fields(self, C, W):
        r = C["ca_admin"].get(f"/requests/{W['breach']['id']}").json()
        assert "assignee_id" not in r and "triage_note" not in r

    def test_accept_p1_response_met_and_assign(self, W):
        a = W["breach_acc"]
        s = a["sla_view"]
        assert a["status"] == "accepted" and s["priority"] == "P1"
        assert s["response"]["state"] == "met"
        started = P(W["breach"]["sla_view"]["response"]["due_at"]) - timedelta(minutes=2)
        assert abs((P(s["resolution"]["due_at"]) - started).total_seconds() - 180) < 5
        assert a.get("assignee_id") in (W["am"], W["spec"])

    def test_pause_resume_shift(self, C, W):
        ad = C["admin"]
        r = C["ca_admin"].post("/requests", json=brief(title="TEST_sla_pause")).json()
        a = ad.post(f"/requests/{r['id']}/triage", json={"action": "accept", "priority": "P1"}).json()
        due0 = P(a["sla_view"]["resolution"]["due_at"])
        assert ad.post(f"/requests/{r['id']}/pause", json={"reason": "bogus"}).status_code == 422
        assert ad.post(f"/requests/{r['id']}/resume").status_code == 409
        pz = ad.post(f"/requests/{r['id']}/pause", json={"reason": "awaiting_client_assets"}).json()
        assert pz["sla_view"]["resolution"]["state"] == "paused" and pz["sla_view"]["pause_reason"] == "awaiting_client_assets"
        assert ad.post(f"/requests/{r['id']}/pause", json={"reason": "awaiting_client_assets"}).status_code == 409
        time.sleep(70)
        rs = ad.post(f"/requests/{r['id']}/resume").json()
        sv = rs["sla_view"]
        assert not sv["paused"] and sv["paused_minutes"] >= 1
        shift = (P(sv["resolution"]["due_at"]) - due0).total_seconds()
        assert abs(shift - 60 * sv["paused_minutes"]) < 2, shift
        res = ad.post(f"/requests/{r['id']}/resolve").json()
        assert res["sla_view"]["resolution"]["state"] == "met"
        W["met_id"] = r["id"]

    def test_clarify_pause_and_reply(self, C, W):
        ad = C["admin"]
        r = C["ca_admin"].post("/requests", json=brief(title="TEST_sla_clarify")).json()
        c = ad.post(f"/requests/{r['id']}/triage", json={"action": "clarify", "message_to_client": "TEST need assets"}).json()
        assert c["status"] == "clarification_needed" and c["sla_view"]["paused"]
        assert c["sla_view"]["response"]["state"] == "met"
        assert C["ca_admin"].post(f"/requests/{r['id']}/reply", json={"message": "  "}).status_code == 422
        rp = C["ca_admin"].post(f"/requests/{r['id']}/reply", json={"message": "TEST here"})
        assert rp.status_code == 200
        g = ad.get(f"/requests/{r['id']}").json()
        assert g["status"] == "triaged" and not g["sla_view"]["paused"]
        assert len(g["sla"]["pauses"]) == 1 and g["sla"]["pauses"][0]["reason"] == "awaiting_client_info"

    def test_business_hours_after_18(self, C):
        ad = C["admin"]
        cl = {c["name"]: c for c in ad.get("/clients").json()}
        c = cl.get("TEST_SLA_BH") or ad.post("/clients", json={"name": "TEST_SLA_BH"}).json()
        r = ad.post("/requests", json=brief(client_id=c["id"], urgency="normal", impact="")).json()
        ist = ZoneInfo("Europe/Istanbul")
        sub = P(r["submitted_at"]).astimezone(ist)
        due = P(r["sla_view"]["response"]["due_at"]).astimezone(ist)
        expected = add_business_minutes(P(r["submitted_at"]), 240, merge_sla(None)).astimezone(ist)
        assert abs((due - expected).total_seconds()) < 2
        if sub.hour >= 18 or sub.weekday() >= 5:
            assert due.date() > sub.date() and due.weekday() < 5 and 9 <= due.hour < 18

    def test_breach_notifications_dedupe_and_report(self, C, W):
        ad, am = C["admin"], C["am"]
        deadline = max(P(W["breach_acc"]["sla_view"]["resolution"]["due_at"]), P(W["resp"]["sla_view"]["response"]["due_at"]))
        wait = (deadline - datetime.now(timezone.utc)).total_seconds() + 140  # two worker SLA ticks
        if wait > 0:
            time.sleep(wait)
        b = ad.get(f"/requests/{W['breach']['id']}").json()
        assert b["sla_view"]["resolution"]["state"] == "breached"
        rr = ad.get(f"/requests/{W['resp']['id']}").json()
        assert rr["sla_view"]["response"]["state"] == "breached"
        recip = C["am"] if b.get("assignee_id") == W["am"] else C["specialist"]
        n = recip.get("/notifications").json()["items"]
        nb = [x for x in n if x["kind"] == "sla.breached" and b["number"] in x["title"]]
        assert len(nb) == 1, nb  # resolution breach only (response met), deduped across ticks
        na = [x for x in am.get("/notifications").json()["items"] if x["kind"] == "sla.breached" and rr["number"] in x["title"]]
        assert len(na) >= 1 and len({x["title"] for x in na}) == len(na)  # backup = account owner, no duplicates
        res = ad.post(f"/requests/{W['breach']['id']}/resolve").json()
        assert res["sla_view"]["resolution"]["state"] == "missed"
        rows = ad.get("/reports/operations", params={"client_id": W["cA"]}).json()["rows"]
        assert rows[0]["sla_met"] >= 1 and rows[0]["sla_breached"] >= 2


# ---------- Content approval workflow ----------
def up(c, cid, name):
    r = c.post(f"/content/{cid}/versions", files={"file": (name, b"\x89PNG " + name.encode(), "image/png")})
    assert r.status_code == 200, r.text
    return r.json()


class TestContentWorkflow:
    def test_full_flow(self, C, W):
        ad, am, sp, ap, ca = C["admin"], C["am"], C["specialist"], C["ca_approver"], C["ca_admin"]
        ci = ad.post("/content", json={"client_id": W["cA"], "title": "TEST_wf", "internal_notes": "SECRET_NOTE"}).json()
        cid = ci["id"]
        assert ci["status"] == "draft"
        assert ad.post(f"/content/{cid}/internal-review").status_code == 409
        assert ad.post(f"/content/{cid}/complete").status_code == 409
        up(sp, cid, "TEST_v1.png")
        assert ad.get(f"/content/{cid}").json()["status"] == "in_production"
        assert ad.post(f"/content/{cid}/request-approval", json={}).status_code == 409
        r = sp.post(f"/content/{cid}/internal-review")
        assert r.status_code == 200 and r.json()["status"] == "internal_review"
        assert ad.post(f"/content/{cid}/request-approval", json={}).status_code == 409
        assert sp.post(f"/content/{cid}/internal-decision", json={"decision": "approved"}).status_code == 403
        assert am.post(f"/content/{cid}/internal-decision", json={"decision": "changes_requested"}).status_code == 422
        r = am.post(f"/content/{cid}/internal-decision", json={"decision": "changes_requested", "comment": "TEST fix logo"})
        assert r.status_code == 200 and r.json()["status"] == "in_production"
        assert am.post(f"/content/{cid}/internal-decision", json={"decision": "approved"}).status_code == 409
        sp.post(f"/content/{cid}/internal-review")
        r = am.post(f"/content/{cid}/internal-decision", json={"decision": "approved"}).json()
        assert r["status"] == "internal_approved" and r["internal_approved_version_id"] and len(r["internal_reviews"]) == 2
        cy1 = ad.post(f"/content/{cid}/request-approval", json={"message": "TEST"}).json()
        assert cy1["status"] == "pending"
        assert ad.post(f"/content/{cid}/request-approval", json={}).status_code == 409
        cv = ca.get(f"/content/{cid}")
        assert cv.status_code == 200
        assert "internal_reviews" not in cv.json() and "internal_approved_version_id" not in cv.json() and "SECRET_NOTE" not in cv.text
        av = ap.get(f"/approvals/{cy1['id']}").json()
        assert "internal_reviews" not in av["content"] and "internal_approved_version_id" not in av["content"]
        assert ap.post(f"/approvals/{cy1['id']}/decisions", json={"decision": "revision_requested"}).status_code == 422
        r = ap.post(f"/approvals/{cy1['id']}/decisions", json={"decision": "revision_requested", "comment": "TEST bigger"})
        assert r.status_code == 200
        assert ap.post(f"/approvals/{cy1['id']}/decisions", json={"decision": "approved"}).status_code == 409
        assert ad.get(f"/content/{cid}").json()["status"] == "revision_requested"
        assert ad.post(f"/content/{cid}/request-approval", json={}).status_code == 409
        up(sp, cid, "TEST_v2.png")
        g = ad.get(f"/content/{cid}").json()
        assert g["status"] == "in_production" and not g.get("internal_approved_version_id")
        assert ad.post(f"/content/{cid}/request-approval", json={}).status_code == 409
        sp.post(f"/content/{cid}/internal-review")
        ad.post(f"/content/{cid}/internal-decision", json={"decision": "approved"})
        cy2 = ad.post(f"/content/{cid}/request-approval", json={}).json()
        assert cy2["version_no"] == 2
        assert ap.post(f"/approvals/{cy1['id']}/decisions", json={"decision": "approved"}).status_code == 409
        assert ap.post(f"/approvals/{cy2['id']}/decisions", json={"decision": "approved"}).status_code == 200
        assert ap.post(f"/approvals/{cy2['id']}/decisions", json={"decision": "approved"}).status_code == 409
        assert ad.get(f"/content/{cid}").json()["status"] == "approved"
        assert ca.post(f"/content/{cid}/complete").status_code == 403
        r = ad.post(f"/content/{cid}/complete")
        assert r.status_code == 200 and r.json()["status"] == "completed"
        assert ad.post(f"/content/{cid}/complete").status_code == 409

    def test_reject_then_reenter_and_stale_cycle(self, C, W):
        ad, ap = C["admin"], C["ca_approver"]
        cid = ad.post("/content", json={"client_id": W["cA"], "title": "TEST_wf_rej"}).json()["id"]
        up(ad, cid, "TEST_r1.png")
        ad.post(f"/content/{cid}/internal-review")
        ad.post(f"/content/{cid}/internal-decision", json={"decision": "approved"})
        cy = ad.post(f"/content/{cid}/request-approval", json={}).json()
        up(ad, cid, "TEST_r2.png")  # new version -> cycle cancelled, decision on non-latest 409
        assert ap.post(f"/approvals/{cy['id']}/decisions", json={"decision": "approved"}).status_code == 409
        ad.post(f"/content/{cid}/internal-review")
        ad.post(f"/content/{cid}/internal-decision", json={"decision": "approved"})
        cy2 = ad.post(f"/content/{cid}/request-approval", json={}).json()
        assert ap.post(f"/approvals/{cy2['id']}/decisions", json={"decision": "rejected", "comment": ""}).status_code == 422
        assert ap.post(f"/approvals/{cy2['id']}/decisions", json={"decision": "rejected", "comment": "TEST no"}).status_code == 200
        assert ad.get(f"/content/{cid}").json()["status"] == "rejected"
        assert ad.post(f"/content/{cid}/internal-review").status_code == 200


# ---------- AI brief helper & plan import (real LLM calls: 4) ----------
def _mdb():
    c = pymongo.MongoClient("mongodb://localhost:27017", serverSelectionTimeoutMS=3000)
    return c["test_database"]


class TestAI:
    def test_brief_assist_client(self, C):
        r = C["ca_admin"].post("/ai/brief-assist", json={"title": "Yılbaşı kampanyası", "channels": ["instagram"], "purpose": "satış"}, timeout=120)
        assert r.status_code == 200, r.text
        d = r.json()
        assert isinstance(d["suggestions"], dict) and d["suggestions"] and isinstance(d["questions"], list)
        assert all(c in ["instagram", "linkedin", "x", "youtube", "tiktok", "facebook", "web", "email", "print"] for c in d["suggested_channels"])
        assert "impact" not in d["suggestions"] or not d["suggestions"]["impact"]

    def test_brief_assist_perm_and_quota(self, C, users):
        assert C["freelancer"].post("/ai/brief-assist", json={}).status_code == 403
        assert C["ca_approver"].post("/ai/brief-assist", json={}).status_code == 403
        db = _mdb()
        key = f"ai:{users['cb_admin']['user_id']}:{datetime.now(timezone.utc).date().isoformat()}"
        db.counters.update_one({"kind": key}, {"$set": {"seq": 40}}, upsert=False)
        if not db.counters.find_one({"kind": key}):
            agency = db.memberships.find_one({"user_id": users["cb_admin"]["user_id"]})["agency_id"]
            db.counters.insert_one({"agency_id": agency, "kind": key, "seq": 40})
        try:
            assert C["cb_admin"].post("/ai/brief-assist", json={"title": "x"}).status_code == 429
        finally:
            db.counters.delete_one({"kind": key})

    def test_plan_import_errors(self, C, W):
        csv_ = b"Tarih,Kanal,Konu\n2026-11-05,instagram,TEST post\n"
        assert C["ca_admin"].post("/ai/plan-import", files={"file": ("p.csv", csv_)}, data={"client_id": W["cA"]}).status_code == 403
        assert C["other"].post("/ai/plan-import", files={"file": ("p.csv", csv_)}, data={"client_id": W["cA"]}).status_code == 404
        assert C["admin"].post("/ai/plan-import", files={"file": ("p.txt", csv_)}, data={"client_id": W["cA"]}).status_code == 422
        assert C["admin"].post("/ai/plan-import", files={"file": ("p.csv", b"only,header\n")}, data={"client_id": W["cA"]}).status_code == 422

    def test_plan_import_csv_confirm(self, C, W):
        csv_ = ("Tarih;Kanal;Tür;Konu;Metin\n2026-11-05;Instagram;Reel;TEST_Lansman teaser;Yeni ürün geliyor\n"
                "2026-11-07;LinkedIn;Post;TEST_Kurumsal duyuru;Şirket haberi\n2026-11-10;Instagram;Story;TEST_Geri sayım;3 gün kaldı\n").encode()
        r = C["admin"].post("/ai/plan-import", files={"file": ("TEST_plan.csv", csv_, "text/csv")}, data={"client_id": W["cA"]}, timeout=180)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "draft" and len(d["cards"]) == 3, d["cards"]
        assert {c["channel"] for c in d["cards"]} <= {"instagram", "linkedin"}
        assert C["ca_admin"].get(f"/ai/plan-imports/{d['id']}").status_code == 403
        cards = [{k: c[k] for k in ("title", "channel", "content_type", "publish_at", "caption")} for c in d["cards"][:2]]
        cards[0]["title"] = "TEST_edited card"
        assert C["admin"].post(f"/ai/plan-imports/{d['id']}/confirm", json={"cards": []}).status_code == 422
        cf = C["admin"].post(f"/ai/plan-imports/{d['id']}/confirm", json={"cards": cards})
        assert cf.status_code == 200 and cf.json()["created"] == 2
        assert C["admin"].post(f"/ai/plan-imports/{d['id']}/confirm", json={"cards": cards}).status_code == 409
        items = [C["admin"].get(f"/content/{i}").json() for i in cf.json()["content_item_ids"]]
        assert items[0]["title"] == "TEST_edited card" and all(i["status"] == "draft" and i["visibility"] == "internal" for i in items)
        assert C["ca_admin"].get(f"/content/{items[0]['id']}").status_code == 404

    def test_plan_import_xlsx(self, C, W):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["Date", "Channel", "Topic"])
        ws.append([datetime(2026, 12, 1), "tiktok", "TEST_xlsx video"])
        buf = io.BytesIO()
        wb.save(buf)
        r = C["admin"].post("/ai/plan-import", files={"file": ("TEST_plan.xlsx", buf.getvalue())}, data={"client_id": W["cA"]}, timeout=180)
        assert r.status_code == 200, r.text
        assert len(r.json()["cards"]) == 1 and r.json()["cards"][0]["publish_at"].startswith("2026-12-01")
