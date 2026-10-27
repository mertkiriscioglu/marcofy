# Shared fixtures: Clerk test-user tokens + membership ids for Blacklion Operations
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
         "clienta.admin": "ca_admin", "clienta.approver": "ca_approver", "clientb.admin": "cb_admin"}
CACHE = "/tmp/bl_test_tokens.json"


def _tokens():
    with open(CACHE + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        if os.path.exists(CACHE) and time.time() - os.path.getmtime(CACHE) < 2400:
            return json.load(open(CACHE))
        out = subprocess.check_output(["/root/.venv/bin/python", "/app/scripts/clerk_test_tokens.py"], timeout=120)
        data = json.loads(out)
        users = {}
        for email, v in data.items():
            key = NAMES[email.split("+")[0]]
            r = requests.get(API + "/me", headers={"Authorization": "Bearer " + v["token"]}, timeout=30)
            r.raise_for_status()
            ms = r.json()["memberships"]
            users[key] = {"email": email, "token": v["token"], "user_id": v["user_id"],
                          "mid": ms[0]["id"] if ms else None, "memberships": ms}
        json.dump(users, open(CACHE, "w"))
        return users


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


@pytest.fixture(scope="session")
def users():
    return _tokens()


@pytest.fixture(scope="session")
def C(users):
    return {k: Client(v) for k, v in users.items()}
