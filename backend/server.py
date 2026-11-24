import os
import asyncio
import logging

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from clerk_auth import clerk_router
from core import db, client, new_id, now_iso, init_storage, logger
import routes_org
import routes_work
import routes_requests
import routes_content
import routes_reports
import routes_ai
import routes_export
import routes_platform
import routes_customers
from workers import worker_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

app = FastAPI(title="Marcofy API")
for r in (routes_org, routes_work, routes_requests, routes_content, routes_reports, routes_ai, routes_export, routes_platform, routes_customers):
    app.include_router(r.router)
app.include_router(clerk_router)


@app.get("/api/health")
async def health():
    return {"ok": True}


app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])


async def ensure_indexes():
    await db.users.create_index("user_id", unique=True)
    await db.memberships.create_index([("agency_id", 1), ("email", 1), ("client_id", 1)])
    await db.memberships.create_index([("user_id", 1), ("status", 1)])
    await db.notifications.create_index("dedupe_key", unique=True)
    await db.notifications.create_index([("agency_id", 1), ("recipient_id", 1), ("created_at", -1)])
    await db.notification_deliveries.create_index("dedupe_key", unique=True)
    await db.notification_deliveries.create_index("status")
    for coll in ("clients", "projects", "tasks", "requests", "content_items", "campaigns", "files", "comments",
                 "artifact_versions", "approval_cycles", "approval_decisions", "audit_events", "plan_versions"):
        await db[coll].create_index([("agency_id", 1), ("id", 1)])
    for coll in ("projects", "tasks", "requests", "content_items", "campaigns"):
        await db[coll].create_index([("agency_id", 1), ("client_id", 1)])
    await db.counters.create_index([("agency_id", 1), ("kind", 1)], unique=True)


async def bootstrap():
    agency = await db.agencies.find_one({"slug": "blacklion"}, {"_id": 0})
    if not agency:
        agency = {"id": new_id(), "name": os.environ["AGENCY_NAME"], "slug": "blacklion", "timezone": "Europe/Istanbul",
                  "status": "active", "digest": {"enabled": True, "weekday": 0, "hour": 9}, "created_at": now_iso()}
        await db.agencies.insert_one(dict(agency))
    for email in [e.strip().lower() for e in os.environ.get("ADMIN_EMAIL", "").split(",") if e.strip()]:
        exists = await db.memberships.find_one({"agency_id": agency["id"], "email": email, "side": "agency",
                                                "status": {"$in": ["invited", "active"]}})
        if not exists:
            await db.memberships.insert_one({"id": new_id(), "agency_id": agency["id"], "email": email, "user_id": None,
                                             "role": "agency_admin", "side": "agency", "client_id": None, "status": "invited",
                                             "invited_by": "system", "created_at": now_iso()})


@app.on_event("startup")
async def startup():
    await ensure_indexes()
    await routes_customers.customer_indexes()
    await routes_customers.migrate_customers_v1()
    await bootstrap()
    try:
        await asyncio.to_thread(init_storage)
    except Exception as e:
        logger.error(f"Storage init failed: {e}")
    app.state.worker = asyncio.create_task(worker_loop())


@app.on_event("shutdown")
async def shutdown():
    client.close()
