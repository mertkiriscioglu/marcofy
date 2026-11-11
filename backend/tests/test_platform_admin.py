# Platform super-admin management: agency edit/delete, agency admins, client workspaces (routes_platform.py)
# NOTE: no Clerk test user is in PLATFORM_ADMIN_EMAIL, so positive flows are tested in-process (method level, auth bypassed
# with a fake platform user); HTTP tests cover the 401/403 gate for every non-platform role.
import os
import sys
import json
import uuid
import asyncio
import subprocess

import pytest
import requests
from fastapi import HTTPException

from conftest import API

sys.path.insert(0, "/app/backend")
import routes_platform as rp  # noqa: E402
import routes_org as ro  # noqa: E402
from core import db  # noqa: E402

TMP_EMAIL = "plat.tmp+clerk_test@example.com"
FAKE = {"user_id": "TEST_platform_tester", "name": "TEST Platform Tester", "email": "platform.tester@example.com",
        "emails": ["platform.tester@example.com"]}
LOOP = asyncio.new_event_loop()


def run(coro):
    return LOOP.run_until_complete(coro)


def code(coro):
    try:
        run(coro)
    except HTTPException as e:
        return e.status_code
    return 200


@pytest.fixture(scope="module")
def tmp_user():
    out = json.loads(subprocess.check_output(["/root/.venv/bin/python", "/app/scripts/clerk_test_tokens.py", TMP_EMAIL], timeout=180))
    return out[TMP_EMAIL]


@pytest.fixture(scope="module")
def agency_ids():
    ids = []
    yield ids
    for aid in ids:  # cleanup only agencies this module created
        a = run(db.agencies.find_one({"id": aid}, {"_id": 0, "name": 1}))
        if a:
            run(rp.delete_agency(aid, rp.ConfirmIn(confirm_name=a["name"]), FAKE))


def _new_agency(ids, admin_email):
    a = run(ro.platform_create_agency(ro.AgencyIn(name=f"TEST_Plat {uuid.uuid4().hex[:6]}", admin_email=admin_email), FAKE))
    ids.append(a["id"])
    return a


PLATFORM_PATHS = [("get", "/platform/agencies"), ("post", "/platform/agencies"), ("patch", "/platform/agencies/x"),
                  ("get", "/platform/agencies/x/delete-summary"), ("delete", "/platform/agencies/x"),
                  ("get", "/platform/agencies/x/admins"), ("post", "/platform/agencies/x/admins"),
                  ("delete", "/platform/agencies/x/admins/y"), ("get", "/platform/agencies/x/clients"),
                  ("post", "/platform/agencies/x/clients"), ("get", "/platform/agencies/x/clients/y/delete-summary"),
                  ("delete", "/platform/agencies/x/clients/y")]


# ---------- Auth gate (HTTP, public URL) ----------
class TestPlatformGate:
    def test_no_token_401(self):
        for m, p in PLATFORM_PATHS:
            r = getattr(requests, m)(API + p, json={}, timeout=60)
            assert r.status_code == 401, (m, p, r.status_code)

    @pytest.mark.parametrize("who", ["admin", "am", "specialist", "freelancer", "ca_admin", "ca_approver", "cb_admin", "other"])
    def test_non_platform_403(self, C, who):
        for m, p in PLATFORM_PATHS:
            body = {"name": "TEST_x", "admin_email": "a@b.com", "email": "a@b.com", "confirm_name": "x"}
            r = getattr(C[who], m)(p, json=body)
            assert r.status_code == 403, (who, m, p, r.status_code, r.text[:200])


# ---------- Agency edit ----------
class TestAgencyEdit:
    def test_patch_name_timezone(self, agency_ids):
        a = _new_agency(agency_ids, "TEST_edit_admin@example.com")
        new = a["name"] + " Renamed"
        out = run(rp.update_agency(a["id"], rp.AgencyPatch(name=new, timezone="Europe/Berlin"), FAKE))
        assert out["name"] == new and out["timezone"] == "Europe/Berlin"
        got = run(db.agencies.find_one({"id": a["id"]}, {"_id": 0}))
        assert got["name"] == new and got["timezone"] == "Europe/Berlin"
        assert code(rp.update_agency(a["id"], rp.AgencyPatch(timezone="Mars/Olympus"), FAKE)) == 422
        assert code(rp.update_agency("nope", rp.AgencyPatch(name="TEST_zz"), FAKE)) == 404
        assert run(db.agencies.find_one({"id": a["id"]}, {"_id": 0}))["timezone"] == "Europe/Berlin"


# ---------- Agency admins ----------
class TestAgencyAdmins:
    def test_admin_invite_dup_remove_last(self, agency_ids):
        a = _new_agency(agency_ids, "TEST_first_admin@example.com")
        aid = a["id"]
        lst = run(rp.list_admins(aid, FAKE))
        assert len(lst) == 1 and lst[0]["email"] == "test_first_admin@example.com" and lst[0]["status"] == "invited"
        assert code(rp.remove_admin(aid, lst[0]["id"], FAKE)) == 422
        m2 = run(rp.add_admin(aid, rp.EmailIn(email="TEST_second_admin@example.com"), FAKE))
        assert m2["email"] == "test_second_admin@example.com" and m2["status"] == "invited"
        doc = run(db.memberships.find_one({"id": m2["id"]}, {"_id": 0}))
        assert doc["role"] == "agency_admin" and doc["side"] == "agency" and doc["agency_id"] == aid
        assert code(rp.add_admin(aid, rp.EmailIn(email="test_second_admin@example.com"), FAKE)) == 409
        assert len(run(rp.list_admins(aid, FAKE))) == 2
        assert run(rp.remove_admin(aid, m2["id"], FAKE))["ok"] is True
        assert len(run(rp.list_admins(aid, FAKE))) == 1
        assert code(rp.remove_admin(aid, "nope", FAKE)) == 404


# ---------- Client workspaces ----------
class TestPlatformClients:
    def test_client_create_summary_delete(self, agency_ids):
        a = _new_agency(agency_ids, "TEST_cl_admin@example.com")
        aid = a["id"]
        c = run(rp.create_client(aid, rp.PlatformClientIn(name="TEST_PlatClient", sector="Retail", admin_email="TEST_ca@example.com"), FAKE))
        cid = c["id"]
        assert c["name"] == "TEST_PlatClient" and c["sector"] == "Retail"
        m = run(db.memberships.find_one({"agency_id": aid, "client_id": cid}, {"_id": 0}))
        assert m["role"] == "client_admin" and m["side"] == "client" and m["status"] == "invited"
        lst = run(rp.list_clients(aid, FAKE))
        assert [x["id"] for x in lst] == [cid] and lst[0]["client_users"] == 1
        # some linked data
        run(db.projects.insert_one({"id": "TEST_p_" + cid, "agency_id": aid, "client_id": cid, "name": "TEST_P"}))
        run(db.tasks.insert_one({"id": "TEST_t_" + cid, "agency_id": aid, "client_id": cid, "title": "TEST_T"}))
        s = run(rp.client_summary(aid, cid, FAKE))
        assert s["name"] == "TEST_PlatClient" and s["counts"]["projects"] == 1 and s["counts"]["tasks"] == 1
        assert s["counts"]["client_users"] == 1
        assert code(rp.delete_client(aid, cid, rp.ConfirmIn(confirm_name="wrong"), FAKE)) == 422
        out = run(rp.delete_client(aid, cid, rp.ConfirmIn(confirm_name="TEST_PlatClient"), FAKE))
        assert out["ok"] is True
        assert run(db.clients.find_one({"id": cid})) is None
        for coll in ("projects", "tasks", "memberships"):
            assert run(db[coll].count_documents({"agency_id": aid, "client_id": cid})) == 0, coll
        assert code(rp.client_summary(aid, cid, FAKE)) == 404
        assert run(rp.list_clients(aid, FAKE)) == []
        # admin membership of the agency is untouched
        assert len(run(rp.list_admins(aid, FAKE))) == 1


# ---------- Agency permanent delete ----------
class TestAgencyDelete:
    def test_delete_agency_full_purge(self, agency_ids, tmp_user):
        a = _new_agency(agency_ids, TMP_EMAIL)
        aid = a["id"]
        h = {"Authorization": "Bearer " + tmp_user["token"]}
        me = requests.get(API + "/me", headers=h, timeout=60).json()
        mid = next(m["id"] for m in me["memberships"] if m["agency_id"] == aid)  # invite claimed on sign-in
        assert requests.get(API + "/context", headers={**h, "X-Membership-Id": mid}, timeout=60).status_code == 200
        c = run(rp.create_client(aid, rp.PlatformClientIn(name="TEST_DelClient", sector="X"), FAKE))
        run(db.projects.insert_one({"id": "TEST_p_" + aid, "agency_id": aid, "client_id": c["id"], "name": "TEST_P"}))
        s = run(rp.agency_delete_summary(aid, FAKE))
        assert s["name"] == a["name"] and s["counts"]["clients"] == 1 and s["counts"]["projects"] == 1
        assert s["counts"]["memberships"] >= 1
        assert code(rp.delete_agency(aid, rp.ConfirmIn(confirm_name=a["name"] + "x"), FAKE)) == 422
        assert run(db.agencies.find_one({"id": aid})) is not None
        out = run(rp.delete_agency(aid, rp.ConfirmIn(confirm_name=a["name"]), FAKE))
        assert out["ok"] is True and out["records_removed"] >= 4
        assert run(db.agencies.find_one({"id": aid})) is None
        for coll in run(db.list_collection_names()):
            if coll != "users":
                assert run(db[coll].count_documents({"agency_id": aid})) == 0, coll
        ev = run(db.audit_events.find_one({"agency_id": "__platform__", "entity_id": aid, "action": "tenant_permanently_deleted"}, {"_id": 0}))
        assert ev and ev["new"]["name"] == a["name"]
        assert requests.get(API + "/context", headers={**h, "X-Membership-Id": mid}, timeout=60).status_code == 403
        me2 = requests.get(API + "/me", headers=h, timeout=60).json()
        assert all(m["agency_id"] != aid for m in me2["memberships"])
        assert code(rp.agency_delete_summary(aid, FAKE)) == 404
