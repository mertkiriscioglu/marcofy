"""Test helper: ensures Clerk dev test users exist and prints fresh session tokens as JSON.
Usage: python /app/scripts/clerk_test_tokens.py  -> {"email": {"user_id":..., "token":...}}"""
import os
import json
import sys
import urllib.request
import urllib.parse
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
SK = os.environ["CLERK_SECRET_KEY"]
USERS = ["bl.admin+clerk_test@example.com", "bl.am+clerk_test@example.com", "bl.designer+clerk_test@example.com",
         "bl.freelancer+clerk_test@example.com", "clienta.admin+clerk_test@example.com",
         "clienta.approver+clerk_test@example.com", "clientb.admin+clerk_test@example.com"]
PASSWORD = "Test-pass-12345!"


def bapi(path, body=None, method="POST"):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("https://api.clerk.com/v1" + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + SK, "Content-Type": "application/json", "User-Agent": "emergent-test"})
    return json.load(urllib.request.urlopen(req))


def ensure(email):
    found = bapi("/users?" + urllib.parse.urlencode({"email_address": email}), method="GET")
    if found:
        return found[0]["id"]
    first = email.split("+")[0].replace(".", " ").title()
    return bapi("/users", {"email_address": [email], "password": PASSWORD, "skip_password_checks": True, "first_name": first})["id"]


def main():
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    agency = db.agencies.find_one({})
    admin = USERS[0]
    if agency and not db.memberships.find_one({"agency_id": agency["id"], "email": admin, "status": {"$in": ["invited", "active"]}}):
        import uuid
        db.memberships.insert_one({"id": str(uuid.uuid4()), "agency_id": agency["id"], "email": admin, "user_id": None, "role": "agency_admin",
                                   "side": "agency", "client_id": None, "status": "invited", "invited_by": "test-seed",
                                   "created_at": datetime.now(timezone.utc).isoformat()})
    out = {}
    for e in (sys.argv[1:] or USERS):
        uid = ensure(e)
        sess = bapi("/sessions", {"user_id": uid})
        tok = bapi(f"/sessions/{sess['id']}/tokens", {"expires_in_seconds": 3600})["jwt"]
        out[e] = {"user_id": uid, "token": tok}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
