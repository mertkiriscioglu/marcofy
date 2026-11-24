import hashlib

from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from core import db

# Database-backed binary storage (MongoDB GridFS). Callers only see blob ids, so the backend can be swapped later.
_bucket = AsyncIOMotorGridFSBucket(db, bucket_name="blobs")


async def put_blob(data: bytes, filename: str, content_type: str, **meta) -> dict:
    checksum = hashlib.sha256(data).hexdigest()
    oid = await _bucket.upload_from_stream(filename, data, metadata={**meta, "content_type": content_type, "sha256": checksum})
    return {"blob_id": str(oid), "sha256": checksum, "size_bytes": len(data)}


async def get_blob(blob_id: str, agency_id: str):
    from bson import ObjectId
    doc = await db["blobs.files"].find_one({"_id": ObjectId(blob_id), "metadata.agency_id": agency_id})
    if not doc:
        return None, None
    stream = await _bucket.open_download_stream(doc["_id"])
    return await stream.read(), doc["metadata"].get("content_type", "application/octet-stream")


async def delete_blob(blob_id: str, agency_id: str):
    from bson import ObjectId
    doc = await db["blobs.files"].find_one({"_id": ObjectId(blob_id), "metadata.agency_id": agency_id}, {"_id": 1})
    if doc:
        await _bucket.delete(doc["_id"])


async def delete_blobs(agency_id: str, client_id: str | None = None) -> int:
    q = {"metadata.agency_id": agency_id}
    if client_id:
        q["metadata.client_id"] = client_id
    n = 0
    async for doc in db["blobs.files"].find(q, {"_id": 1}):
        await _bucket.delete(doc["_id"])
        n += 1
    return n
