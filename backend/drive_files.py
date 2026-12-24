"""Private Drive media transfers. Callers serialize each job and persist checkpoints.

The client never receives the Drive session URI. The same pre-generated Google ID
is used after a restart or an ambiguous final response. No sharing or overwrite.
https://developers.google.com/workspace/drive/api/guides/manage-uploads
"""
import asyncio
import hashlib
import json
import os
import re
import time
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import InvalidToken
from fastapi import HTTPException
import httpx

import drive_sync as drive
from document_folders import BY_CATEGORY

UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
CHUNK_SIZE = 8 * 1024 * 1024
UNIT = 256 * 1024
PARENTS = {key: parent for key, parent, _ in drive.TREE}
FOLDERS = {"admin": "admin", "contracts": "contracts", "aps": "aps", "authorization": "permit",
           "3d": "3d", "execution": "execution", "site": "site", "other": "project"}
DETAILS = {"cin": "client", "document_client": "client", "plan_cadastral": "land", "titre_foncier": "land",
           "contrat_initial": "original", "contrat_signe": "signed", "contrat_legalise": "signed",
           "contrat_vise": "endorsed", "esquisse": "sketch", "dwg": "dwg", "photographie": "photos",
           "pv_chantier": "reports", "rapport": "reports", "compte_rendu": "reports"}
FILE_FIELDS = drive.FIELDS + ",size,sha256Checksum,webViewLink"
# Only the internal offsite command can pass this object by identity. No job
# field, folder key or value decoded from an HTTP request can select it.
ARCHIVE_TARGET = object()
PRIVATE = "Vérifiez l’emplacement, le propriétaire et la confidentialité du dossier Drive."
RETRY = "Transfert Drive interrompu. Vérifiez son état avant de reprendre."


def destination(folder, category):
    """Honor manual refiling before category-specific defaults."""
    default = BY_CATEGORY.get(category, "other")
    folder = folder or default
    if folder not in FOLDERS or category in {"finance", "facture", "devis", "paiement", "depense"}:
        raise HTTPException(422, "Classement Drive non pris en charge")
    return DETAILS[category] if folder == default and category in DETAILS else FOLDERS[folder]


def folder_key(job):
    """Resolve a local or remote target without contacting Google."""
    return destination(job.get("folder"), job.get("category"))


async def _path(db, project, job):
    uid, pid = project["owner_id"], project["id"]
    target = folder_key(job)
    chain = [target]
    while chain[-1] != "project":
        chain.append(PARENTS[chain[-1]])
    keys = [uid + ":root", uid + ":cat:" + drive.category_for(project)]
    keys.extend(uid + ":" + pid + ":" + k for k in reversed(chain))
    ready = await db.drive_jobs.find_one({"_id": pid, "owner": uid, "state": "ready"})
    known = {r["_id"]: r async for r in db.drive_folders.find({"_id": {"$in": keys}, "created": True})}
    result, parent = [], None
    for key in keys:
        row = known.get(key)
        if not row or row.get("parent") != parent:
            raise HTTPException(409, PRIVATE)
        parent = drive.file_id(row["fid"])
        result.append((key, parent))
    if not ready or ready.get("fid") != result[2][1]:
        raise HTTPException(409, PRIVATE)
    return result


def _require_private(data, fid, marker, parent):
    if (data.get("id") != fid or data.get("appProperties", {}).get("smk") != marker
            or data.get("ownedByMe") is not True or data.get("shared") is not False
            or data.get("trashed") is not False or data.get("driveId")
            or (parent and data.get("parents") != [parent])):
        raise HTTPException(409, PRIVATE)


async def _vault_path(db, uid):
    key = uid + ":vault-v26"
    folder = await db.drive_folders.find_one({"_id": key, "created": True, "parent": None})
    if not folder:
        raise HTTPException(409, PRIVATE)
    return [(key, drive.file_id(folder["fid"]))]


async def _verify_path(http, path, *, leaf_only=False):
    async def verify(index):
        key, fid = path[index]
        params = {"fields": drive.FIELDS + ",capabilities(canAddChildren)"}
        data = (await http.get(drive.API + "/files/" + fid, params=params)).raise_for_status().json()
        parent = path[index - 1][1] if index else None
        if len(path) == 1:  # Only the private archive path has no category or project.
            root = (await http.get(drive.API + "/files/root", params={"fields": "id"})).raise_for_status().json()
            parent = drive.file_id(root["id"])
        _require_private(data, fid, key, parent)
        if data.get("mimeType") != drive.FOLDER or data.get("capabilities", {}).get("canAddChildren") is False:
            raise HTTPException(409, PRIVATE)

    if leaf_only:
        await verify(len(path) - 1)
    else:
        await asyncio.gather(*(verify(i) for i in range(len(path))))


def _session_url(raw):
    if not isinstance(raw, str) or len(raw) > 8192 or re.search(r"[\s\\\x00-\x1f\x7f]", raw):
        raise ValueError
    parts = urlsplit(raw)
    if (parts.scheme != "https" or parts.netloc not in {"www.googleapis.com", "upload.googleapis.com"}
            or parts.path != "/upload/drive/v3/files" or not parse_qs(parts.query).get("upload_id")
            or parts.fragment):
        raise ValueError
    return raw


def _viewer_link(raw, fid):
    # Return a canonical link with no tracking, redirects, resource keys or credentials.
    parts = urlsplit(raw or "")
    if parts.scheme == "https" and not parts.fragment:
        if parts.netloc == "drive.google.com" and (
                parts.path in {f"/file/d/{fid}/view", f"/file/d/{fid}/edit"}
                or (parts.path == "/open" and parse_qs(parts.query).get("id") == [fid])):
            return f"https://drive.google.com/file/d/{fid}/view"
        if parts.netloc == "docs.google.com" and parts.path in {
                f"/document/d/{fid}/edit", f"/spreadsheets/d/{fid}/edit"}:
            return "https://docs.google.com" + parts.path
    raise HTTPException(409, "Lien Drive à vérifier")


async def _completed(http, path, job, fid, marker, checkpoint, *, missing_ok=False):
    result = await http.get(drive.API + "/files/" + fid, params={"fields": FILE_FIELDS})
    if missing_ok and result.status_code == 404:
        return None
    data = result.raise_for_status().json()
    _require_private(data, fid, marker, path[-1][1])
    if (str(data.get("size")) != str(job["size"]) or data.get("sha256Checksum") != job["sha256"]
            or data.get("mimeType", "").startswith("application/vnd.google-apps.")):
        raise HTTPException(409, "Intégrité du fichier Drive non confirmée")
    link = _viewer_link(data.get("webViewLink"), fid)
    await _verify_path(http, path)
    await checkpoint({"session": None, "offset": job["size"]})
    return {"fid": fid, "offset": job["size"], "complete": True, "url": link}


def _range(response, size):
    raw = response.headers.get("Range")
    if raw is None:
        return 0
    match = re.fullmatch(r"bytes=0-([0-9]{1,20})", raw)
    if not match or int(match[1]) + 1 >= size:
        raise HTTPException(502, RETRY)
    return int(match[1]) + 1


def _digest(*items):
    return hashlib.sha256(json.dumps(items, separators=(",", ":")).encode()).hexdigest()


async def _transfer(db, user, project, job, http, chunk, offset, checkpoint, *, target=None):
    if (not drive.owner(user) or user.get("role", "direction") != "direction" or user.get("disabled")
            or not user.get("id") or project.get("owner_id") != user["id"]):
        raise HTTPException(403, "Accès direction requis")
    if not drive.configured():
        raise HTTPException(409, "Connexion Drive indisponible")
    name, size = job["name"], job["size"]
    if (not name.strip() or re.search(r"[\x00-\x1f\x7f/\\]", name) or len(name.encode()) > 255
            or not re.fullmatch(r"[a-f0-9]{64}", job["sha256"]) or type(size) is not int or size <= 0
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", job["id"])):
        raise HTTPException(422, "Métadonnées du fichier invalides")
    if chunk is not None and (not isinstance(chunk, bytes) or not chunk or len(chunk) > CHUNK_SIZE
            or type(offset) is not int or offset < 0 or offset + len(chunk) > size
            or (offset + len(chunk) != size and len(chunk) % UNIT)):
        raise HTTPException(422, "Bloc Drive invalide")
    token = await db.drive_tokens.find_one({"_id": user["id"]})
    if not token or token.get("email") != os.environ["SMK_DRIVE_EMAIL"].strip().lower():
        raise HTTPException(409, "Reconnectez le compte Drive")
    if target is ARCHIVE_TARGET:
        path = await _vault_path(db, user["id"])
    else:
        path = await _path(db, project, job)
    marker = _digest(job["id"], name, size, job["sha256"], path, token["email"])
    fid = drive.file_id(job["fid"]) if job.get("fid") else None
    lease = {}
    if job.get("session"):
        lease = json.loads(drive.cipher().decrypt(job["session"].encode()))
        if not fid or lease["fid"] != fid or lease["marker"] != marker:
            raise HTTPException(409, "Session Drive incompatible avec ce fichier")
        _session_url(lease["uri"])
    # A short, encrypted per-job lease avoids a new OAuth grant and a full
    # ancestry walk on every block. Always recheck the immediate destination.
    fingerprint = _digest(token["token"], drive.oauth()["client_id"])
    reuse = bool(lease and lease["until"] > time.time() and lease["grant"] == fingerprint)
    if reuse:
        http.headers["Authorization"] = "Bearer " + lease["access"]
    else:
        credentials = await drive.refresh_access(http, token)
        ttl = max(0, min(60, int(credentials.get("expires_in", 3600)) - 30))
        lease.update(access=credentials["access_token"], grant=fingerprint, until=time.time() + ttl)
    await _verify_path(http, path, leaf_only=reuse and chunk is not None and offset + len(chunk) < size)
    if not fid:
        result = await http.get(drive.API + "/files/generateIds", params={"count": 1})
        fid = drive.file_id(result.raise_for_status().json()["ids"][0])
        await checkpoint({"fid": fid})

    async def save(position):
        lease.update(fid=fid, marker=marker, offset=position)
        sealed = drive.cipher().encrypt(json.dumps(lease).encode()).decode()
        await checkpoint({"session": sealed, "offset": position})
        return {"offset": position, "complete": False, "fid": fid}

    async def start():
        # If the last response was lost, recover the previous file by ID.
        if job.get("fid"):
            previous = await _completed(http, path, job, fid, marker, checkpoint, missing_ok=True)
            if previous:
                return previous
        result = await http.post(UPLOAD, params={"uploadType": "resumable", "ignoreDefaultVisibility": "true"},
                                 headers={"X-Upload-Content-Length": str(size),
                                          "X-Upload-Content-Type": "application/octet-stream"},
                                 json={"id": fid, "name": name, "parents": [path[-1][1]],
                                       "appProperties": {"smk": marker}})
        if result.status_code == 409:
            return await _completed(http, path, job, fid, marker, checkpoint)
        lease["uri"] = _session_url(result.raise_for_status().headers["Location"])
        return await save(0)

    if not lease.get("uri"):
        state = await start()
        if state["complete"] or chunk is None or offset != 0:
            return state
    probe = chunk is None or offset != lease["offset"]
    byte_range = f"bytes */{size}" if probe else f"bytes {offset}-{offset+len(chunk)-1}/{size}"
    response = await http.put(lease["uri"], content=b"" if probe else chunk,
                              headers={"Content-Range": byte_range, "Content-Type": "application/octet-stream"})
    if response.status_code in (200, 201, 409):
        return await _completed(http, path, job, fid, marker, checkpoint)
    if response.status_code in (404, 410):
        return await start()
    if response.status_code == 308:
        if response.headers.get("Location"):
            lease["uri"] = _session_url(response.headers["Location"])
        return await save(_range(response, size))
    if response.status_code == 401:
        lease["until"] = 0
        await save(lease["offset"])
    response.raise_for_status()
    raise HTTPException(502, RETRY)


async def transfer(db, user, project, job, *, chunk=None, offset=0, checkpoint, target=None):
    """Send one block or query Google's authoritative offset with chunk=None."""
    try:
        async with drive.private_http(timeout=45) as http:
            return await _transfer(db, user, project, job, http, chunk, offset, checkpoint, target=target)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403) or str(exc.request.url) == drive.TOKEN:
            raise HTTPException(409, "Vérifiez les autorisations Drive") from None
        raise HTTPException(502, RETRY) from None
    except (httpx.HTTPError, ValueError, TypeError, InvalidToken, KeyError, IndexError, AttributeError):
        raise HTTPException(502, RETRY) from None


async def upload_bytes(db, user, project, job, content, *, checkpoint, target=None):
    """Resume an immutable local attachment. No local data is removed or replaced."""
    if len(content) != job["size"] or hashlib.sha256(content).hexdigest() != job["sha256"]:
        raise HTTPException(409, "Intégrité de la pièce jointe non confirmée")
    current = dict(job)

    async def save(fields):
        await checkpoint(fields)
        current.update(fields)

    result = await transfer(db, user, project, current, checkpoint=save, target=target)
    while not result["complete"]:
        start = result["offset"]
        result = await transfer(db, user, project, current, chunk=bytes(content[start:start+CHUNK_SIZE]),
                                offset=start, checkpoint=save, target=target)
        if not result["complete"] and result["offset"] <= start:
            raise HTTPException(503, RETRY)
    return result
