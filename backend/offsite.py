"""Explicit, operator-scheduled export of a verified encrypted daily archive.

No web route or automatic startup. Requires separate opt-in and private Workspace
authorization. Only the encrypted vault file, never its key, is transferred.
"""
import argparse
import asyncio
from datetime import date, datetime, timezone
import hashlib
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import time

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern

import archive_cycle
import drive_files
import drive_sync as drive
import reminders

JOBS = "smk_vault.offsite"
LEASE = 15 * 60


def enabled():
    return (os.getenv("SMK_OFFSITE") == "drive" and not reminders.locked() and drive.configured()
            and bool(os.getenv("FOUNDER_EMAIL", "").strip()) and bool(os.getenv("SMK_BACKUP_KEY"))
            and bool(os.getenv("DB_NAME_ORG")) and bool(os.getenv("DB_NAME"))
            and os.getenv("DB_NAME") != os.getenv("DB_NAME_ORG"))


def _read(day):
    with TemporaryDirectory(prefix="smk-offsite-") as folder:
        path = Path(folder) / "archive.smkbackup"
        archive_cycle.download(day, path)
        if not 0 < path.stat().st_size <= archive_cycle.LIMIT:
            raise ValueError("Invalid archive")
        return path.read_bytes()


async def _prepare_folder(db, user):
    token = await db.drive_tokens.find_one({"_id": user["id"]})
    key = user["id"] + ":vault-v26"
    async with drive.private_http() as http:
        await drive.refresh_access(http, token)
        ids = []
        if not await db.drive_folders.find_one({"_id": key}):
            response = await http.get(drive.API + "/files/generateIds", params={"count": 1})
            ids = response.raise_for_status().json()["ids"]
        await drive.ensure_folder(db, http, ids, key, "SMK – Sauvegardes chiffrées", None)


async def copy(db, day):
    if not enabled() or db.name != os.environ["DB_NAME_ORG"]:
        raise PermissionError("Offsite export disabled")
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Invalid day")
    user = await reminders.recipient(db, os.environ["FOUNDER_EMAIL"].strip().lower())
    if not user or user["role"] != "direction" or not drive.owner(user):
        raise PermissionError("Direction account required")
    marker = await db[archive_cycle.DAYS].find_one({"_id": day, "status": "verified"})
    if not marker:
        raise ValueError("No verified archive")
    jobs = db[JOBS]
    # Reject any attempt to retarget an existing day's file to a different owner,
    # Drive identity or replacement archive. Never reserve a second remote ID.
    binding = dict(_id=day, owner=user["id"], sha256=marker["sha256"], size=marker["bytes"],
                   account=hashlib.sha256(os.environ["SMK_DRIVE_EMAIL"].strip().lower().encode()).hexdigest())
    lease = secrets.token_hex(16)
    now = time.time()
    try:
        job = await jobs.find_one_and_update(
            {**binding, "$or": [{"until": {"$lte": now}}, {"until": {"$exists": False}}]},
            {"$set": {"lease": lease, "until": now + LEASE, "status": "running"},
             "$setOnInsert": {"id": "vault-" + day, "name": f"SMK-{day}.smkbackup"}},
            upsert=True, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        raise RuntimeError("Archive is busy or has changed") from None

    async def checkpoint(fields):
        result = await jobs.update_one({"_id": day, "lease": lease, "until": {"$gt": time.time()}},
                                       {"$set": {**fields, "until": time.time() + LEASE}})
        if not result.matched_count:
            raise RuntimeError("Archive lease lost")

    try:
        content = await asyncio.to_thread(_read, day)
        if len(content) != marker["bytes"] or hashlib.sha256(content).hexdigest() != marker["sha256"]:
            raise ValueError("Unexpected archive")
        await _prepare_folder(db, user)
        result = await drive_files.upload_bytes(
            db, user, {"owner_id": user["id"]}, job, content, checkpoint=checkpoint,
            target=drive_files.ARCHIVE_TARGET)
        if not result["complete"] or result["offset"] != marker["bytes"]:
            raise ValueError("Incomplete export")
        await checkpoint({"status": "verified", "verified_at": datetime.now(timezone.utc).isoformat()})
        return {"day": day, "status": "verified", "bytes": result["offset"]}
    except Exception:
        await jobs.update_one({"_id": day, "lease": lease}, {"$set": {"status": "failed"}})
        raise
    finally:
        await jobs.update_one({"_id": day, "lease": lease}, {"$unset": {"lease": "", "until": ""}})


async def run(day):
    if not enabled():
        raise PermissionError("Offsite export disabled")
    client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=12000)
    try:
        db = client.get_database(os.environ["DB_NAME_ORG"], write_concern=WriteConcern(w="majority"))
        return await copy(db, day)
    finally:
        client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day", nargs="?", default=datetime.now(reminders.ZONE).date().isoformat())
    try:
        print(asyncio.run(run(parser.parse_args().day)))
    except Exception as exc:
        raise SystemExit("Export indisponible · " + type(exc).__name__) from None
