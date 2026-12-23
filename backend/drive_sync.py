"""Private studio folder provisioning. No sharing, deletion or content uploads."""
import logging
import re
from contextlib import asynccontextmanager
from contextvars import ContextVar
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, quote

import httpx
from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.responses import RedirectResponse
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

LOG = logging.getLogger(__name__)
API = "https://www.googleapis.com/drive/v3"
TOKEN = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/drive.file"
FOLDER = "application/vnd.google-apps.folder"
FIELDS = "id,parents,trashed,mimeType,shared,appProperties,ownedByMe,driveId"
CATEGORIES = {
    "r2": "Logement R+2", "interieur": "Aménagement intérieur", "villa": "Villa",
    "consultation": "Consultation", "prive": "Marché privé", "sport": "Salle de sport",
    "urbanisme": "Urbanisme", "autre": "Autres projets",
}
# Stable keys, independent of display names.
TREE = [
    ("admin", "project", "01 – Administratif"),
    ("client", "admin", "Client et CIN"),
    ("land", "admin", "Foncier et plan cadastral"),
    ("contracts", "admin", "Contrats d’architecte"),
    ("original", "contracts", "01 – Contrat initial"),
    ("signed", "contracts", "02 – Signé et légalisé"),
    ("endorsed", "contracts", "03 – Visé par l’Ordre des architectes"),
    ("aps", "project", "02 – APS"),
    ("sketch", "aps", "Esquisses"),
    ("dwg", "aps", "Plans DWG"),
    ("permit", "project", "03 – Planche d’autorisation"),
    ("3d", "project", "04 – Modélisation 3D et rendus"),
    ("execution", "project", "05 – Exécution"),
    ("site", "project", "06 – Suivi de chantier"),
    ("reports", "site", "Rapports et PV"),
    ("photos", "site", "Photos"),
    ("finance", "project", "07 – Facturation"),
]


# httpx logs URLs at INFO, and httpcore can log response headers (Location)
# at DEBUG. Limit suppression to calls made by this Drive client.
_drive_request = ContextVar("drive_request", default=False)


def _public_record(_record):
    return not _drive_request.get()


for _channel in ("httpx", "httpcore.http11", "httpcore.http2", "httpcore.connection", "httpcore.proxy"):
    logging.getLogger(_channel).addFilter(_public_record)


@asynccontextmanager
async def private_http(timeout=12):
    marker = _drive_request.set(True)
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False, follow_redirects=False) as http:
            yield http
    finally:
        _drive_request.reset(marker)


def file_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,256}", value):
        raise ValueError("Invalid Drive identifier")
    return value


def category_for(project):
    return project.get("drive_category") or {"architecture_interieure": "interieur",
           "urbanisme": "urbanisme"}.get(project.get("type"), "autre")


async def refresh_access(http, token):
    expected = os.environ["SMK_DRIVE_EMAIL"].strip().lower()
    if not token or token.get("email") != expected:
        raise ValueError("Unexpected Google account")
    refresh = cipher().decrypt(token["token"].encode()).decode()
    result = (await http.post(TOKEN, data=dict(**oauth(), grant_type="refresh_token",
                              refresh_token=refresh))).raise_for_status().json()
    if result.get("scope") and SCOPE not in result["scope"].split():
        raise ValueError("Missing Drive scope")
    if await account(http, result["access_token"]) != expected:
        raise ValueError("Unexpected Google account")
    return result


def now():
    return datetime.now(timezone.utc)


def owner(user):
    email = os.getenv("FOUNDER_EMAIL", "").strip().lower()
    return bool(email and email == user.get("email", "").strip().lower())


def configured():
    keys = ("SMK_DRIVE_CLIENT_ID", "SMK_DRIVE_CLIENT_SECRET", "SMK_DRIVE_KEY",
            "SMK_DRIVE_REDIRECT_URI", "SMK_DRIVE_APP_URL", "SMK_DRIVE_EMAIL")
    return all(os.getenv(k) for k in keys)


def oauth():
    return dict(client_id=os.environ["SMK_DRIVE_CLIENT_ID"],
                client_secret=os.environ["SMK_DRIVE_CLIENT_SECRET"])


def cipher():
    return Fernet(os.environ["SMK_DRIVE_KEY"].encode())


async def authorize(db, user, pid):
    if not owner(user) or not configured():
        raise HTTPException(403, "Connexion Drive indisponible")
    state = secrets.token_urlsafe(32)
    await db.drive_states.insert_one({"_id": state, "owner": user["id"], "pid": pid,
                                      "expires": now() + timedelta(minutes=10)})
    params = dict(client_id=oauth()["client_id"], redirect_uri=os.environ["SMK_DRIVE_REDIRECT_URI"],
                  response_type="code", state=state, access_type="offline", prompt="consent",
                  login_hint=os.environ["SMK_DRIVE_EMAIL"], scope=SCOPE)
    return {"url": "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)}


async def callback(db, state, code):
    item = await db.drive_states.find_one_and_delete({"_id": state, "expires": {"$gt": now()}})
    if not item or not configured():
        raise HTTPException(400, "Autorisation expirée ou déjà utilisée")
    target = os.environ["SMK_DRIVE_APP_URL"].rstrip("/") + "/org/projects/" + quote(item["pid"], safe="")
    outcome = "error"
    if code:
        try:
            async with private_http() as http:
                result = (await http.post(TOKEN, data=dict(**oauth(), code=code,
                          grant_type="authorization_code", redirect_uri=os.environ["SMK_DRIVE_REDIRECT_URI"]))).raise_for_status().json()
                email = await account(http, result["access_token"])
                if email == os.environ["SMK_DRIVE_EMAIL"].strip().lower():
                    await db.drive_tokens.replace_one({"_id": item["owner"]}, {
                        "email": email, "token": cipher().encrypt(result["refresh_token"].encode()).decode()
                    }, upsert=True)
                    outcome = "connected"
                else:
                    outcome = "account"
        except Exception as exc:
            LOG.warning("Drive consent failed (%s)", type(exc).__name__)
    return RedirectResponse(target + "?drive=" + outcome, status_code=303,
                            headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})


async def account(http, token):
    http.headers["Authorization"] = "Bearer " + token
    data = (await http.get(API + "/about", params={"fields": "user(emailAddress)"})).raise_for_status().json()
    return data["user"]["emailAddress"].strip().lower()


async def ensure_folder(db, http, ids, key, name, parent):
    # Reserve the ID in Mongo before writing to Drive, even if the response is lost.
    saved = await db.drive_folders.find_one({"_id": key})
    if not saved:
        try:
            saved = await db.drive_folders.find_one_and_update(
                {"_id": key}, {"$setOnInsert": {"fid": ids.pop(), "parent": parent}},
                upsert=True, return_document=ReturnDocument.AFTER)
        except DuplicateKeyError:
            saved = await db.drive_folders.find_one({"_id": key})
    fid = file_id(saved["fid"])
    if saved["parent"] != parent:
        raise ValueError("Folder parent changed")
    path = API + "/files/" + fid
    params = {"fields": FIELDS}
    if not saved.get("created"):
        body = {"id": fid, "mimeType": FOLDER, "name": name, "appProperties": {"smk": key}}
        if parent:
            body["parents"] = [parent]
        response = await http.post(API + "/files", params={**params, "ignoreDefaultVisibility": "true"}, json=body)
        if response.status_code == 409:
            response = await http.get(path, params=params)
    else:
        response = await http.get(path, params=params)
    data = response.raise_for_status().json()
    if (data["id"] != fid or data.get("trashed") or data.get("shared") or data["mimeType"] != FOLDER
            or data.get("driveId") or data.get("ownedByMe") is False
            or data.get("appProperties", {}).get("smk") != key
            or (parent and [parent] != data.get("parents"))):
        raise ValueError("Check Drive location or permissions")
    if not saved.get("created"):
        await db.drive_folders.update_one({"_id": key}, {"$set": {"created": True}})
    return fid


async def build(db, project, token):
    uid, pid = project["owner_id"], project["id"]
    async with private_http() as http:
        await refresh_access(http, token)
        ids = (await http.get(API + "/files/generateIds",
                              params={"count": len(TREE) + 3})).raise_for_status().json()["ids"]
        category = category_for(project)
        root = await ensure_folder(db, http, ids, uid + ":root", "SMK – Projets", None)
        group = await ensure_folder(db, http, ids, uid + ":cat:" + category, CATEGORIES[category], root)
        prefix = uid + ":" + pid + ":"
        title = project["name"].strip().replace("/", "–")[:160] + " – " + pid[:8]
        folders = {"project": await ensure_folder(db, http, ids, prefix + "project", title, group)}
        for key, parent, name in TREE:
            folders[key] = await ensure_folder(db, http, ids, prefix + key, name, folders[parent])
        return folders["project"]


async def status(db, user, project):
    if not owner(user) or not configured() or project["owner_id"] != user["id"]:
        return {"state": "disabled"}
    if not await db.drive_tokens.find_one({"_id": user["id"], "email": os.environ["SMK_DRIVE_EMAIL"].strip().lower()}, {"_id": 1}):
        return {"state": "connect"}
    item = await db.drive_jobs.find_one({"_id": project["id"], "owner": user["id"]})
    if not item:
        return {"state": "idle"}
    if item["state"] == "ready":
        try:
            return {"state": "ready", "url": "https://drive.google.com/drive/folders/" + file_id(item["fid"])}
        except ValueError:
            return {"state": "retry"}
    if item["state"] == "running" and item["until"].replace(tzinfo=timezone.utc) > now():
        return {"state": "running"}
    return {"state": item["state"] if item["state"] == "reconnect" else "retry"}


async def enqueue(db, user, project, tasks):
    if not owner(user) or not configured() or project["owner_id"] != user["id"]:
        return False
    if not await db.drive_tokens.find_one({"_id": user["id"], "email": os.environ["SMK_DRIVE_EMAIL"].strip().lower()}, {"_id": 1}):
        return False
    run = secrets.token_hex(12)
    try:
        await db.drive_jobs.update_one(
            {"_id": project["id"], "state": {"$ne": "ready"}, "owner": user["id"],
             "$or": [{"state": {"$ne": "running"}}, {"until": {"$lte": now()}}]},
            {"$set": {"state": "running", "until": now() + timedelta(minutes=3), "run": run}},
            upsert=True)
    except DuplicateKeyError:
        return False
    tasks.add_task(provision, db, project, run)
    return True


async def provision(db, project, run):
    result = {"state": "retry"}
    try:
        token = await db.drive_tokens.find_one({"_id": project["owner_id"]})
        result = {"state": "ready", "fid": await build(db, project, token)}
    except httpx.HTTPStatusError as exc:
        if str(exc.request.url) == TOKEN or exc.response.status_code == 401:
            result = {"state": "reconnect"}
        LOG.warning("Drive provisioning HTTP %s", exc.response.status_code)
    except Exception as exc:
        LOG.warning("Drive provisioning failed (%s)", type(exc).__name__)
    await db.drive_jobs.update_one({"_id": project["id"], "run": run}, {"$set": result})
