"""Opt-in staging vault. No HTTP routes, remote restore target or automatic purge.

The storage is in the source deployment, so this is a recovery exercise, not
off-site protection. Production keeps maintenance.cycle on a separate volume.
"""
import argparse
from datetime import date, datetime, timezone
import hashlib
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import time

from cryptography.fernet import Fernet
from gridfs import GridFSBucket
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern

import backup
import maintenance

LIMIT = 48 * 1024 * 1024
BUCKET = "smk_vault"
DAYS = BUCKET + ".days"
CONTROL = BUCKET + ".control"
LEASE = 15 * 60


class ArchiveFull(RuntimeError):
    """Operator intervention required. Never evict a previous backup."""


def _day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("Expected YYYY-MM-DD")
    return value


def _now():
    return datetime.now(timezone.utc).isoformat()


def _client():
    return MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=12000,
                       connectTimeoutMS=10000, socketTimeoutMS=60000, maxPoolSize=3)


def _key():
    raw = os.environ["SMK_BACKUP_KEY"]
    if any(raw == os.getenv(name) for name in ("SMK_MFA_KEY", "SMK_DRIVE_KEY", "JWT_SECRET", "JWT_SECRET_ORG")):
        raise ValueError("Use a separate backup key")
    key = raw.encode()
    Fernet(key)
    return key


def _result(marker):
    return {field: marker[field] for field in ("status", "count", "bytes")}


def _hash(path):
    with path.open("rb") as encrypted:
        return hashlib.file_digest(encrypted, "sha256").hexdigest()


def _readback(bucket, row, path):
    """Always read the stored bytes, never the local input to GridFS."""
    with bucket.open_download_stream(row["file_id"]) as source:
        if source.length != row["bytes"] or not 0 < source.length <= LIMIT:
            raise ValueError("Unexpected archive size")
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            while block := source.readchunk():
                stream.write(block)
            stream.flush()
            os.fsync(stream.fileno())
    if path.stat().st_size != row["bytes"] or _hash(path) != row["sha256"]:
        raise ValueError("Encrypted archive changed")


def _update(db, day, lease, **fields):
    result = db[DAYS].update_one({"_id": day, "lease": lease, "status": "running"}, {"$set": fields})
    if not result.matched_count:
        raise RuntimeError("Archive lease lost")


def _budget(db, lease):
    # The atomic reservation ledger survives interrupted uploads. Count actual
    # chunks too, including any orphaned bytes if the ledger has been restored.
    usage = list(db[BUCKET + ".chunks"].aggregate([
        {"$group": {"_id": None, "bytes": {"$sum": {"$binarySize": "$data"}}}}
    ]))
    occupied = usage[0]["bytes"] if usage else 0
    row = db[CONTROL].find_one_and_update({"_id": "writer", "lease": lease},
        {"$max": {"reserved": occupied}}, return_document=ReturnDocument.AFTER)
    if row is None:
        raise RuntimeError("Archive lease lost")
    if row["reserved"] >= LIMIT:
        raise ArchiveFull("Encrypted archive storage full")
    return LIMIT - row["reserved"]


def _reserve(db, lease, size):
    # Never release a reservation on a network error: the server might already
    # have accepted an upload, even when the caller did not see its response.
    result = db[CONTROL].update_one(
        {"_id": "writer", "lease": lease, "until": {"$gt": time.time()}, "reserved": {"$lte": LIMIT - size}},
        {"$inc": {"reserved": size}, "$set": {"until": time.time() + LEASE}})
    if not result.matched_count:
        raise RuntimeError("Archive lease or capacity changed")


def _capture(client, names, db, bucket, day, key, lease, directory):
    path = directory / "snapshot.smkbackup"
    try:
        maintenance.capture(client, names, path, key, max_bytes=_budget(db, lease))
    except backup.ArchiveTooLarge:
        raise ArchiveFull("Encrypted archive storage full") from None
    row = dict(file_id=day + "-" + lease, bytes=path.stat().st_size, sha256=_hash(path))
    _reserve(db, lease, row["bytes"])
    _update(db, day, lease, **row)
    with path.open("rb") as stream:
        bucket.upload_from_stream_with_id(row["file_id"], f"smk-{day}.smkbackup", stream,
                                          metadata={"day": day, "sha256": row["sha256"]})
    return row


def daily(day):
    """Return the day's verified marker, do one capture/retry, or report busy."""
    _day(day)
    names = {"finance": os.environ["DB_NAME"], "org": os.environ["DB_NAME_ORG"]}
    key = _key()
    if names["finance"] == names["org"]:
        raise ValueError("Distinct sources required")
    with _client() as client:
        db = client.get_database(names["org"], write_concern=WriteConcern(w="majority"))
        marker = db[DAYS].find_one({"_id": day, "status": "verified"})
        if marker:
            return _result(marker)
        lease = secrets.token_hex(16)
        now = time.time()
        try:
            db[CONTROL].update_one({"_id": "writer", "until": {"$lte": now}},
                {"$set": {"lease": lease, "until": now + LEASE}, "$setOnInsert": {"reserved": 0}}, upsert=True)
        except DuplicateKeyError:
            return {"status": "busy", "count": 0, "bytes": 0}
        try:
            try:
                # Never overwrite a success, even when a delayed worker resumes
                # after another worker acquired and released the global lease.
                marker = db[DAYS].find_one_and_update({"_id": day, "status": {"$ne": "verified"}},
                    {"$set": {"status": "running", "started_at": _now(), "lease": lease},
                     "$inc": {"attempts": 1}, "$unset": {"error": "", "failed_at": ""}},
                    return_document=ReturnDocument.BEFORE, upsert=True)
            except DuplicateKeyError:
                verified = db[DAYS].find_one({"_id": day, "status": "verified"})
                if verified:
                    return _result(verified)
                raise
            bucket = GridFSBucket(db, bucket_name=BUCKET)
            with TemporaryDirectory(prefix="smk-vault-") as directory:
                folder = Path(directory)
                # A completed upload may have lost its reply, or the previous
                # local verification may have failed. Retry that very file.
                if marker and marker.get("file_id") and db[BUCKET + ".files"].find_one(
                        {"_id": marker["file_id"]}, {"_id": 1}):
                    row = marker
                else:
                    row = _capture(client, names, db, bucket, day, key, lease, folder)
                restored = folder / "readback.smkbackup"
                _readback(bucket, row, restored)
                count = maintenance.rehearse(restored, key)
            renewed = db[CONTROL].update_one({"_id": "writer", "lease": lease},
                                             {"$set": {"until": time.time() + LEASE}})
            if not renewed.matched_count:
                raise RuntimeError("Archive lease lost")
            status = {"status": "verified", "count": count, "bytes": row["bytes"]}
            _update(db, day, lease, **status, verified_at=_now())
            return status
        except Exception as exc:
            db[DAYS].update_one({"_id": day, "lease": lease, "status": "running"},
                {"$set": {"status": "failed", "failed_at": _now(),
                          "error": "capacity" if isinstance(exc, ArchiveFull) else "verification"}})
            raise
        finally:
            db[CONTROL].update_one({"_id": "writer", "lease": lease},
                                    {"$set": {"until": 0}, "$unset": {"lease": ""}})


def download(day, target):
    """CLI-only encrypted export. Authenticate every frame before publishing."""
    _day(day)
    target = Path(target)
    key = _key()
    if not target.is_absolute() or not target.parent.is_dir() or target.parent.is_symlink():
        raise ValueError("Absolute path in a private directory required")
    if target.parent.stat().st_mode & 0o077 or target.parent.stat().st_uid != os.geteuid():
        raise ValueError("Private output directory required")
    if target.exists() or target.is_symlink():
        raise FileExistsError("Destination already exists")
    with _client() as client, TemporaryDirectory(dir=target.parent) as folder:
        db = client[os.environ["DB_NAME_ORG"]]
        row = db[DAYS].find_one({"_id": day, "status": "verified"})
        if not row:
            raise ValueError("No verified archive")
        path = Path(folder) / "readback.smkbackup"
        _readback(GridFSBucket(db, bucket_name=BUCKET), row, path)
        with path.open("rb") as stream:
            count = sum(item["kind"] == "document" for _, item in backup.read(stream, Fernet(key)))
        if count != row["count"]:
            raise ValueError("Unexpected archive count")
        os.link(path, target)
        return _result(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["download"])
    parser.add_argument("day", help="YYYY-MM-DD")
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        print("Archive chiffrée vérifiée", download(args.day, args.target))
    except Exception as error:
        raise SystemExit("Export interrompu · " + type(error).__name__) from None
