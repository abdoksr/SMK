"""A private, explicit selection of local project files. External links are never fetched."""
from hashlib import sha256
import logging
import os
from pathlib import PurePosixPath
import re
from tempfile import SpooledTemporaryFile
from zipfile import ZipFile
from typing import Annotated

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from starlette.concurrency import run_in_threadpool

import document_folders
import drive_files
import drive_sync
import drive_transfers as transfers
import site_pdf

LOG = logging.getLogger("smk.filing")
PATHS = {"project": ""}
for key, parent, name in drive_sync.TREE:
    PATHS[key] = PATHS[parent] + name + "/"
MAX_ARCHIVE = 100 * 1024 * 1024


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keys: list[Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]] = Field(min_length=1, max_length=500)


class Automatic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


def entry(scope, kind, ref, name, folder, category, version_key, title, **private):
    item = dict(kind=kind, name=name, folder=folder, category=category, title=title, ref=ref, **private)
    item["path"] = PATHS[drive_files.folder_key(item)]
    item["id"] = transfers.digest(scope, kind, ref, version_key, name, folder, category)
    return item


async def sources(db, scope):
    """Only immutable attachments, saved contracts and final minutes are eligible."""
    fields = {"id": 1, "folder": 1, "attachment": 1, "category": 1, "title": 1}
    docs = db.documents.find({**scope, "awaiting_file": {"$ne": True}, "attachment.blob_id": {"$type": "string"},
                              "status": {"$ne": "archive"}}, fields)
    async for row in docs:
        meta = row["attachment"]
        if not row.get("id") or not meta.get("name") or not meta.get("sha256"):
            continue
        folder = document_folders.classify({**scope, **row}).get("folder") or "other"
        if folder not in drive_files.FOLDERS or row.get("category") in {"finance", "facture", "devis", "paiement", "depense"}:
            continue
        yield entry(scope, "document", row["id"], meta["name"], folder, row.get("category") or "plan",
                    meta["blob_id"], row.get("title") or meta["name"], meta=meta)
    async for row in db.contracts.find(scope, {"version": 1}).sort("version", -1):
        version = row.get("version")
        if type(version) is not int or version < 1:
            continue
        for fmt in ("docx", "pdf"):
            yield entry(scope, "contract", version, f"SMK-Contrat-V{version}.{fmt}", "contracts",
                        "contrat_initial", version, f"V{version}", fmt=fmt)
    async for row in db.meetings.find({**scope, "site.final": True}, {"id": 1, "site.revision": 1, "date": 1}):
        rev = row["site"].get("revision")
        if not row.get("id") or type(rev) is not int or rev < 1:
            continue
        yield entry(scope, "pv", row["id"], f"SMK-PV-{row['id'][:8]}-V{rev}.pdf", "site",
                    "pv_chantier", rev, row.get("date") or "", revision=rev)


async def read_source(db, scope, item):
    ref = item["ref"]
    if item["kind"] == "document":
        meta = item["meta"]
        current = await db.documents.find_one({**scope, "id": ref, "attachment.blob_id": meta["blob_id"],
                                               "status": {"$ne": "archive"}}, {"_id": 1})
        if current:
            blob = await db.document_files.find_one({"owner_id": scope["owner_id"], "id": ref, "_id": meta["blob_id"]})
            if blob and sha256(blob["content"]).hexdigest() == meta["sha256"]:
                return blob["content"]
    elif item["kind"] == "contract":
        fmt = item["fmt"]
        row = await db.contracts.find_one({**scope, "version": ref}, {fmt: 1})
        if row and row.get(fmt):
            return row[fmt]
    else:
        row = await db.meetings.find_one({**scope, "id": ref, "site.final": True, "site.revision": item["revision"]},
                                         {"site": 1})
        if row:
            # Stable bytes allow resuming a transfer without modifying the signed-off report.
            return await run_in_threadpool(site_pdf.render, ref, row["site"], invariant=True)
    raise HTTPException(409, "Pièce indisponible ou modifiée. Actualisez le dossier.")


async def inventory(db, user, project):
    scope = transfers.access(user, project)
    status = await drive_sync.status(db, user, project)
    account = os.getenv("SMK_DRIVE_EMAIL", "").strip().lower()
    prefs = await db.drive_preferences.find_one({**scope, "account": account}, {"enabled": 1})
    rows = db.drive_transfers.find({**scope, "kind": "copy"}, {"id": 1, "complete": 1, "url": 1})
    jobs = {r["id"]: r async for r in rows}
    items = []
    async for source in sources(db, scope):
        row = {k: source[k] for k in ("id", "kind", "name", "folder", "title", "path")}
        job = jobs.get(row["id"])
        row["status"] = "copied" if job and job["complete"] else "retry" if job else "local"
        if row["status"] == "copied":
            row["url"] = job["url"]
        items.append(row)
    return {"state": status["state"], "automatic": bool(prefs and prefs.get("enabled")), "items": items}


async def preference(db, user, project, enabled):
    scope = transfers.access(user, project)
    settings = {"enabled": enabled, "updated_at": drive_sync.now().isoformat()}
    if enabled:
        await transfers.ready(db, user, project)
        settings["account"] = os.environ["SMK_DRIVE_EMAIL"].strip().lower()
    await db.drive_preferences.update_one(scope, {"$set": settings}, upsert=True)
    return {"automatic": enabled}


async def copy_one(db, user, project, key):
    scope = await transfers.ready(db, user, project)
    async for item in sources(db, scope):
        if item["id"] != key:
            continue
        match = {**scope, "kind": "copy", "id": key}
        complete = await db.drive_transfers.find_one({**match, "complete": True})
        if complete:
            return transfers.public(complete)
        content = await read_source(db, scope, item)
        spec = {k: item[k] for k in ("id", "name", "folder", "category")}
        spec.update(sha256=sha256(content).hexdigest(), size=len(content))
        row = await transfers.reserve(db, scope, "copy", spec)
        return await transfers.send(db, user, project, row, content=content)
    raise HTTPException(409, "Cette version a changé. Actualisez le dossier.")


async def after_save(db, user, pid, kind, ref):
    """Background work is opt-in, scoped to the newly saved record and fail-safe."""
    if not pid or not drive_sync.configured() or not drive_sync.owner(user):
        return
    try:
        user = await db.users.find_one({"id": user["id"], "disabled": {"$ne": True}}, {"id": 1, "email": 1})
        if not user or not drive_sync.owner(user):
            return
        user["role"] = "direction"
        project = await db.projects.find_one({"id": pid, "owner_id": user["id"], "status": {"$ne": "archive"}})
        if not project:
            return
        scope = transfers.access(user, project)
        enabled = {**scope, "enabled": True, "account": os.environ["SMK_DRIVE_EMAIL"].strip().lower()}
        if not await db.drive_preferences.find_one(enabled):
            return
        async for item in sources(db, scope):
            if item["kind"] == kind and item["ref"] == ref and await db.drive_preferences.find_one(enabled):
                await copy_one(db, user, project, item["id"])
    except Exception as exc:
        LOG.warning("Automatic copy incomplete (%s)", type(exc).__name__)


def zip_name(item):
    # Never allow a basename, including a historical one, to escape its fixed destination.
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]', "_", item["name"]).strip(". ")
    path = PurePosixPath(name or "document")
    return item["path"] + path.stem + "-" + item["id"][:12] + path.suffix


async def archive(db, user, project, selection):
    scope = transfers.access(user, project)
    selected = set(selection.keys)
    items = [s async for s in sources(db, scope) if s["id"] in selected]
    if not items or len(items) != len(selected):
        raise HTTPException(409, "Sélection à actualiser.")
    stream = SpooledTemporaryFile(max_size=2 * 1024 * 1024)
    total = 0
    try:
        with ZipFile(stream, "w") as bundle:
            for item in items:
                data = await read_source(db, scope, item)
                total += len(data)
                if total > MAX_ARCHIVE:
                    raise HTTPException(413, "Sélectionnez moins de pièces pour rester sous 100 Mio.")
                await run_in_threadpool(bundle.writestr, zip_name(item), data)
        length = stream.tell()
        stream.seek(0)
    except BaseException:
        stream.close()
        raise

    def chunks():
        with stream:
            while chunk := stream.read(256 * 1024):
                yield chunk
    return StreamingResponse(chunks(), media_type="application/zip", headers={
        "Content-Length": str(length), "Cache-Control": "private, no-store",
        "Content-Disposition": 'attachment; filename="SMK-projet.zip"'})
