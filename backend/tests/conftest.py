# Shared fixtures: Clerk test-user tokens, membership ids and idempotent TEST_ world setup for Blacklion Operations
import os
import json
import time
import subprocess
import fcntl

import pytest
import requests


def _base():
    url = os.environ.get("REACT_APP_BACKEND_URL")
    if not url:
        for line in open("/app/frontend/.env"):
            if line.startswith("REACT_APP_BACKEND_URL="):
                url = line.split("=", 1)[1].strip()
    return url.rstrip("/")


BASE_URL = _base()
API = BASE_URL + "/api"
NAMES = {"bl.admin": "admin", "bl.am": "am", "bl.designer": "specialist", "bl.freelancer": "freelancer",
         "clienta.admin": "ca_admin", "clienta.approver": "ca_approver", "clientb.admin": "cb_admin",
         "otheragency.admin": "other"}
CACHE = "/tmp/bl_test_tokens.json"


def _me(token):
    r = requests.get(API + "/me", headers={"Authorization": "Bearer " + token}, timeout=60)
    r.raise_for_status()
    return r.json()["memberships"]


def _raw_tokens():
    with open(CACHE + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < 2400:
            return json.load(open(CACHE))
        out = subprocess.check_output(["/root/.venv/bin/python", "/app/scripts/clerk_test_tokens.py"], timeout=180)
        data = {NAMES[e.split("+")[0]]: {"email": e, **v} for e, v in json.loads(out).items()}
        json.dump(data, open(CACHE, "w"))
        return data


class Client:
    def __init__(self, u):
        self.u = u
        self.s = requests.Session()
        self.s.headers.update({"Authorization": "Bearer " + u["token"]})
        if u.get("mid"):
            self.s.headers["X-Membership-Id"] = u["mid"]

    def __getattr__(self, m):
        def call(path, **kw):
            kw.setdefault("timeout", 60)
            return getattr(self.s, m)(API + path, **kw)
        return call


def _setup_world(users):
    """Idempotently create TEST_ clients/projects in Blacklion and invite every role test user."""
    for u in users.values():
        u["memberships"] = _me(u["token"])
        u["mid"] = u["memberships"][0]["id"] if u["memberships"] else None
    adm = Client(users["admin"])
    cl = {c["name"]: c for c in adm.get("/clients").json()}
    for n in ("TEST_Müşteri A", "TEST_Müşteri B"):
        if n not in cl:
            cl[n] = adm.post("/clients", json={"name": n, "sector": "Test"}).json()
    cA, cB = cl["TEST_Müşteri A"]["id"], cl["TEST_Müşteri B"]["id"]
    invites = [("am", "account_manager", None), ("specialist", "specialist", None), ("freelancer", "freelancer", None),
               ("ca_admin", "client_admin", cA), ("ca_approver", "client_approver", cA), ("cb_admin", "client_admin", cB)]
    for key, role, cid in invites:
        if not users[key]["mid"]:
            adm.post("/members", json={"email": users[key]["email"], "role": role, "client_id": cid})
            users[key]["memberships"] = _me(users[key]["token"])
            users[key]["mid"] = users[key]["memberships"][0]["id"] if users[key]["memberships"] else None
    team = [users["am"]["user_id"], users["specialist"]["user_id"]]
    adm.patch(f"/clients/{cA}", json={"team_user_ids": team})
    pr = {p["name"]: p for p in adm.get("/projects").json()}
    if "TEST_Proje A" not in pr:
        adm.post("/projects", json={"client_id": cA, "name": "TEST_Proje A", "member_ids": [users["specialist"]["user_id"]]})
    if "TEST_Proje B" not in pr:
        adm.post("/projects", json={"client_id": cB, "name": "TEST_Proje B"})
    # Other tenant data
    oth = Client(users["other"])
    ocl = {c["name"]: c for c in oth.get("/clients").json()}
    if "TEST_Other Client" not in ocl:
        oth.post("/clients", json={"name": "TEST_Other Client"})


@pytest.fixture(scope="session")
def users():
    data = _raw_tokens()
    with open(CACHE + ".world.lock", "w") as lk:  # serialize setup across xdist workers (avoid duplicate TEST_ clients)
        fcntl.flock(lk, fcntl.LOCK_EX)
        _setup_world(data)
    return data


@pytest.fixture(scope="session")
def C(users):
    return {k: Client(v) for k, v in users.items()}
