"""Opt-in verification of an existing preview. No public route or business writes."""
from contextlib import asynccontextmanager
import asyncio
from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pymongo import MongoClient

import backup
import maintenance

log = logging.getLogger("smk.check")


def selected():
    # Only run the checks for a pinned revision of the dedicated staging service.
    pin = os.getenv("SMK_PREVIEW_PROBE", "")
    return (len(pin) == 40 and pin == os.getenv("RENDER_GIT_COMMIT")
            and os.getenv("RENDER_EXTERNAL_HOSTNAME") == "smk-preprod-backend.onrender.com"
            and os.getenv("DB_NAME") == "smk_preprod_finance"
            and os.getenv("DB_NAME_ORG") == "smk_preprod_organisation")


@asynccontextmanager
async def session(api, org):
    prefix, account, field = ("org/", "FOUNDER", "token") if org else ("", "ADMIN", "access_token")
    base = prefix + "auth/"
    res = await api.post(base + "login", json={"email": os.environ[account + "_EMAIL"],
                                              "password": os.environ[account + "_PASSWORD"]})
    payload = res.raise_for_status().json()
    if payload.get("mfa_required"):
        # Never enroll, reset or bypass a real account during this check.
        raise RuntimeError("Interactive second factor required")
    auth = {"Authorization": "Bearer " + payload[field]}
    try:
        (await api.get(base + "me", headers=auth)).raise_for_status()
        yield auth
    finally:
        (await api.post(base + "logout", headers=auth)).raise_for_status()
        if (await api.get(base + "me", headers=auth)).status_code != 401:
            raise RuntimeError("Session not revoked")


def snapshot():
    # Exercise the archive format in place. Never persist this throwaway key or file.
    key = Fernet.generate_key()
    with TemporaryDirectory() as folder, MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000) as client:
        names = {"finance": os.environ["DB_NAME"], "org": os.environ["DB_NAME_ORG"]}
        path = Path(folder) / "probe.smkbackup"
        maintenance.capture(client, names, path, key)
        with path.open("rb") as stream:
            count = sum(record["kind"] == "document" for _, record in backup.read(stream, Fernet(key)))
        if count < 2:
            raise ValueError("Empty snapshot")


def sample_template():
    """Local in-memory DOCX with one merge tag and no contract wording."""
    word = BytesIO()
    with ZipFile(word, "w") as doc:
        doc.writestr("[Content_Types].xml", """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
        </Types>""")
        doc.writestr("_rels/.rels", """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
        </Relationships>""")
        doc.writestr("word/document.xml", """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body><w:p><w:r><w:t>{{projet}}</w:t></w:r></w:p></w:body></w:document>""")
    return word.getvalue()


async def documents(api, auth, other, get, project):
    path = "org/projects/" + project["id"]
    for sub in ("/drive/files", "/drive/uploads", "/drive/plan", "/contracts"):
        for headers in ({}, other):
            if (await api.get(path + sub, headers=headers)).status_code != 401:
                raise RuntimeError("Project access")
    for headers in ({}, other):
        if (await api.post(path + "/contracts/layout", headers=headers)).status_code != 401:
            raise RuntimeError("Layout access")
    plan = await get(path + "/drive/plan")
    folders = plan["folders"]
    if (plan["configured"] is not False or plan["connected"] is not False or not plan["category"]
            or not all({"key", "parent", "name"} <= f.keys() for f in folders)
            or not any(f["key"] == "aps" and f["name"] == "02 – APS" for f in folders)
            or not any(e["extension"] == "pln" and e["folder"] == "02 – APS/" for e in plan["examples"])):
        raise RuntimeError("Unexpected folder plan")
    files = await get(path + "/drive/files")
    uploads = await get(path + "/drive/uploads")
    if files["state"] != "disabled" or uploads["state"] != "disabled":
        raise RuntimeError("Unexpected Drive configuration")
    pv = next((x for x in files["items"] if x["kind"] == "pv"), None)
    if pv:
        response = await api.post(path + "/drive/archive", headers=auth, json={"keys": [pv["id"]]})
        with ZipFile(BytesIO(response.raise_for_status().content)) as bundle:
            if (len(bundle.namelist()) != 1 or bundle.testzip() is not None
                    or not bundle.read(bundle.namelist()[0]).startswith(b"%PDF-")):
                raise RuntimeError("Invalid report archive")
    else:
        raise RuntimeError("Test report absent")
    before = await get(path + "/contracts")
    response = await api.post(path + "/contracts/layout", headers=auth)
    layout = response.raise_for_status().json()
    if (layout.get("ready") is not True or layout.get("sample") is not True or "ticket" in layout
            or not b64decode(layout["pdf"], validate=True).startswith(b"%PDF-")):
        raise RuntimeError("Unexpected sample layout")
    with ZipFile(BytesIO(b64decode(layout["docx"], validate=True))) as doc:
        text = doc.read("word/document.xml")
        if (doc.testzip() or b"[honoraires]" not in text or b"SANS VALEUR CONTRACTUELLE" not in text
                or project["name"].encode() in text):
            raise RuntimeError("Unexpected sample document")
    if before != await get(path + "/contracts"):
        raise RuntimeError("Layout changed contract state")
    response = await api.post(path + "/contracts/preview", headers=auth, content=sample_template())
    result = response.raise_for_status().json()
    if not result["ready"] or not b64decode(result["pdf"], validate=True).startswith(b"%PDF-"):
        raise RuntimeError("Preview unavailable")
    with ZipFile(BytesIO(b64decode(result["docx"], validate=True))) as doc:
        if project["name"].encode() not in doc.read("word/document.xml"):
            raise RuntimeError("Incorrect project")
    if before != await get(path + "/contracts"):
        raise RuntimeError("Preview changed contract state")
    log.info("SMK25 preview=docx-pdf layout=sample-only contract-write=none archive=verified drive=disabled folders=ok")


async def verify(app):
    # In-process ASGI runs the same authentication and authorization as web clients.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost/api/", trust_env=False) as api:
        async with session(api, True) as org, session(api, False) as fin:
            async def get(path):
                auth = org if path.startswith("org/") else fin
                return (await api.get(path, headers=auth)).raise_for_status().json()

            for path, wrong in (("org/assigned-tasks", fin), ("depense-series", org),
                                ("org/studio/status", fin), ("auth/security", org), ("org/auth/security", fin)):
                for headers in ({}, wrong):
                    if (await api.get(path, headers=headers)).status_code != 401:
                        raise RuntimeError("Portal isolation failed")
            for path in ("auth/security", "org/auth/security"):
                state = await get(path)
                counters = ("backup_codes_remaining", "recovery_codes_remaining")
                if (set(state) != {"mfa_available", "mfa_enabled", *counters}
                        or state["mfa_available"] is not True or not isinstance(state["mfa_enabled"], bool)
                        or not all(type(state[field]) is int and state[field] >= 0 for field in counters)):
                    raise RuntimeError("Unexpected security response")
            mail = (await get("org/studio/status"))["mail"]
            if mail["mode"] != "preview" or not isinstance(mail["counts"], dict):
                raise RuntimeError("Unexpected mail configuration")
            log.info("SMK25 security=both-portals isolation=ok studio=ok mail=preview")
            month = datetime.now(ZoneInfo("Africa/Casablanca")).strftime("%Y-%m")
            for path in ("org/agenda", "org/task-assignees", "org/assigned-tasks", "org/assigned-missions",
                         "org/documents", f"org/direction?month={month}", "depenses", "depense-series", "factures",
                         f"budget/{month[:4]}", "rapports"):
                await get(path)
            projects = await get("org/projects")
            fixture = next((p for p in projects if p.get("reference") == "SMK-REC-E17E73"
                            and p.get("name") == "Villa Atlas — Recette Khaoula"), None)
            if fixture:
                await documents(api, org, fin, get, fixture)
            else:
                log.warning("SMK25 preview=skipped no-fixture")
            for project in projects[:5]:
                await get("org/projects/" + project["id"] + "/site-reserves")
            for project in (await get("projects"))[:5]:
                await get("honoraires/" + project["id"])
            catalog = await get("org/site-templates")
            if not catalog["can_review"] or len(catalog["items"]) != 11:
                raise RuntimeError("Reviewer not configured")
            approved = sum("approved_at" in item for item in catalog["items"])
        log.info("SMK25 portals=ok roles=ok agenda=ok reserves=ok billing=ok reviewer=ok approved=%d", approved)
    await asyncio.to_thread(snapshot)
    log.info("SMK25 snapshot=verified")


async def run(app):
    if not selected():
        return
    requests = logging.getLogger("httpx")
    level = requests.level
    requests.setLevel(logging.WARNING)
    try:
        await verify(app)
    except Exception as error:
        # An optional diagnostic must never cause a loop of repeated login attempts.
        log.error("SMK25 probe=failed kind=%s", type(error).__name__)
    finally:
        requests.setLevel(level)
