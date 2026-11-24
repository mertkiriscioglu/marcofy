"""Test helper: prints a Clerk sign-in ticket for a test user email. Usage: python clerk_ticket.py <email>"""
import json
import os
import sys
import urllib.parse
import urllib.request

from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
SK = os.environ["CLERK_SECRET_KEY"]


def bapi(path, body=None, method="POST"):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("https://api.clerk.com/v1" + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + SK, "Content-Type": "application/json", "User-Agent": "emergent-test"})
    return json.load(urllib.request.urlopen(req))


email = sys.argv[1]
uid = bapi("/users?" + urllib.parse.urlencode({"email_address": email}), method="GET")[0]["id"]
print(bapi("/sign_in_tokens", {"user_id": uid, "expires_in_seconds": 3600})["token"])
