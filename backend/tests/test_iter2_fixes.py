# Iteration 2 retests: scope narrowing via query params, get_scoped id, idempotent replay redaction, client delete cascade, file upload
import uuid
from datetime import datetime, timedelta, timezone

import pytest

HIDDEN_REQ = {"assignee_id", "triage_note", "internal_notes"}


@pytest.fixture(scope="module")
def ids(C):
    cl = {c["name"]: c for c in C["admin"].get("/clients").json()}
    pr = {p["name"]: p for p in C["admin"].get("/projects").json()}
    return {"cA": cl["TEST_Müşteri A"]["id"], "cB": cl["TEST_Müşteri B"]["id"],
            "pA": pr["TEST_Proje A"]["id"], "pB": pr["TEST_Proje B"]["id"]}


def brief(**kw):
    due = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    return {"title": "TEST_it2 " + uuid.uuid4().hex[:6], "type": "social_post", "channels": ["instagram"], "format": "1080x1080",
            "purpose": "Lansman", "audience": "Genç", "requested_due_at": due, "urgency": "normal", "submit": True, **kw}


# ---------- Fix 1: query params only narrow ----------
class TestQueryNarrowing:
    def test_seed_b_task(self, C, ids, users):
        r = C["admin"].post("/tasks", json={"project_id": ids["pB"], "title": "TEST_it2_B", "visibility": "client",
                                            "assignee_id": users["am"]["user_id"]})
        assert r.status_code == 200, r.text

    @pytest.mark.parametrize("path", ["/tasks?client_id={cB}", "/projects?client_id={cB}", "/requests?client_id={cB}",
                                      "/tasks?project_id={pB}", "/campaigns?client_id={cB}", "/content?client_id={cB}"])
    def test_client_a_cannot_widen(self, C, ids, path):
        r = C["ca_admin"].get(path.format(**ids))
        assert r.status_code == 200, r.text
        # client-side ignores client_id param; must only ever return own client A rows
        assert all(x["client_id"] == ids["cA"] for x in r.json()), f"{path} leaked other-client rows"

    @pytest.mark.parametrize("path", ["/tasks?client_id={cB}", "/projects?client_id={cB}", "/requests?client_id={cB}",
                                      "/tasks?project_id={pB}"])
    def test_am_cannot_widen(self, C, ids, path):
        r = C["am"].get(path.format(**ids))
        assert r.status_code in (200, 404), r.text
        if r.status_code == 200:
            assert r.json() == [], f"{path} leaked {len(r.json())} rows"

    def test_freelancer_assignee_param(self, C, users):
        r = C["freelancer"].get(f"/tasks?assignee_id={users['am']['user_id']}")
        assert r.status_code == 200
        assert r.json() == []

    def test_status_narrows(self, C, ids):
        all_a = C["ca_admin"].get("/tasks").json()
        planned = C["ca_admin"].get("/tasks?status=planned").json()
        assert len(planned) <= len(all_a)
        assert all(t["status"] == "planned" and t["client_id"] == ids["cA"] for t in planned)

    def test_admin_filter_still_works(self, C, ids):
        r = C["admin"].get(f"/tasks?client_id={ids['cB']}").json()
        assert r and all(t["client_id"] == ids["cB"] for t in r)


# ---------- Fix 2: get_scoped id ----------
class TestGetScoped:
    def test_cb_cannot_get_client_a(self, C, ids):
        assert C["cb_admin"].get(f"/clients/{ids['cA']}").status_code == 404
        assert C["cb_admin"].get(f"/projects/{ids['pA']}").status_code == 404

    def test_ca_gets_own_client(self, C, ids):
        r = C["ca_admin"].get(f"/clients/{ids['cA']}")
        assert r.status_code == 200 and r.json()["id"] == ids["cA"]

    def test_am_non_team(self, C, ids):
        assert C["am"].get(f"/clients/{ids['cB']}").status_code == 404
        assert C["am"].get(f"/projects/{ids['pB']}").status_code == 404
        assert C["am"].post("/projects", json={"client_id": ids["cB"], "name": "TEST_it2_leak"}).status_code == 404

    def test_freelancer_comments(self, C, ids):
        for pid in (ids["pA"], ids["pB"]):
            assert C["freelancer"].get(f"/comments?entity_type=project&entity_id={pid}").status_code in (403, 404)


# ---------- Idempotent replay redaction ----------
class TestIdempotencyReplay:
    def test_replay_no_hidden_fields(self, C, users):
        key = uuid.uuid4().hex
        b = brief()
        r1 = C["ca_admin"].post("/requests", json=b, headers={"Idempotency-Key": key})
        assert r1.status_code == 200, r1.text
        rid = r1.json()["id"]
        # staff triages/assigns so the doc now holds hidden fields
        a = C["admin"].post(f"/requests/{rid}/assign", json={"assignee_id": users["am"]["user_id"]})
        assert a.status_code == 200, a.text
        tr = C["admin"].post(f"/requests/{rid}/triage", json={"action": "accept", "priority": "P3", "note": "SECRET_TRIAGE"})
        assert tr.status_code == 200, tr.text
        r2 = C["ca_admin"].post("/requests", json=b, headers={"Idempotency-Key": key})
        assert r2.status_code == 200
        d = r2.json()
        assert d["id"] == rid
        assert not (set(d) & HIDDEN_REQ), set(d) & HIDDEN_REQ
        assert "SECRET_" not in r2.text


# ---------- Delete client cascade ----------
class TestDeleteCascade:
    def test_cascade(self, C):
        adm = C["admin"]
        before = adm.get("/overview").json()
        c = adm.post("/clients", json={"name": "TEST_it2_cascade_" + uuid.uuid4().hex[:4], "sector": "Test"}).json()
        p = adm.post("/projects", json={"client_id": c["id"], "name": "TEST_it2_cascade_proj"}).json()
        t = adm.post("/tasks", json={"project_id": p["id"], "title": "TEST_it2_cascade_task", "visibility": "client",
                                     "due_at": (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()}).json()
        mid = adm.get("/overview").json()
        assert mid["open_tasks"] == before["open_tasks"] + 1
        assert mid["delayed_count"] == before["delayed_count"] + 1
        d = adm.delete(f"/clients/{c['id']}", json={"confirm_name": c["name"]})
        assert d.status_code == 200, d.text
        assert adm.get(f"/clients/{c['id']}").status_code == 404
        assert adm.get(f"/projects/{p['id']}").status_code == 404
        assert adm.get(f"/tasks/{t['id']}").status_code == 404
        assert all(x["id"] != p["id"] for x in adm.get("/projects").json())
        assert all(x["id"] != t["id"] for x in adm.get("/tasks").json())
        after = adm.get("/overview").json()
        assert after["open_tasks"] == before["open_tasks"]
        assert after["delayed_count"] == before["delayed_count"]


# ---------- File upload happy path (502 path verified by code review) ----------
class TestFiles:
    def test_upload_ok(self, C, ids):
        t = C["admin"].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_it2_file", "visibility": "client"}).json()
        r = C["admin"].post("/files", files={"file": ("TEST_it2.txt", b"hello", "text/plain")},
                            data={"entity_type": "task", "entity_id": t["id"], "visibility": "client"})
        assert r.status_code == 200, r.text
        assert "storage_path" not in r.json()

    def test_bad_ext_422(self, C, ids):
        t = C["admin"].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_it2_file2", "visibility": "client"}).json()
        r = C["admin"].post("/files", files={"file": ("TEST_x.exe", b"MZ", "application/octet-stream")},
                            data={"entity_type": "task", "entity_id": t["id"]})
        assert r.status_code == 422
