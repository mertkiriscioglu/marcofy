# Blacklion Operations: tenant/role isolation, invites, tasks, requests/SLA, content/approvals, campaigns, reports
import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests

from conftest import API, Client

HIDDEN_ANY = {"internal_notes", "estimate_hours", "triage_note", "budget", "team_user_ids", "cost", "member_ids"}


def walk_keys(o, acc=None):
    acc = set() if acc is None else acc
    if isinstance(o, dict):
        for k, v in o.items():
            acc.add(k)
            walk_keys(v, acc)
    elif isinstance(o, list):
        for v in o:
            walk_keys(v, acc)
    return acc


@pytest.fixture(scope="module")
def ids(C):
    cl = {c["name"]: c for c in C["admin"].get("/clients").json()}
    pr = {p["name"]: p for p in C["admin"].get("/projects").json()}
    return {"cA": cl["TEST_Müşteri A"]["id"], "cB": cl["TEST_Müşteri B"]["id"],
            "pA": pr["TEST_Proje A"]["id"], "pB": pr["TEST_Proje B"]["id"]}


def mk_task(C, ids, **kw):
    body = {"project_id": ids["pA"], "title": "TEST_task " + uuid.uuid4().hex[:6], "visibility": "client",
            "internal_notes": "SECRET_NOTE", "estimate_hours": 3, **kw}
    r = C["admin"].post("/tasks", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def brief(**kw):
    due = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    return {"title": "TEST_talep " + uuid.uuid4().hex[:6], "type": "social_post", "channels": ["instagram"], "format": "1080x1080",
            "purpose": "Lansman", "audience": "Genç", "requested_due_at": due, "urgency": "normal", "submit": True, **kw}


# ---------- Auth basics ----------
class TestAuth:
    def test_no_token_401(self):
        assert requests.get(API + "/me", timeout=30).status_code == 401
        assert requests.get(API + "/tasks", timeout=30).status_code == 401

    def test_other_users_membership_403(self, users):
        s = requests.Session()
        s.headers.update({"Authorization": "Bearer " + users["cb_admin"]["token"], "X-Membership-Id": users["admin"]["mid"]})
        assert s.get(API + "/tasks", timeout=30).status_code == 403

    def test_context_roles(self, C):
        assert C["admin"].get("/context").json()["role"] == "agency_admin"
        assert C["ca_admin"].get("/context").json()["side"] == "client"


# ---------- Isolation matrix ----------
class TestIsolation:
    def test_cross_client_404(self, C, ids):
        t = mk_task(C, ids)
        assert C["cb_admin"].get(f"/tasks/{t['id']}").status_code == 404
        assert C["cb_admin"].get(f"/clients/{ids['cA']}").status_code == 404
        assert C["cb_admin"].get(f"/comments?entity_type=task&entity_id={t['id']}").status_code == 404
        assert C["cb_admin"].get(f"/files?entity_type=task&entity_id={t['id']}").status_code == 404
        assert C["ca_admin"].get(f"/tasks/{t['id']}").status_code == 200

    def test_am_scope(self, C, ids):
        cl = [c["id"] for c in C["am"].get("/clients").json()]
        assert ids["cA"] in cl and ids["cB"] not in cl
        tb = C["admin"].post("/tasks", json={"project_id": ids["pB"], "title": "TEST_B task"}).json()
        assert C["am"].get(f"/tasks/{tb['id']}").status_code == 404
        assert all(t["client_id"] == ids["cA"] for t in C["am"].get("/tasks").json())

    def test_specialist_scope(self, C, ids, users):
        projs = [p["id"] for p in C["specialist"].get("/projects").json()]
        assert projs == [ids["pA"]]
        tb = C["admin"].post("/tasks", json={"project_id": ids["pB"], "title": "TEST_B assigned spec",
                                             "assignee_id": users["specialist"]["user_id"]}).json()
        got = [t["id"] for t in C["specialist"].get("/tasks").json()]
        assert tb["id"] in got  # tasks assigned to them are visible

    def test_freelancer_only_assigned(self, C, ids, users):
        t = mk_task(C, ids, assignee_id=users["freelancer"]["user_id"])
        other = mk_task(C, ids)
        got = [x["id"] for x in C["freelancer"].get("/tasks").json()]
        assert t["id"] in got and other["id"] not in got
        assert C["freelancer"].get("/projects").status_code == 403

    def test_query_param_cannot_override_scope(self, C, ids, users):
        """list_scoped merges extra filters with dict-unpacking -> ?client_id / ?assignee_id override the scope"""
        C["admin"].post("/tasks", json={"project_id": ids["pB"], "title": "TEST_B_visible_q", "visibility": "client",
                                        "assignee_id": users["am"]["user_id"]})
        assert C["ca_admin"].get(f"/tasks?client_id={ids['cB']}").json() == [], "client A sees client B tasks"
        assert C["am"].get(f"/tasks?client_id={ids['cB']}").json() == [], "AM sees non-team client tasks"
        fl = C["freelancer"].get(f"/tasks?assignee_id={users['am']['user_id']}").json()
        assert all(t.get("assignee_id") == users["freelancer"]["user_id"] for t in fl), "freelancer sees others' tasks"

    def test_get_scoped_id_override(self, C, ids):
        """get_scoped does {**scope, 'id': rid} which drops the scope's own id-restriction"""
        assert C["cb_admin"].get(f"/clients/{ids['cA']}").status_code == 404
        assert C["am"].get(f"/clients/{ids['cB']}").status_code == 404
        assert C["freelancer"].get(f"/comments?entity_type=project&entity_id={ids['pB']}").status_code == 404
        assert C["am"].post("/projects", json={"client_id": ids["cB"], "name": "TEST_am_leak"}).status_code == 404

    def test_client_never_sees_hidden_fields(self, C, ids):
        mk_task(C, ids)
        ca = C["ca_admin"]
        for path in ["/tasks", "/requests", "/overview", "/campaigns", f"/clients/{ids['cA']}", "/search?q=TEST", "/projects", "/content"]:
            r = ca.get(path)
            assert r.status_code == 200, (path, r.status_code)
            leak = walk_keys(r.json()) & HIDDEN_ANY
            assert not leak, f"{path} leaks {leak}"
            assert "SECRET_NOTE" not in r.text, path

    def test_client_request_assignee_hidden(self, C, ids):
        """review: client must not receive assignee_id on requests (incl. /overview urgent queue)"""
        r = C["ca_admin"].get("/requests").json()
        assert all("assignee_id" not in x and "triage_note" not in x for x in r)
        ov = C["ca_admin"].get("/overview").json()
        leaks = [x for x in ov.get("urgent_queue", []) if "assignee_id" in x]
        assert not leaks, "overview.urgent_queue leaks assignee_id to client"

    def test_client_internal_comments_files_hidden(self, C, ids):
        t = mk_task(C, ids)
        C["admin"].post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_internal", "visibility": "internal"})
        C["admin"].post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_public", "visibility": "client"})
        f = C["admin"].post("/files", files={"file": ("TEST_int.txt", b"hello", "text/plain")},
                            data={"entity_type": "task", "entity_id": t["id"], "visibility": "internal"})
        assert f.status_code == 200, f.text
        cm = [c["body"] for c in C["ca_admin"].get(f"/comments?entity_type=task&entity_id={t['id']}").json()]
        assert cm == ["TEST_public"]
        assert C["ca_admin"].get(f"/files?entity_type=task&entity_id={t['id']}").json() == []
        assert C["ca_admin"].get(f"/files/{f.json()['id']}/download").status_code == 404
        assert C["admin"].get(f"/files/{f.json()['id']}/download").content == b"hello"

    def test_client_forbidden_endpoints(self, C, ids):
        ca = C["ca_admin"]
        assert ca.post("/clients", json={"name": "TEST_x"}).status_code == 403
        assert ca.get("/audit").status_code == 403
        assert ca.get("/settings").status_code == 403
        assert ca.post("/tasks", json={"project_id": ids["pA"], "title": "TEST_x"}).status_code == 403
        assert C["am"].get("/audit").status_code == 403

    def test_role_grant_above_own_403(self, C, ids):
        r = C["am"].post("/members", json={"email": f"test_{uuid.uuid4().hex[:6]}@example.com", "role": "agency_admin"})
        assert r.status_code == 403
        r = C["ca_approver"].post("/members", json={"email": f"test_{uuid.uuid4().hex[:6]}@example.com", "role": "client_admin"})
        assert r.status_code == 403

    def test_mass_assignment_ignored(self, C, ids):
        r = C["ca_admin"].post("/requests", json={**brief(), "client_id": ids["cB"], "agency_id": "evil"})
        assert r.status_code == 200, r.text
        assert r.json()["client_id"] == ids["cA"] and r.json()["agency_id"] != "evil"
        t = C["admin"].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_ma", "client_id": ids["cB"], "agency_id": "x"}).json()
        assert t["client_id"] == ids["cA"] and t["agency_id"] != "x"


# ---------- Members ----------
class TestMembers:
    def test_invite_list_and_dup(self, C, ids):
        em = f"test_inv_{uuid.uuid4().hex[:6]}@example.com"
        r = C["admin"].post("/members", json={"email": em, "role": "client_approver", "client_id": ids["cA"]})
        assert r.status_code == 200 and r.json()["status"] == "invited"
        assert C["admin"].post("/members", json={"email": em, "role": "client_approver", "client_id": ids["cA"]}).status_code == 409
        # client admin of B cannot see invites of A
        assert em not in [m["email"] for m in C["cb_admin"].get("/members").json()]

    def test_suspend_takes_effect_immediately(self, C, users):
        ms = C["admin"].get("/members").json()
        target = next(m for m in ms if m["user_id"] == users["ca_approver"]["user_id"])
        try:
            r = C["admin"].patch(f"/members/{target['id']}", json={"status": "suspended"})
            assert r.status_code == 200 and r.json()["status"] == "suspended"
            assert C["ca_approver"].get("/approvals").status_code == 403
        finally:
            C["admin"].patch(f"/members/{target['id']}", json={"status": "active"})
        assert C["ca_approver"].get("/approvals").status_code == 200

    def test_last_admin_cannot_be_demoted(self, C, users):
        ms = C["admin"].get("/members").json()
        admins = [m for m in ms if m["role"] == "agency_admin" and m["status"] == "active"]
        me = next(m for m in admins if m["user_id"] == users["admin"]["user_id"])
        # self-change blocked (403); if only one admin, AM cannot touch it either
        assert C["admin"].patch(f"/members/{me['id']}", json={"role": "specialist"}).status_code == 403
        if len(admins) == 1:
            assert C["am"].patch(f"/members/{me['id']}", json={"role": "specialist"}).status_code in (403, 409)


# ---------- Tasks ----------
class TestTasks:
    def test_optimistic_lock(self, C, ids):
        t = mk_task(C, ids)
        r = C["admin"].patch(f"/tasks/{t['id']}", json={"version": 1, "title": "TEST_v2"})
        assert r.status_code == 200 and r.json()["version"] == 2
        assert C["admin"].patch(f"/tasks/{t['id']}", json={"version": 1, "title": "TEST_stale"}).status_code == 409
        assert C["admin"].get(f"/tasks/{t['id']}").json()["title"] == "TEST_v2"

    def test_invalid_transition(self, C, ids):
        t = mk_task(C, ids)
        assert C["admin"].patch(f"/tasks/{t['id']}", json={"version": 1, "status": "completed"}).status_code == 409

    def test_requires_approval_blocks_complete(self, C, ids):
        t = mk_task(C, ids, requires_approval=True, status="in_progress")
        r = C["admin"].patch(f"/tasks/{t['id']}", json={"version": 1, "status": "internal_review"})
        assert r.status_code == 200
        r = C["admin"].patch(f"/tasks/{t['id']}", json={"version": 2, "status": "completed"})
        assert r.status_code == 409

    def test_specialist_limited_fields(self, C, ids, users):
        t = mk_task(C, ids, assignee_id=users["freelancer"]["user_id"])
        assert C["specialist"].patch(f"/tasks/{t['id']}", json={"version": 1, "priority": "P1"}).status_code == 403
        r = C["specialist"].patch(f"/tasks/{t['id']}", json={"version": 1, "status": "planned", "tags": ["x"]})
        assert r.status_code == 200
        assert C["freelancer"].patch(f"/tasks/{t['id']}", json={"version": 2, "assignee_id": None}).status_code == 403
        assert C["freelancer"].patch(f"/tasks/{t['id']}", json={"version": 2, "status": "in_progress"}).status_code == 200


# ---------- Requests & SLA ----------
class TestRequests:
    def test_submit_validation_422(self, C):
        r = C["ca_admin"].post("/requests", json={"title": "", "submit": True})
        assert r.status_code == 422
        assert "Eksik zorunlu alanlar" in r.json()["detail"]

    def test_idempotency(self, C):
        key = uuid.uuid4().hex
        b = brief()
        r1 = C["ca_admin"].post("/requests", json=b, headers={"Idempotency-Key": key}).json()
        r2 = C["ca_admin"].post("/requests", json=b, headers={"Idempotency-Key": key}).json()
        assert r1["id"] == r2["id"]
        assert r1["status"] == "submitted" and r1["sla"]["response_due_at"]

    def test_full_lifecycle(self, C, ids, users):
        ca, ad = C["ca_admin"], C["admin"]
        key = uuid.uuid4().hex
        req = ca.post("/requests", json=brief(urgency="urgent", impact="Lansman kaçar", project_id=ids["pA"]),
                      headers={"Idempotency-Key": key}).json()
        rid = req["id"]
        assert req["sla"]["priority"] == "P2"
        # clarify -> paused
        r = ad.post(f"/requests/{rid}/triage", json={"action": "clarify", "message_to_client": "TEST_detay?"})
        assert r.status_code == 200 and r.json()["status"] == "clarification_needed"
        assert r.json()["sla"]["paused_at"]
        due_before = r.json()["sla"]["resolution_due_at"]
        # client reply -> resumes
        r = ca.post(f"/requests/{rid}/reply", json={"message": "TEST_cevap"})
        assert r.status_code == 200 and r.json()["status"] == "triaged" and not r.json()["sla"]["paused_at"]
        assert r.json()["sla"]["resolution_due_at"] >= due_before
        # accept P1 -> auto-assign
        r = ad.post(f"/requests/{rid}/triage", json={"action": "accept", "priority": "P1", "note": "TEST_triage"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["priority"] == "P1" and j.get("assignee_id")
        assert j["sla"]["priority_confirmed"] is True
        # pause reason validation
        assert ad.post(f"/requests/{rid}/pause", json={"reason": "bored"}).status_code == 422
        # client views: no assignee_id / triage_note, also on idempotent replay
        cv = ca.get(f"/requests/{rid}").json()
        assert "assignee_id" not in cv and "triage_note" not in cv and "TEST_triage" not in str(cv)
        replay = ca.post("/requests", json=brief(), headers={"Idempotency-Key": key}).json()
        assert replay["id"] == rid
        replay_leak = "assignee_id" in replay
        # link task w/ idempotency
        tk = uuid.uuid4().hex
        t1 = ad.post(f"/requests/{rid}/tasks", json={"title": "TEST_req task"}, headers={"Idempotency-Key": tk}).json()
        t2 = ad.post(f"/requests/{rid}/tasks", json={"title": "TEST_req task"}, headers={"Idempotency-Key": tk}).json()
        assert t1["id"] == t2["id"] and t1["request_id"] == rid
        assert ad.get(f"/requests/{rid}").json()["status"] == "linked_to_task"
        assert ca.post(f"/requests/{rid}/close").status_code == 409
        assert ad.post(f"/requests/{rid}/resolve").json()["status"] == "resolved"
        assert ca.post(f"/requests/{rid}/close").json()["status"] == "closed"
        assert C["cb_admin"].get(f"/requests/{rid}").status_code == 404
        assert not replay_leak, "Idempotent replay of POST /requests leaks assignee_id to client"

    def test_business_hours_sla(self):
        import sys
        sys.path.insert(0, "/app/backend")
        from sla import add_business_minutes, merge_sla
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("Europe/Istanbul")
        cal = merge_sla({"holidays": ["2026-01-12"]})
        fri = datetime(2026, 1, 9, 17, 30, tzinfo=tz)  # Friday 17:30
        due = add_business_minutes(fri, 60, cal).astimezone(tz)
        assert (due.year, due.month, due.day, due.hour, due.minute) == (2026, 1, 13, 9, 30)  # skips weekend + Monday holiday


# ---------- Content & approvals ----------
class TestContentApprovals:
    def test_flow(self, C, ids):
        ad, ap = C["admin"], C["ca_approver"]
        ci = ad.post("/content", json={"client_id": ids["cA"], "title": "TEST_içerik", "internal_notes": "SECRET_NOTE",
                                       "publish_at": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()}).json()
        cid = ci["id"]
        assert ad.post(f"/content/{cid}/request-approval", json={}).status_code == 409
        v1 = ad.post(f"/content/{cid}/versions", files={"file": ("TEST_v1.png", b"\x89PNG fake1", "image/png")}, data={"note": "v1"})
        assert v1.status_code == 200, v1.text
        assert v1.json()["version_no"] == 1
        assert ad.post(f"/content/{cid}/request-approval", json={}).status_code == 409  # needs internal approval first
        ad.post(f"/content/{cid}/internal-review"); ad.post(f"/content/{cid}/internal-decision", json={"decision": "approved"})
        cy1 = ad.post(f"/content/{cid}/request-approval", json={"message": "TEST"}).json()
        assert cy1["status"] == "pending"
        notes = ap.get("/notifications").json()["items"]
        assert any(n["kind"] == "approval.requested" and cy1["id"] in n["link"] for n in notes)
        assert ad.post(f"/approvals/{cy1['id']}/decisions", json={"decision": "approved"}).status_code == 403
        assert ap.post(f"/approvals/{cy1['id']}/decisions", json={"decision": "rejected", "comment": ""}).status_code == 422
        # v2 cancels v1 pending cycle
        ad.post(f"/content/{cid}/versions", files={"file": ("TEST_v2.png", b"\x89PNG fake2", "image/png")})
        assert ap.post(f"/approvals/{cy1['id']}/decisions", json={"decision": "approved"}).status_code == 409
        ad.post(f"/content/{cid}/internal-review"); ad.post(f"/content/{cid}/internal-decision", json={"decision": "approved"})
        cy2 = ad.post(f"/content/{cid}/request-approval", json={}).json()
        cv = ap.get(f"/approvals/{cy2['id']}").json()
        assert "SECRET_NOTE" not in str(cv) and len(cv["content"]["versions"]) == 2
        assert C["cb_admin"].get(f"/approvals/{cy2['id']}").status_code == 404
        assert C["cb_admin"].post(f"/approvals/{cy2['id']}/decisions", json={"decision": "approved"}).status_code == 404
        assert ap.post(f"/approvals/{cy2['id']}/decisions", json={"decision": "approved", "comment": "ok"}).status_code == 200
        assert ap.post(f"/approvals/{cy2['id']}/decisions", json={"decision": "approved"}).status_code == 409
        assert ad.get(f"/content/{cid}").json()["status"] == "approved"


# ---------- Campaigns ----------
class TestCampaigns:
    def test_campaign(self, C, ids):
        ad = C["admin"]
        c = ad.post("/campaigns", json={"client_id": ids["cA"], "name": "TEST_kampanya", "period_start": "2026-02-01",
                                         "period_end": "2026-02-28", "budget": 5000, "internal_notes": "SECRET_NOTE"}).json()
        assert ad.patch(f"/campaigns/{c['id']}", json={"status": "completed"}).status_code == 409
        r = ad.patch(f"/campaigns/{c['id']}", json={"status": "planned", "objective": "TEST_obj"})
        assert r.status_code == 200 and len(r.json()["versions"]) == 2
        assert ad.patch(f"/campaigns/{c['id']}", json={"period_end": "2026-01-01"}).status_code == 422
        cv = C["ca_admin"].get(f"/campaigns/{c['id']}")
        assert cv.status_code == 200 and "budget" not in cv.json() and "SECRET_NOTE" not in cv.text
        assert C["cb_admin"].get(f"/campaigns/{c['id']}").status_code == 404
        assert C["ca_admin"].patch(f"/campaigns/{c['id']}", json={"name": "x"}).status_code == 403


# ---------- Reports / audit / notifications ----------
class TestReports:
    def test_reports_scoped(self, C, ids):
        rows = C["admin"].get("/reports/operations").json()["rows"]
        assert {ids["cA"], ids["cB"]} <= {r["client_id"] for r in rows}
        am_rows = C["am"].get("/reports/operations").json()["rows"]
        assert [r["client_id"] for r in am_rows] == [ids["cA"]]
        csv = C["admin"].get("/reports/operations.csv")
        assert csv.status_code == 200 and "Müşteri" in csv.text and "text/csv" in csv.headers["content-type"]
        assert C["ca_admin"].get("/reports/operations").status_code == 403

    def test_audit_and_notifications(self, C):
        a = C["admin"].get("/audit")
        assert a.status_code == 200 and len(a.json()) > 0
        assert "SECRET_NOTE" not in a.text
        n = C["am"].get("/notifications").json()
        assert "items" in n and "unread" in n
        assert all(x["recipient_id"] for x in n["items"])
