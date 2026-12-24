"""Encrypted BSON streams. Restore only to new databases, never overwrite live data."""
import argparse
import os
from pathlib import Path
from uuid import uuid4

from bson import BSON
from cryptography.fernet import Fernet
from pymongo import MongoClient

TRANSIENT = {"auth_sessions", "login_attempts", "drive_states", "billing_guards", "mail_leases",
             "contract_writers", "mfa_enrollments", "smk_jobs", "smk_notifications", "smk_vault"}


class ArchiveTooLarge(RuntimeError):
    """Refuse even a partial upload if the full encrypted snapshot will not fit."""


def inventory(sources):
    result = []
    for portal in ("finance", "org"):
        db = sources[portal]
        for name in sorted(db.list_collection_names()):
            if name in TRANSIENT or name.startswith(("system.", "smk_vault.")):
                continue
            coll = db[name]
            indexes = [dict(i) for i in coll.list_indexes() if i["name"] != "_id_"]
            result.append(dict(kind="collection", portal=portal, name=name, indexes=indexes))
    return result


def records(sources, session=None):
    catalog = inventory(sources)
    for entry in catalog:
        yield entry
        coll = sources[entry["portal"]][entry["name"]]
        # A restored transfer must open a fresh Google lease and confirm the remote offset.
        projection = {"session": 0, "lease": 0, "until": 0} if entry["name"] == "drive_transfers" else None
        for item in coll.find({}, projection, session=session).batch_size(50):
            yield dict(kind="document", data=item)
    if session is not None and inventory(sources) != catalog:
        raise RuntimeError("Collections or indexes changed during snapshot")


def save(sources, path, key, *, session=None, max_bytes=None):
    cipher = Fernet(key)
    archive = uuid4().hex
    count = 0
    # Write to a private sibling and publish only after the authenticated end record.
    tmp = path.with_name(path.name + "." + archive + ".partial")
    try:
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
            def emit(record):
                frame = dict(archive=archive, number=count, version=1, record=record)
                encrypted = cipher.encrypt(BSON.encode(frame))
                if max_bytes is not None and stream.tell() + len(encrypted) + 1 > max_bytes:
                    raise ArchiveTooLarge("Archive exceeds remaining storage")
                stream.write(encrypted)
                stream.write(b"\n")
            for record in records(sources, session=session):
                emit(record)
                count += 1
            emit({"kind": "end"})
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read(stream, cipher, expected=None):
    stream.seek(0)
    archive = expected
    for n, line in enumerate(stream):
        frame = BSON(cipher.decrypt(line.strip())).decode()
        archive = archive or frame["archive"]
        if frame["archive"] != archive or frame["number"] != n or frame["version"] != 1:
            raise ValueError("Invalid backup sequence")
        item = frame["record"]
        if item["kind"] == "end":
            if stream.read(1):
                raise ValueError("Unexpected trailing data")
            yield archive, item
            return
        yield archive, item
    raise ValueError("Incomplete backup")


def restore(destinations, path, key):
    cipher = Fernet(key)
    if len({db.name for db in destinations.values()}) != 2:
        raise ValueError("Two distinct databases required")
    if any(db.list_collection_names() for db in destinations.values()):
        raise ValueError("Restore requires empty target databases")
    with path.open("rb") as stream:
        # Validate every frame before the first write. Bind the second pass to this archive.
        archive = None
        for archive, _ in read(stream, cipher):
            pass
        total = 0
        for _, item in read(stream, cipher, archive):
            if item["kind"] == "collection":
                db = destinations[item["portal"]]
                coll = db.create_collection(item["name"])
                for spec in item["indexes"]:
                    keys = list(spec.pop("key").items())
                    for prop in ("ns", "v", "background"):
                        spec.pop(prop, None)
                    coll.create_index(keys, **spec)
            elif item["kind"] == "document":
                data = item["data"]
                coll.insert_one(data)
                if coll.find_one({"_id": data["_id"]}) != data:
                    raise ValueError("Restore verification failed")
                total += 1
        return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["save", "restore"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    key = os.environ["SMK_BACKUP_KEY"].encode()
    if args.operation == "save":
        with MongoClient(os.environ["MONGO_URL"]) as client:
            sources = {"finance": client[os.environ["DB_NAME"]], "org": client[os.environ["DB_NAME_ORG"]]}
            if sources["finance"].name == sources["org"].name or any(not d.list_collection_names() for d in sources.values()):
                raise ValueError("Check source databases")
            save(sources, args.path, key)
    else:
        with MongoClient(os.environ["SMK_RESTORE_URL"]) as client:
            prefix = "restore_" + uuid4().hex[:12]
            targets = {k: client[prefix+"_"+k] for k in ("finance", "org")}
            print("Restore target prefix", prefix)
            print("Documents verified", restore(targets, args.path, key))
