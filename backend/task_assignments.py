"""Explicit delegation within a single Organisation studio.

Existing contact references never confer access. Only the direction account can
grant a task or a mission, and the two grants are independent.
"""
import os
from datetime import datetime, timezone

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from pymongo import ReturnDocument

STATUSES = {"a_faire", "en_cours", "en_attente", "bloquee", "a_verifier", "terminee", "annulee"}
MEMBERS = ("collaborator", "viewer")
TASK_FIELDS = {k: 1 for k in ("id", "title", "description", "start_date", "due_date", "priority",
                               "status", "reminder_at", "assigned_at")}
TASK_FIELDS["_id"] = 0


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def founder():
    return os.getenv("FOUNDER_EMAIL", "").strip().lower()


def direction(user):
    if (user.get("role") != "direction" or not founder() or
            (user.get("email") or "").strip().lower() != founder()):
        raise HTTPException(403, "Accès direction requis")


def member_query():
    return {"role": {"$in": list(MEMBERS)}, "disabled": {"$in": [None, False]},
            "email": {"$ne": founder()}, "id": {"$type": "string"}}


async def directory(db, user, ids=None):
    direction(user)
    query = member_query()
    if ids is not None:
        query["id"] = {"$in": list(ids)}
    fields = {"_id": 0, "id": 1, "name": 1, "role": 1}
    return [r async for r in db.users.find(query, fields).sort([("name", 1), ("id", 1)])
            if r.get("name") and r.get("id") and r["id"] != user["id"]]


async def check_member(db, user, uid):
    rows = await directory(db, user, [uid])
    if len(rows) != 1:
        raise HTTPException(422, "Compte Organisation indisponible")
    return rows[0]


async def set_task(db, user, changes, existing):
    """Validate the explicit account grant or fall back to the private contact model."""
    if "responsible_id" not in changes and "assigned_user_id" not in changes:
        return
    uid = changes.get("assigned_user_id") or None
    rid = changes.get("responsible_id") or None
    if uid:
        if rid and rid != uid:
            raise HTTPException(422, "Choisissez un seul responsable")
        await check_member(db, user, uid)
        same = existing.get("assigned_user_id") == uid and existing.get("responsible_id") == uid
        changes.update(assigned_user_id=uid, responsible_id=uid,
                       assigned_at=(existing.get("assigned_at") if same else None) or timestamp())
        return
    if rid and rid != user["id"] and not await db.contacts.find_one(
        {"id": rid, "owner_id": user["id"]}, {"_id": 1}
    ):
        raise HTTPException(422, "Responsable introuvable")
    # Update all three values together, including when revoking via the V2.2 form.
    changes.update(responsible_id=rid, assigned_user_id=None, assigned_at=None)


async def set_mission(db, user, changes, existing):
    if "mission_user_id" not in changes and "mission_lead" not in changes:
        return
    uid = changes.get("mission_user_id") or None
    if uid:
        person = await check_member(db, user, uid)
        same = existing.get("mission_user_id") == uid
        changes.update(mission_user_id=uid, mission_lead=person["name"],
                       mission_assigned_at=(existing.get("mission_assigned_at") if same else None) or timestamp())
    else:
        changes.update(mission_user_id=None, mission_assigned_at=None,
                       mission_lead=changes.get("mission_lead") or "")


async def recipient(db, uid):
    # Also checked for agenda/background jobs where no HTTP dependency is run.
    if not founder() or not uid:
        return None, None
    account = await db.users.find_one({**member_query(), "id": uid}, {"role": 1})
    if not account:
        return None, None
    owner = await db.users.find_one({"email": founder(), "disabled": {"$in": [None, False]}}, {"id": 1})
    if not owner or not owner.get("id") or owner["id"] == uid:
        return None, None
    return owner["id"], account["role"]


def task_scope(owner, uid):
    # Do not honor incomplete grants or a grant superseded by an older client.
    return {"owner_id": owner, "assigned_user_id": uid, "responsible_id": uid,
            "assigned_at": {"$type": "string"}}


async def received(db, uid):
    owner, role = await recipient(db, uid)
    if not owner:
        return []
    rows = db.tasks.find(task_scope(owner, uid), TASK_FIELDS).sort("assigned_at", -1)
    return [dict(row, can_update_status=role == "collaborator") async for row in rows]


async def missions(db, uid):
    owner, _ = await recipient(db, uid)
    if not owner:
        return []
    query = {"owner_id": owner, "mission_user_id": uid, "status": {"$ne": "archive"},
             "mission_assigned_at": {"$type": "string"}}
    rows = db.projects.find(query, {"_id": 0, "id": 1, "name": 1, "target_date": 1,
                                    "mission_assigned_at": 1}).sort("mission_assigned_at", -1)
    return [{"id": row["id"], "name": row["name"], "target_date": row.get("target_date"),
             "assigned_at": row["mission_assigned_at"]} async for row in rows]


async def change_status(db, user, tid, status):
    owner, role = await recipient(db, user["id"])
    if not owner or role != "collaborator" or user.get("role") != "collaborator":
        raise HTTPException(403, "Accès collaborateur requis")
    if status not in STATUSES:
        raise HTTPException(422, "Statut inconnu")
    # Grant and write share an atomic predicate, so reassignment takes immediate effect.
    row = await db.tasks.find_one_and_update(
        {**task_scope(owner, user["id"]), "id": tid},
        {"$set": {"status": status, "updated_at": timestamp()}},
        projection=TASK_FIELDS, return_document=ReturnDocument.AFTER)
    if not row:
        raise HTTPException(404, "Affectation introuvable")
    return dict(row, can_update_status=True)
