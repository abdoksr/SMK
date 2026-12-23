"""Opt-in verification of an existing preview. No public route or business writes."""
from contextlib import asynccontextmanager
import asyncio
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
    auth = {"Authorization": "Bearer " + res.raise_for_status().json()[field]}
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


async def verify(app):
    # In-process ASGI runs the same authentication and authorization as web clients.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost/api/", trust_env=False) as api:
        async with session(api, True) as org, session(api, False) as fin:
            async def get(path):
                auth = org if path.startswith("org/") else fin
                return (await api.get(path, headers=auth)).raise_for_status().json()

            for path, wrong in (("org/assigned-tasks", fin), ("depense-series", org)):
                if (await api.get(path, headers=wrong)).status_code != 401:
                    raise RuntimeError("Portal isolation failed")
            month = datetime.now(ZoneInfo("Africa/Casablanca")).strftime("%Y-%m")
            for path in ("org/agenda", "org/task-assignees", "org/assigned-tasks", "org/assigned-missions",
                         "org/documents", f"org/direction?month={month}", "depenses", "depense-series", "factures",
                         f"budget/{month[:4]}", "rapports"):
                await get(path)
            for project in (await get("org/projects"))[:5]:
                await get("org/projects/" + project["id"] + "/site-reserves")
            for project in (await get("projects"))[:5]:
                await get("honoraires/" + project["id"])
            catalog = await get("org/site-templates")
            if not catalog["can_review"] or len(catalog["items"]) != 11:
                raise RuntimeError("Reviewer not configured")
            approved = sum("approved_at" in item for item in catalog["items"])
        log.info("SMK23 portals=ok roles=ok agenda=ok reserves=ok billing=ok reviewer=ok approved=%d", approved)
    await asyncio.to_thread(snapshot)
    log.info("SMK23 snapshot=verified")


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
        log.error("SMK23 probe=failed kind=%s", type(error).__name__)
    finally:
        requests.setLevel(level)
