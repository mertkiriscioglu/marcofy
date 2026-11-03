# Phase 1: auth, tenant isolation (2 agencies), client isolation, roles/rank, mass assignment, clients/projects/tasks CRUD,
# comments/files, dashboard, platform admin
import uuid

import pytest
import requests

from conftest import API

HIDDEN = {"internal_notes", "estimate_hours", "cost", "triage_note", "member_ids", "budget", "team_user_ids"}


def keys(o, acc=None):
    acc = set() if acc is None else acc
    if isinstance(o, dict):
        for k, v in o.items():
            acc.add(k)
            keys(v, acc)
    elif isinstance(o, list):
        for v in o:
            keys(v, acc)
    return acc


def uid():
    return uuid.uuid4().hex[:6]


@pytest.fixture(scope="module")
def ids(C):
    cl = {c["name"]: c for c in C["admin"].get("/clients").json()}
    pr = {p["name"]: p for p in C["admin"].get("/projects").json()}
    ocl = {c["name"]: c for c in C["other"].get("/clients").json()}
    return {"cA": cl["TEST_Müşteri A"]["id"], "cB": cl["TEST_Müşteri B"]["id"], "pA": pr["TEST_Proje A"]["id"],
            "pB": pr["TEST_Proje B"]["id"], "oC": ocl["TEST_Other Client"]["id"]}


def task(C, ids, who="admin", proj="pA", **kw):
    body = {"project_id": ids[proj], "title": "TEST_t_" + uid(), "visibility": "client", "internal_notes": "SECRET_NOTE",
            "estimate_hours": 2, **kw}
    r = C[who].post("/tasks", json=body)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- Auth ----------
class TestAuth:
    @pytest.mark.parametrize("path", ["/me", "/context", "/tasks", "/clients", "/projects", "/overview", "/members",
                                      "/platform/agencies", "/comments?entity_type=task&entity_id=x", "/notifications"])
    def test_401_without_token(self, path):
        assert requests.get(API + path, timeout=30).status_code == 401

    def test_public_endpoints(self):
        assert requests.get(API + "/health", timeout=30).status_code == 200
        assert requests.get(API + "/clerk/config", timeout=30).status_code == 200

    def test_400_without_membership(self, users):
        r = requests.get(API + "/tasks", headers={"Authorization": "Bearer " + users["admin"]["token"]}, timeout=30)
        assert r.status_code == 400

    def test_403_other_users_membership(self, users):
        h = {"Authorization": "Bearer " + users["other"]["token"], "X-Membership-Id": users["admin"]["mid"]}
        assert requests.get(API + "/tasks", headers=h, timeout=30).status_code == 403

    def test_me_and_context(self, C, users):
        for k in ("admin", "am", "specialist", "freelancer", "ca_admin", "ca_approver", "cb_admin", "other"):
            assert users[k]["mid"], f"{k} has no membership"
        ctx = C["admin"].get("/context").json()
        assert ctx["role"] == "agency_admin" and "permissions" in str(ctx.keys())
        assert C["ca_admin"].get("/context").json()["role"] == "client_admin"
        assert C["freelancer"].get("/context").json()["role"] == "freelancer"

    def test_platform_admin_403(self, C):
        for k in ("admin", "other", "ca_admin"):
            assert C[k].get("/platform/agencies").status_code == 403


# ---------- Tenant isolation ----------
class TestTenantIsolation:
    def test_other_agency_cannot_access_blacklion(self, C, ids):
        t = task(C, ids)
        cm = C["admin"].post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_c"}).json()
        f = C["admin"].post("/files", files={"file": ("TEST_a.txt", b"abc", "text/plain")},
                            data={"entity_type": "task", "entity_id": t["id"], "visibility": "client"}).json()
        o = C["other"]
        assert o.get(f"/clients/{ids['cA']}").status_code == 404
        assert o.patch(f"/clients/{ids['cA']}", json={"name": "HACK"}).status_code == 404
        assert o.delete(f"/clients/{ids['cA']}", json={"confirm_name": "TEST_Müşteri A"}).status_code == 404
        assert o.get(f"/projects/{ids['pA']}").status_code == 404
        assert o.patch(f"/projects/{ids['pA']}", json={"name": "HACK"}).status_code == 404
        assert o.delete(f"/projects/{ids['pA']}").status_code == 404
        assert o.get(f"/tasks/{t['id']}").status_code == 404
        assert o.patch(f"/tasks/{t['id']}", json={"version": 1, "title": "HACK"}).status_code == 404
        assert o.delete(f"/tasks/{t['id']}").status_code == 404
        assert o.get(f"/comments?entity_type=task&entity_id={t['id']}").status_code == 404
        assert o.get(f"/files/{f['id']}/download").status_code == 404
        assert o.post("/tasks", json={"project_id": ids["pA"], "title": "TEST_x"}).status_code == 404
        assert o.post("/projects", json={"client_id": ids["cA"], "name": "TEST_x"}).status_code == 404
        blk = {ids["cA"], ids["cB"]}
        assert not ({c["id"] for c in o.get("/clients").json()} & blk)
        assert not [p for p in o.get("/projects").json() if p["client_id"] in blk]
        assert not [x for x in o.get("/tasks").json() if x["client_id"] in blk]
        assert not [x for x in o.get(f"/tasks?client_id={ids['cA']}").json()]
        assert cm["id"]  # sanity

    def test_reverse_blacklion_cannot_access_other(self, C, ids):
        assert C["admin"].get(f"/clients/{ids['oC']}").status_code == 404
        assert C["admin"].post("/projects", json={"client_id": ids["oC"], "name": "TEST_x"}).status_code == 404
        assert ids["oC"] not in {c["id"] for c in C["admin"].get("/clients").json()}

    def test_mass_assignment(self, C, ids, users):
        ag_other = users["other"]["memberships"][0]["agency_id"]
        t = C["admin"].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_ma", "agency_id": ag_other,
                                            "client_id": ids["cB"], "role": "agency_admin"}).json()
        assert t["agency_id"] == users["admin"]["memberships"][0]["agency_id"] and t["client_id"] == ids["cA"]
        c = C["other"].post("/clients", json={"name": "TEST_ma_client_" + uid(), "agency_id": users["admin"]["memberships"][0]["agency_id"]}).json()
        assert c["agency_id"] == ag_other
        C["other"].delete(f"/clients/{c['id']}", json={"confirm_name": c["name"]})


# ---------- Client isolation ----------
class TestClientIsolation:
    def test_cross_client(self, C, ids):
        ta = task(C, ids)
        tb = task(C, ids, proj="pB")
        assert C["cb_admin"].get(f"/tasks/{ta['id']}").status_code == 404
        assert C["ca_admin"].get(f"/tasks/{tb['id']}").status_code == 404
        assert C["cb_admin"].get(f"/projects/{ids['pA']}").status_code == 404
        assert C["ca_admin"].get(f"/tasks/{ta['id']}").status_code == 200
        assert all(x["client_id"] == ids["cA"] for x in C["ca_admin"].get("/tasks").json())
        assert all(x["client_id"] == ids["cA"] for x in C["ca_admin"].get("/projects").json())
        assert all(x["client_id"] == ids["cA"] for x in C["ca_admin"].get("/requests").json())

    def test_client_get_other_client_record(self, C, ids):
        assert C["cb_admin"].get(f"/clients/{ids['cA']}").status_code == 404

    def test_query_param_override(self, C, ids):
        task(C, ids, proj="pB")
        assert C["ca_admin"].get(f"/tasks?client_id={ids['cB']}").json() == []

    def test_hidden_fields(self, C, ids):
        t = task(C, ids)
        for path in ["/tasks", f"/tasks/{t['id']}", "/projects", f"/projects/{ids['pA']}", "/requests", "/overview",
                     f"/clients/{ids['cA']}"]:
            r = C["ca_admin"].get(path)
            assert r.status_code == 200, path
            leak = keys(r.json()) & HIDDEN
            assert not leak, f"{path} leaks {leak}"
            assert "SECRET_NOTE" not in r.text
        r = C["ca_admin"].get("/requests").json()
        assert all("assignee_id" not in x for x in r)

    def test_internal_visibility_hidden(self, C, ids):
        t = task(C, ids, visibility="internal")
        assert C["ca_admin"].get(f"/tasks/{t['id']}").status_code == 404
        p = C["admin"].post("/projects", json={"client_id": ids["cA"], "name": "TEST_int_" + uid(), "visibility": "internal"}).json()
        assert C["ca_admin"].get(f"/projects/{p['id']}").status_code == 404
        assert p["id"] not in [x["id"] for x in C["ca_admin"].get("/projects").json()]
        C["admin"].delete(f"/projects/{p['id']}")

    def test_internal_comments_files(self, C, ids):
        t = task(C, ids)
        C["admin"].post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_int", "visibility": "internal"})
        C["admin"].post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_pub", "visibility": "client"})
        f = C["admin"].post("/files", files={"file": ("TEST_i.txt", b"internal", "text/plain")},
                            data={"entity_type": "task", "entity_id": t["id"], "visibility": "internal"})
        assert f.status_code == 200, f.text
        f2 = C["admin"].post("/files", files={"file": ("TEST_p.txt", b"public", "text/plain")},
                             data={"entity_type": "task", "entity_id": t["id"], "visibility": "client"}).json()
        assert [c["body"] for c in C["ca_admin"].get(f"/comments?entity_type=task&entity_id={t['id']}").json()] == ["TEST_pub"]
        assert [x["id"] for x in C["ca_admin"].get(f"/files?entity_type=task&entity_id={t['id']}").json()] == [f2["id"]]
        assert C["ca_admin"].get(f"/files/{f.json()['id']}/download").status_code == 404
        assert C["ca_admin"].get(f"/files/{f2['id']}/download").content == b"public"
        assert C["cb_admin"].get(f"/files/{f2['id']}/download").status_code == 404
        assert C["admin"].get(f"/files/{f.json()['id']}/download").content == b"internal"
        # client comment forced to client visibility
        c = C["ca_admin"].post("/comments", json={"entity_type": "task", "entity_id": t["id"], "body": "TEST_cl", "visibility": "internal"}).json()
        assert c["visibility"] == "client"


# ---------- Roles ----------
class TestRoles:
    def test_client_roles_cannot_create(self, C, ids):
        for k in ("ca_admin", "ca_approver"):
            assert C[k].post("/clients", json={"name": "TEST_x"}).status_code == 403
            assert C[k].post("/projects", json={"client_id": ids["cA"], "name": "TEST_x"}).status_code == 403
            assert C[k].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_x"}).status_code == 403

    def test_am_scope(self, C, ids):
        assert C["am"].post("/clients", json={"name": "TEST_x"}).status_code == 403
        cl = [c["id"] for c in C["am"].get("/clients").json()]
        assert ids["cA"] in cl and ids["cB"] not in cl
        assert C["am"].get(f"/clients/{ids['cB']}").status_code == 404
        assert C["am"].get(f"/projects/{ids['pB']}").status_code == 404
        assert C["am"].post("/projects", json={"client_id": ids["cB"], "name": "TEST_am_leak"}).status_code == 404

    def test_specialist_scope(self, C, ids, users):
        assert [p["id"] for p in C["specialist"].get("/projects").json()] == [ids["pA"]]
        tb = task(C, ids, proj="pB", assignee_id=users["specialist"]["user_id"])
        tb2 = task(C, ids, proj="pB")
        got = [t["id"] for t in C["specialist"].get("/tasks").json()]
        assert tb["id"] in got and tb2["id"] not in got

    def test_freelancer_scope(self, C, ids, users):
        t = task(C, ids, assignee_id=users["freelancer"]["user_id"])
        o = task(C, ids)
        got = [x["id"] for x in C["freelancer"].get("/tasks").json()]
        assert t["id"] in got and o["id"] not in got
        assert C["freelancer"].get(f"/tasks/{o['id']}").status_code == 404
        fl = C["freelancer"].get(f"/tasks?assignee_id={users['admin']['user_id']}").json()
        assert all(x.get("assignee_id") == users["freelancer"]["user_id"] for x in fl)
        assert C["freelancer"].get(f"/comments?entity_type=project&entity_id={ids['pA']}").status_code == 404

    def test_rank(self, C, ids):
        assert C["am"].post("/members", json={"email": f"test_{uid()}@example.com", "role": "agency_admin"}).status_code == 403
        assert C["ca_admin"].post("/members", json={"email": f"test_{uid()}@example.com", "role": "account_manager"}).status_code == 403
        assert C["specialist"].post("/members", json={"email": f"test_{uid()}@example.com", "role": "freelancer"}).status_code == 403

    def test_client_admin_invite_stamped_own_client(self, C, ids):
        r = C["ca_admin"].post("/members", json={"email": f"test_{uid()}@example.com", "role": "client_contributor", "client_id": ids["cB"]})
        assert r.status_code == 200 and r.json()["client_id"] == ids["cA"]

    def test_last_admin(self, C, users):
        ms = C["other"].get("/members").json()
        me = next(m for m in ms if m["user_id"] == users["other"]["user_id"])
        assert C["other"].patch(f"/members/{me['id']}", json={"role": "specialist"}).status_code in (403, 409)

    def test_suspend_immediate(self, C, users):
        ms = C["admin"].get("/members").json()
        tgt = next(m for m in ms if m["user_id"] == users["ca_approver"]["user_id"])
        try:
            assert C["admin"].patch(f"/members/{tgt['id']}", json={"status": "suspended"}).status_code == 200
            assert C["ca_approver"].get("/tasks").status_code == 403
        finally:
            C["admin"].patch(f"/members/{tgt['id']}", json={"status": "active"})
        assert C["ca_approver"].get("/tasks").status_code == 200


# ---------- CRUD ----------
class TestCrud:
    def test_client_crud(self, C):
        n = "TEST_crud_" + uid()
        c = C["admin"].post("/clients", json={"name": n, "sla": {"enabled": True, "work_start": 8, "work_end": 17}})
        assert c.status_code == 200, c.text
        cid = c.json()["id"]
        assert c.json()["sla"]["work_start"] == 8
        assert C["admin"].patch(f"/clients/{cid}", json={"sector": "Retail"}).json()["sector"] == "Retail"
        assert C["admin"].get(f"/clients/{cid}").json()["sector"] == "Retail"
        assert C["admin"].delete(f"/clients/{cid}", json={"confirm_name": n}).status_code == 200
        assert cid not in [x["id"] for x in C["admin"].get("/clients").json()]
        assert C["admin"].get(f"/clients/{cid}").status_code == 404

    def test_project_crud_soft_delete_cascades(self, C, ids):
        p = C["admin"].post("/projects", json={"client_id": ids["cA"], "name": "TEST_p_" + uid()}).json()
        assert C["admin"].patch(f"/projects/{p['id']}", json={"description": "d"}).json()["description"] == "d"
        t = C["admin"].post("/tasks", json={"project_id": p["id"], "title": "TEST_pt"}).json()
        assert C["admin"].delete(f"/projects/{p['id']}").status_code == 200
        assert C["admin"].get(f"/projects/{p['id']}").status_code == 404
        assert C["admin"].get(f"/tasks/{t['id']}").status_code == 404

    def test_task_lifecycle(self, C, ids, users):
        t = task(C, ids)
        assert t["version"] == 1 and t["number"].startswith("GRV-")
        r = C["admin"].patch(f"/tasks/{t['id']}", json={"version": 1, "title": "TEST_v2"})
        assert r.status_code == 200 and r.json()["version"] == 2
        assert C["admin"].patch(f"/tasks/{t['id']}", json={"version": 1, "title": "stale"}).status_code == 409
        assert C["admin"].patch(f"/tasks/{t['id']}", json={"title": "noversion"}).status_code == 422
        assert C["admin"].patch(f"/tasks/{t['id']}", json={"version": 2, "status": "completed"}).status_code == 409
        assert C["admin"].patch(f"/tasks/{t['id']}", json={"version": 2, "status": "in_progress"}).status_code == 200
        assert C["admin"].get(f"/tasks/{t['id']}").json()["title"] == "TEST_v2"
        sub = C["admin"].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_sub", "parent_task_id": t["id"]}).json()
        assert sub["id"] in [s["id"] for s in C["admin"].get(f"/tasks/{t['id']}").json()["subtasks"]]
        assert C["admin"].post("/tasks", json={"project_id": ids["pB"], "title": "TEST_sub", "parent_task_id": t["id"]}).status_code == 422
        assert C["admin"].delete(f"/tasks/{t['id']}").status_code == 200
        assert C["admin"].get(f"/tasks/{t['id']}").status_code == 404

    def test_assignee_validation_and_mine(self, C, ids, users):
        assert C["admin"].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_bad", "assignee_id": users["ca_admin"]["user_id"]}).status_code == 422
        assert C["admin"].post("/tasks", json={"project_id": ids["pA"], "title": "TEST_bad", "assignee_id": users["other"]["user_id"]}).status_code == 422
        t = task(C, ids, assignee_id=users["admin"]["user_id"])
        mine = C["admin"].get("/tasks?mine=true").json()
        assert t["id"] in [x["id"] for x in mine] and all(x["assignee_id"] == users["admin"]["user_id"] for x in mine)

    def test_limited_fields(self, C, ids, users):
        t = task(C, ids, assignee_id=users["freelancer"]["user_id"])
        assert C["specialist"].patch(f"/tasks/{t['id']}", json={"version": 1, "title": "x"}).status_code == 403
        assert C["freelancer"].patch(f"/tasks/{t['id']}", json={"version": 1, "assignee_id": users["admin"]["user_id"]}).status_code == 403
        assert C["freelancer"].patch(f"/tasks/{t['id']}", json={"version": 1, "status": "in_progress"}).status_code == 200

    def test_overview(self, C):
        ov = C["admin"].get("/overview").json()
        for k in ("delayed_tasks", "my_tasks", "team_load"):
            assert k in ov, k
        print(sorted(ov.keys()))
