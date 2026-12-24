"""Director-only readouts and non-persistent document checks."""
import os
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

import archive_cycle
import contracts
import drive_files
import drive_sync
import layout_review
import org_routes as org
import project_files
import reminders
import studio_jobs

router = APIRouter(prefix="/api/org")


def director(user=Depends(org.get_current_user)):
    if user.get("role") != "direction" or not drive_sync.owner(user):
        raise HTTPException(403, "Accès direction requis")
    return user


@router.post("/projects/{pid}/contracts/layout")
async def layout(pid: str, request: Request, user=Depends(director)):
    contracts.scope(user, pid)
    await org.get_project(pid, user)
    raw = await org.contract_body(request)
    return await run_in_threadpool(layout_review.render, raw)


@router.get("/projects/{pid}/drive/plan")
async def plan(pid: str, user=Depends(director)):
    project = await org.get_project(pid, user)
    state = (await drive_sync.status(org.db, user, project))["state"]
    examples = [("pln", "plan"), ("dwg", "dwg"), ("ifc", "maquette_3d")]
    return {
        "category": drive_sync.CATEGORIES.get(drive_sync.category_for(project), drive_sync.CATEGORIES["autre"]),
        "folders": [dict(key=k, parent=p, name=n) for k, p, n in drive_sync.TREE],
        "examples": [dict(extension=ext, folder=project_files.PATHS[drive_files.destination(None, category)])
                     for ext, category in examples],
        "configured": state != "disabled", "connected": state not in ("disabled", "connect", "reconnect"),
    }


@router.get("/studio/status")
async def status(user=Depends(director)):
    db = org.db
    now = datetime.now(reminders.ZONE)
    last = await db[archive_cycle.DAYS].find_one({"status": "verified"}, {"verified_at": 1}, sort=[("_id", -1)])
    today = await db[archive_cycle.DAYS].find_one({"_id": now.date().isoformat()}, {"status": 1, "error": 1})
    job = await db.smk_jobs.find_one({"_id": "preview"}, {"at": 1, "status": 1})
    backup_job = await db.smk_jobs.find_one({"_id": "archive"}, {"status": 1})
    owner = user["id"]
    linked = drive_sync.configured() and await db.drive_tokens.find_one(
        {"_id": owner, "email": os.environ["SMK_DRIVE_EMAIL"].strip().lower()}, {"_id": 1})
    counts = await reminders.preview(db, org.finance_db, user, now)
    state = (today or backup_job or {}).get("status", "pending")
    return {
        "template": bool(await db.contract_templates.find_one({"_id": owner}, {"_id": 1})),
        "drive": "linked" if linked else ("connect" if drive_sync.configured() else "disabled"),
        "automatic": studio_jobs.enabled(),
        "mail": {"mode": "preview", "counts": counts, "configured": reminders.configured(),
                 "last": (job or {}).get("at"), "failed": (job or {}).get("status") == "failed"},
        "backup": {"last": (last or {}).get("verified_at"), "status": state,
                   "full": (today or {}).get("error") == "capacity"},
    }
