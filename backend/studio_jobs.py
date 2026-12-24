"""Catch-up on wake, then periodic checks while the staging server is running."""
import asyncio
from datetime import datetime
import logging
import os
from pathlib import Path
import subprocess
import sys

import archive_cycle
import maintenance
import reminders

log = logging.getLogger("smk.studio")


def enabled():
    return (os.getenv("SMK_AUTOMATION") == "preview"
            and os.getenv("SMK_MAIL_MODE") == "preview"
            and os.getenv("RENDER_EXTERNAL_HOSTNAME") == "smk-preprod-backend.onrender.com"
            and os.getenv("DB_NAME") == "smk_preprod_finance"
            and os.getenv("DB_NAME_ORG") == "smk_preprod_organisation")


def isolated_accounts():
    # No inherited cloud credentials, no targets other than the disposable database.
    with maintenance.isolated_mongo() as (_, uri):
        env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
        env.update(MONGO_URL=uri, SMK_ISOLATED_QA="yes", PYTHON_DOTENV_DISABLED="1")
        subprocess.run([sys.executable, "account_probe.py"], cwd=Path(__file__).resolve().parent,
                       env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=220)


async def tick(db, finance, now):
    if not enabled():
        return
    day = now.date().isoformat()
    try:
        user = await reminders.recipient(db, os.environ["FOUNDER_EMAIL"].strip().lower())
        if not user or user["role"] != "direction":
            raise ValueError("No director")
        counts = await reminders.preview(db, finance, user, now)
        await db.smk_jobs.replace_one({"_id": "preview"}, {
            "status": "ok", "at": now.isoformat(), "counts": counts}, upsert=True)
        log.info("SMK26 reminders=preview delivery=off")
    except Exception as exc:
        log.error("SMK26 reminders=failed kind=%s", type(exc).__name__)
        try:
            await db.smk_jobs.update_one({"_id": "preview"}, {"$set": {"status": "failed"}}, upsert=True)
        except Exception:
            log.error("SMK26 reminders=unrecorded")
    try:
        if await db[archive_cycle.DAYS].find_one({"_id": day, "status": "verified"}, {"_id": 1}):
            return
        result = await asyncio.to_thread(archive_cycle.daily, day)
        log.info("SMK26 backup=%s documents=%d bytes=%d", result["status"], result["count"], result["bytes"])
    except Exception as exc:
        log.error("SMK26 backup=failed kind=%s", type(exc).__name__)
        await db.smk_jobs.update_one({"_id": "archive"}, {"$set": {"status": "failed"}}, upsert=True)


async def watch(stop, db, finance, probe):
    if probe and enabled():
        try:
            await asyncio.to_thread(isolated_accounts)
            log.info("SMK26 isolated-accounts=verified study-save=verified report-import=verified")
        except Exception as exc:
            log.error("SMK26 isolated-accounts=failed kind=%s", type(exc).__name__)
    while enabled() and not stop.is_set():
        try:
            await tick(db, finance, datetime.now(reminders.ZONE))
        except Exception as exc:
            log.error("SMK26 jobs=failed kind=%s", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=300)
        except asyncio.TimeoutError:
            continue
