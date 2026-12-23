"""Owner-only file transfers. Sessions stay encrypted at rest and never reach React."""
from contextlib import asynccontextmanager
from datetime import timedelta
from hashlib import sha256
import json
from urllib.parse import quote
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, UUID4
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

import document_files
import document_folders
import drive_files
import drive_sync

CHUNK = 4 * 1024 ** 2
MAX_SIZE = 5 * 1024 ** 3
PUBLIC = ("id", "title", "folder", "category", "name", "size", "sha256", "offset", "complete",
          "document_id", "url")


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID4
    name: str = Field(min_length=1, max_length=220)
    title: str = Field(min_length=1, max_length=240)
    folder: document_folders.Folder
    category: str = Field(pattern=r"^[a-z0-9_]{1,60}$")
    size: int = Field(strict=True, gt=0, le=MAX_SIZE)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def access(user, project):
    if (not drive_sync.owner(user) or user.get("role") != "direction" or user.get("disabled")
            or project.get("owner_id") != user["id"]):
        raise HTTPException(403, "Accès réservé à la direction.")
    return {"owner_id": user["id"], "project_id": project["id"]}


async def ready(db, user, project):
    scope = access(user, project)
    if (await drive_sync.status(db, user, project))["state"] != "ready":
        raise HTTPException(409, "Connectez le Drive du studio et préparez les dossiers de ce projet.")
    return scope


def digest(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def public(row):
    return {k: row[k] for k in PUBLIC if k in row}


async def pending(db, user, project):
    scope = access(user, project)
    status = await drive_sync.status(db, user, project)
    rows = db.drive_transfers.find({**scope, "kind": "upload", "complete": False},
                                    {k: 1 for k in PUBLIC}).sort("created_at", -1)
    return {"state": status["state"], "extensions": sorted(document_files.FORMATS),
            "chunk_size": CHUNK, "max_size": MAX_SIZE, "pending": [public(row) async for row in rows]}


async def reserve(db, scope, kind, spec):
    """A retried client request must address exactly the same content and destination."""
    key = {**scope, "kind": kind, "id": spec["id"]}
    initial = {**spec, **key, "complete": False, "offset": 0, "created_at": drive_sync.now().isoformat()}
    if kind == "upload":
        initial["document_id"] = str(uuid4())
        initial["dedupe"] = digest(scope, spec["sha256"], spec["name"], spec["folder"])
    try:
        row = await db.drive_transfers.find_one_and_update(key, {"$setOnInsert": initial},
                    upsert=True, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        row = await db.drive_transfers.find_one(key)
        if not row and kind == "upload":
            row = await db.drive_transfers.find_one({**scope, "dedupe": initial["dedupe"]})
    if not row or any(row.get(k) != v for k, v in spec.items() if k != "id"):
        raise HTTPException(409, "Ce transfert existe déjà avec d’autres paramètres.")
    return row


@asynccontextmanager
async def lease(db, row):
    """Short, renewable per-file lease. Mongo enforces the same check on all workers."""
    query = {"_id": row["_id"], "owner_id": row["owner_id"], "project_id": row["project_id"]}
    token = uuid4().hex
    interval = timedelta(minutes=3)
    now = drive_sync.now()
    locked = await db.drive_transfers.find_one_and_update(
        {**query, "$or": [{"until": {"$exists": False}}, {"until": {"$lte": now}}]},
        {"$set": {"lease": token, "until": now + interval}}, return_document=ReturnDocument.AFTER)
    if not locked:
        raise HTTPException(409, "Transfert en cours. Réessayez dans un instant.")
    key = {**query, "lease": token}

    async def checkpoint(changes):
        values = {k: v for k, v in changes.items() if k in {"fid", "session", "offset", "complete", "url"}}
        update = {"$set": {**values, "until": drive_sync.now() + interval}}
        if values.get("complete"):
            update["$unset"] = {"session": ""}
        elif values.get("complete") is False:
            update["$unset"] = {"url": ""}
            locked.pop("url", None)
        result = await db.drive_transfers.update_one(key, update)
        if not result.matched_count:
            raise HTTPException(409, "Transfert repris par une autre session.")
        locked.update(values)
    try:
        yield locked, checkpoint
    finally:
        await db.drive_transfers.update_one(key, {"$unset": {"lease": "", "until": ""}})


async def register_document(db, row, url):
    """Materialise the reference after Drive integrity checks, including after a lost reply."""
    key = {"owner_id": row["owner_id"], "project_id": row["project_id"], "id": row["document_id"]}
    doc = {**key, "title": row["title"], "folder": row["folder"], "category": row["category"],
           "created_at": row["created_at"], "updated_at": drive_sync.now().isoformat(),
           "external_link": document_files.private_link(url), "awaiting_file": False, "status": "brouillon",
           "drive_file": {k: row[k] for k in ("sha256", "size", "name")}}
    await db.documents.update_one({"_id": "drive:" + row["document_id"]}, {"$setOnInsert": doc}, upsert=True)
    await document_folders.promote(db.documents, doc, drive_sync.now().isoformat())


async def send(db, user, project, row, *, content=None, chunk=None, offset=0):
    async with lease(db, row) as (job, save):
        if job["complete"]:
            if job["kind"] != "upload" or chunk is not None:
                return public(job)
            # A new explicit submission can reattach a deleted reference. Never
            # overwrite a moved document or silently accept a changed Drive file.
            record = await db.documents.find_one({"_id": "drive:" + job["document_id"]},
                                                  {"owner_id": 1, "project_id": 1, "external_link": 1})
            if record and any(record.get(k) != job[k] for k in ("project_id", "owner_id")):
                raise HTTPException(409, "Cette pièce a été déplacée.")
            if record and record.get("external_link") != job["url"]:
                raise HTTPException(409, "Le lien de cette pièce a changé.")
            verified = await drive_files.transfer(db, user, project, dict(job), checkpoint=save)
            if verified["complete"] and not record:
                await register_document(db, job, verified["url"])
            await save(verified)
            return public(job)
        if content is not None:
            result = await drive_files.upload_bytes(db, user, project, job, content, checkpoint=save)
        else:
            if chunk is not None:
                if job["offset"] != offset:
                    raise HTTPException(409, "Position modifiée. Reprenez le transfert.")
                if len(chunk) != min(CHUNK, job["size"] - offset) or not chunk:
                    raise HTTPException(422, "Taille du bloc incorrecte.")
                if not offset:
                    check_format(job["name"], chunk)
            result = await drive_files.transfer(db, user, project, dict(job), chunk=chunk, offset=offset, checkpoint=save)
        if result["complete"] and job["kind"] == "upload":
            await register_document(db, job, result["url"])
        await save(result)
        return public(job)


def check_format(name, chunk):
    extension = name.rsplit(".", 1)[1].lower()
    signatures = document_files.FORMATS[extension]
    if extension == "pln":
        valid = chunk.startswith(signatures) and len(chunk) > len(signatures[0])
    else:
        valid = chunk[:128].lstrip().startswith(signatures)
    if not valid:
        raise HTTPException(422, "Contenu incompatible avec le format annoncé.")


async def start(db, user, project, data):
    scope = await ready(db, user, project)
    if not data.title.strip():
        raise HTTPException(422, "Titre requis.")
    spec = data.model_dump(mode="json")
    spec["name"] = document_files.filename(quote(data.name, safe=""))
    spec["title"] = data.title.strip()
    drive_files.folder_key(spec)
    row = await reserve(db, scope, "upload", spec)
    return await send(db, user, project, row)


async def push(db, user, project, transfer_id, offset, request):
    scope = await ready(db, user, project)
    row = await db.drive_transfers.find_one({**scope, "id": str(transfer_id), "kind": "upload"})
    if not row:
        raise HTTPException(404, "Transfert introuvable.")
    if request.headers.get("content-type", "").split(";")[0].lower() != "application/octet-stream":
        raise HTTPException(415, "Bloc binaire attendu.")
    data = bytearray()
    async for block in request.stream():
        if len(block) + len(data) > CHUNK:
            raise HTTPException(413, "Bloc trop volumineux.")
        data.extend(block)
    return await send(db, user, project, row, chunk=bytes(data), offset=offset)


async def indexes(db):
    await db.drive_transfers.create_index(
        [("owner_id", 1), ("project_id", 1), ("kind", 1), ("id", 1)], unique=True)
    await db.drive_transfers.create_index("dedupe", unique=True, sparse=True)
    await db.drive_preferences.create_index([("owner_id", 1), ("project_id", 1)], unique=True)
