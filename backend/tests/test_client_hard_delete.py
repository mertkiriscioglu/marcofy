# Permanent client delete (agency_admin only): delete-summary, RBAC, tenant isolation, full cascade, revoked client access, reports
import uuid
import pytest
from pymongo import MongoClient

mdb = MongoClient("mongodb://localhost:27017")["test_database"]
COLLS = ("projects", "tasks", "campaigns", "content_items", "requests", "files", "artifact_versions",
         "approval_cycles", "plan_versions", "plan_imports", "comments")


@pytest.fixture(scope="module")
def W(C, users):
    ad = C["admin"]
    name = "TEST_Delete " + uuid.uuid4().hex[:6]
    c = ad.post("/clients", json={"name": name, "sector": "Test"}).json()
    cid = c["id"]
    p = ad.post("/projects", json={"client_id": cid, "name": "TEST_Del proj"}).json()
    t = ad.post("/tasks", json={"project_id": p["id"], "title": "TEST_Del task", "visibility": "client"}).json()
    t2 = ad.post("/tasks", json={"project_id": p["id"], "title": "TEST_Del task2"}).json()
    ad.post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_c", "visibility": "client"})
    f = ad.post("/files", files={"file": ("TEST_d.txt", b"abc", "text/plain")},
                data={"entity_type": "task", "entity_id": t["id"], "visibility": "client"}).json()
    cp = ad.post("/campaigns", json={"client_id": cid, "name": "TEST_Del camp", "period_start": "2026-01-01",
                                     "period_end": "2026-01-31"}).json()
    ci = ad.post("/content", json={"client_id": cid, "title": "TEST_Del content"}).json()
    ad.post(f"/content/{ci['id']}/versions", files={"file": ("TEST_v1.png", b"\x89PNG x", "image/png")})
    ad.post(f"/content/{ci['id']}/internal-review")
    ad.post(f"/content/{ci['id']}/internal-decision", json={"decision": "approved"})
    cy = ad.post(f"/content/{ci['id']}/request-approval", json={"message": "TEST"}).json()
    rq = ad.post("/requests", json={"client_id": cid, "title": "TEST_Del req", "type": "social_post", "channels": ["instagram"],
                                    "format": "1080x1080", "purpose": "TEST purpose", "audience": "TEST audience", "urgency": "urgent",
                                    "impact": "TEST impact", "submit": True,
                                    "requested_due_at": "2027-01-01T10:00:00+00:00"}).json()
    assert rq.get("id"), rq
    # cb_admin gets a second membership (client_approver) in the TEST_Delete client
    inv = ad.post("/members", json={"email": users["cb_admin"]["email"], "role": "client_approver", "client_id": cid})
    assert inv.status_code == 200, inv.text
    ms = C["cb_admin"].get("/me").json()["memberships"]
    del_mid = next(m["id"] for m in ms if m.get("client_id") == cid)
    keep_mid = next(m["id"] for m in ms if m.get("client_id") != cid)
    from conftest import Client
    cbd = Client({**users["cb_admin"], "mid": del_mid})
    dec = cbd.post(f"/approvals/{cy.get('id')}/decisions", json={"decision": "approved"})
    cbd.post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_client_c"})
    ids = {"cid": cid, "name": name, "pid": p["id"], "tids": [t["id"], t2["id"]], "fid": f.get("id"), "camp": cp.get("id"),
           "ci": ci["id"], "cy": cy.get("id"), "rq": rq.get("id"), "del_mid": del_mid, "keep_mid": keep_mid, "cbd": cbd,
           "dec_status": dec.status_code}
    yield ids
    # safety cleanup if delete test failed
    if mdb.clients.find_one({"id": cid}):
        ad.delete(f"/clients/{cid}", json={"confirm_name": name})


class TestDeleteSummary:
    def test_admin_summary_counts(self, C, W):
        r = C["admin"].get(f"/clients/{W['cid']}/delete-summary")
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["name"] == W["name"] and d["id"] == W["cid"]
        c = d["counts"]
        assert c["projects"] == 1 and c["tasks"] == 2 and c["campaigns"] == 1 and c["content_items"] == 1
        assert c["approvals"] == 1, c
        assert c["requests"] == 1, c
        assert c["files"] >= 2, c  # task file + content version file
        assert c["client_users"] == 1, c
        assert W["dec_status"] == 200

    @pytest.mark.parametrize("role", ["am", "specialist", "freelancer", "ca_admin", "cb_admin"])
    def test_non_admin_summary_forbidden(self, C, W, role):
        assert C[role].get(f"/clients/{W['cid']}/delete-summary").status_code == 403

    def test_other_agency_summary_404(self, C, W):
        assert C["other"].get(f"/clients/{W['cid']}/delete-summary").status_code == 404


class TestDeleteGuards:
    @pytest.mark.parametrize("role", ["am", "specialist", "freelancer", "ca_admin"])
    def test_non_admin_delete_forbidden(self, C, W, role):
        assert C[role].delete(f"/clients/{W['cid']}", json={"confirm_name": W["name"]}).status_code == 403

    def test_other_agency_delete_404(self, C, W):
        assert C["other"].delete(f"/clients/{W['cid']}", json={"confirm_name": W["name"]}).status_code == 404

    def test_name_mismatch_422(self, C, W):
        r = C["admin"].delete(f"/clients/{W['cid']}", json={"confirm_name": W["name"] + "x"})
        assert r.status_code == 422
        r2 = C["admin"].delete(f"/clients/{W['cid']}", json={"confirm_name": W["name"].lower()})
        assert r2.status_code == 422
        assert C["admin"].delete(f"/clients/{W['cid']}").status_code == 422
        assert mdb.clients.find_one({"id": W["cid"]})


class TestDeleteCascade:
    def test_delete_and_verify(self, C, W, users):
        aid = users["admin"]["memberships"][0]["agency_id"]
        cid = W["cid"]
        before = {c: mdb[c].count_documents({"client_id": cid}) for c in COLLS}
        assert before["projects"] == 1 and before["artifact_versions"] >= 1 and before["comments"] >= 1
        assert before["plan_versions"] >= 1
        r = C["admin"].delete(f"/clients/{cid}", json={"confirm_name": W["name"]})
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is True
        left = {c: mdb[c].count_documents({"client_id": cid}) for c in COLLS}
        assert all(v == 0 for v in left.values()), left
        assert mdb.approval_decisions.count_documents({"approval_cycle_id": W["cy"]}) == 0
        assert mdb.memberships.count_documents({"client_id": cid}) == 0
        assert mdb.clients.count_documents({"id": cid}) == 0
        ent_ids = [cid, W["pid"], *W["tids"], W["fid"], W["camp"], W["ci"], W["cy"], W["rq"]]
        ent_ids = [x for x in ent_ids if x]
        for x in ent_ids:
            assert mdb.notifications.count_documents({"link": {"$regex": x}}) == 0, x
            assert mdb.notification_deliveries.count_documents({"link": {"$regex": x}}) == 0, x
        ev = list(mdb.audit_events.find({"entity_id": {"$in": ent_ids}}, {"_id": 0}))
        assert len(ev) == 1 and ev[0]["action"] == "permanently_deleted", ev
        assert ev[0]["new"]["name"] == W["name"]
        n = mdb.notifications.find_one({"agency_id": aid, "recipient_id": users["admin"]["user_id"], "kind": "client_deleted",
                                        "body": {"$regex": W["name"]}})
        assert n and n["title"] == "Müşteri silindi"
        assert mdb.notification_deliveries.count_documents({"subject": "Müşteri silindi", "lines": {"$regex": W["name"]}}) == 0
        assert C["admin"].get(f"/clients/{cid}").status_code == 404
        assert C["admin"].get(f"/projects/{W['pid']}").status_code == 404
        assert C["admin"].get(f"/tasks/{W['tids'][0]}").status_code == 404

    def test_revoked_client_user(self, C, W):
        r = W["cbd"].get("/context")
        assert r.status_code == 403 and "erişiminiz yok" in r.json()["detail"]
        assert C["cb_admin"].get("/context").status_code == 200
        ms = C["cb_admin"].get("/me").json()["memberships"]
        assert W["keep_mid"] in [m["id"] for m in ms] and W["del_mid"] not in [m["id"] for m in ms]

    def test_reports_exclude(self, C, W):
        r = C["admin"].get("/reports/operations")
        assert r.status_code == 200
        assert W["cid"] not in [x["client_id"] for x in r.json()["rows"]]
        assert W["cid"] not in [c["id"] for c in C["admin"].get("/clients").json()]

    def test_second_delete_404(self, C, W):
        assert C["admin"].delete(f"/clients/{W['cid']}", json={"confirm_name": W["name"]}).status_code == 404
