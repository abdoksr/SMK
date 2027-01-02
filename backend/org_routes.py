from fastapi import BackgroundTasks, APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel, Field, field_validator
from decimal import Decimal
import re
from typing import List, Optional
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo
import uuid
import os
import logging
import bcrypt
import hashlib
from pymongo.errors import DuplicateKeyError
import studio_security as security
import account_security as accounts
import contracts
import document_files
import studio_finance
from fastapi import Query

from db import client, db as finance_db
import project_sync
import agenda
import task_assignments
import site_visits
import site_catalog
from pydantic import ValidationError
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from site_pdf import render as render_site_pdf
import drive_sync
import drive_transfers
import project_files
from pydantic import UUID4
import document_folders

# ------------------------------------------------------------------ DB (org uses its own database on the same Atlas cluster)
db = client[os.environ.get("DB_NAME_ORG", "smk_org")]

JWT_SECRET_ORG = os.environ["JWT_SECRET_ORG"]

org_router = APIRouter(prefix="/api/org", tags=["org"])

logger = logging.getLogger("smk.org")


# ------------------------------------------------------------------ helpers
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False


async def get_current_user(request: Request) -> dict:
    user = await accounts.subject(db, "org", JWT_SECRET_ORG, request)
    return accounts.public(user, "org")


def clean(doc: dict) -> dict:
    doc.pop("_id", None)
    return doc


# ------------------------------------------------------------------ models

class ProjectDetails(BaseModel):
    mission_lead: Optional[str] = Field(None, max_length=150)
    mission_user_id: Optional[str] = None
    client_address: Optional[str] = Field(None, max_length=500)
    land_title: Optional[str] = Field(None, max_length=150)
    land_area: Optional[str] = None
    fees_mad: Optional[str] = None

    @field_validator("land_area", "fees_mad")
    @classmethod
    def decimal_text(cls, value, info):
        if not value:
            return value
        value = value.strip().replace(",", ".")
        if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", value):
            raise ValueError("Valeur décimale invalide")
        if info.field_name == "land_area" and Decimal(value) == 0:
            raise ValueError("Surface nulle")
        return format(Decimal(value), ".2f")

    @field_validator("name", check_fields=False)
    @classmethod
    def valid_name(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Nom du projet requis")
        return value.strip() if value is not None else None


def check_dates(project):
    try:
        start, target = [date.fromisoformat(project[k]) if project.get(k) else None
                         for k in ("start_date", "target_date")]
    except ValueError:
        raise HTTPException(422, "Date invalide")
    if start and target and start > target:
        raise HTTPException(422, "Livraison antérieure au début du projet")


class ProjectBody(ProjectDetails):
    drive_category: Optional[str] = None
    name: str
    reference: Optional[str] = None
    type: Optional[str] = "architecture"
    discipline: Optional[str] = None
    client_name: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    description: Optional[str] = None
    program: Optional[str] = None
    surface: Optional[str] = None
    status: Optional[str] = "prospect"
    priority: Optional[str] = "normale"
    start_date: Optional[str] = None
    target_date: Optional[str] = None
    next_step_text: Optional[str] = None
    notes: Optional[str] = None
    template_id: Optional[str] = None


class ProjectUpdate(ProjectDetails):
    drive_category: Optional[str] = None
    name: Optional[str] = None
    reference: Optional[str] = None
    type: Optional[str] = None
    discipline: Optional[str] = None
    client_name: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    description: Optional[str] = None
    program: Optional[str] = None
    surface: Optional[str] = None
    status: Optional[str] = None
    current_step_id: Optional[str] = None
    priority: Optional[str] = None
    start_date: Optional[str] = None
    target_date: Optional[str] = None
    next_step_text: Optional[str] = None
    notes: Optional[str] = None


class StepBody(BaseModel):
    name: str
    status: Optional[str] = "non_commencee"
    order: Optional[int] = None
    start_date: Optional[str] = None
    target_date: Optional[str] = None
    progress: Optional[int] = 0
    notes: Optional[str] = None


class StepUpdate(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = None
    order: Optional[int] = None
    start_date: Optional[str] = None
    target_date: Optional[str] = None
    progress: Optional[int] = None
    notes: Optional[str] = None


class SubItem(BaseModel):
    title: Optional[str] = None
    label: Optional[str] = None
    done: bool = False


class TaskBody(BaseModel):
    responsible_id: Optional[str] = None
    assigned_user_id: Optional[str] = None
    title: str
    description: Optional[str] = None
    project_id: Optional[str] = None
    step_id: Optional[str] = None
    priority: Optional[str] = "normale"
    status: Optional[str] = "a_faire"
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    estimated_duration_minutes: Optional[int] = None
    subtasks: Optional[List[dict]] = None
    checklist: Optional[List[dict]] = None
    reminder_at: Optional[str] = None
    notes: Optional[str] = None


class TaskUpdate(BaseModel):
    responsible_id: Optional[str] = None
    assigned_user_id: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    project_id: Optional[str] = None
    step_id: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    estimated_duration_minutes: Optional[int] = None
    subtasks: Optional[List[dict]] = None
    checklist: Optional[List[dict]] = None
    reminder_at: Optional[str] = None
    notes: Optional[str] = None


# ------------------------------------------------------------------ progress
async def recompute_progress(project_id: str, owner_id: str):
    steps = await db.project_steps.find(
        {"project_id": project_id, "owner_id": owner_id}, {"_id": 0}
    ).to_list(500)
    if not steps:
        progress = 0
    else:
        progress = round(sum(s.get("progress", 0) for s in steps) / len(steps))
    await db.projects.update_one(
        {"id": project_id, "owner_id": owner_id},
        {"$set": {"progress": progress, "updated_at": now_iso()}},
    )
    return progress


# ------------------------------------------------------------------ auth routes
org_router.include_router(accounts.routes("org", lambda: db, lambda: JWT_SECRET_ORG, prefix="/auth"))


@org_router.post("/auth/login")
async def login(body: accounts.Login, request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return await accounts.login(db, "org", JWT_SECRET_ORG, body, request)


@org_router.post("/auth/logout")
async def logout(request: Request):
    await security.identity(db, request, "org", JWT_SECRET_ORG)
    await db.auth_sessions.delete_one(request.state.session)
    return {"ok": True}


@org_router.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user


# ------------------------------------------------------------------ templates
@org_router.get("/project-templates")
async def get_templates(user: dict = Depends(get_current_user)):
    tpls = await db.project_templates.find({}, {"_id": 0}).to_list(50)
    return tpls


# ------------------------------------------------------------------ projects
@org_router.get("/projects")
async def list_projects(
    status: Optional[str] = None,
    type: Optional[str] = None,
    priority: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q = {"owner_id": user["id"]}
    if status:
        q["status"] = status
    if type:
        q["type"] = type
    if priority:
        q["priority"] = priority
    projects = await db.projects.find(q, {"_id": 0}).sort("updated_at", -1).to_list(500)
    return projects


@org_router.post("/projects")
async def create_project(body: ProjectBody, user: dict = Depends(get_current_user), background_tasks: BackgroundTasks = None):
    if body.drive_category and body.drive_category not in drive_sync.CATEGORIES:
        raise HTTPException(422, "Catégorie Drive inconnue")
    pid = new_id()
    doc = {
        "id": pid,
        "owner_id": user["id"],
        "name": body.name,
        "reference": body.reference,
        "type": body.type,
        "discipline": body.discipline,
        "client_name": body.client_name,
        "address": body.address,
        "city": body.city,
        "description": body.description,
        "program": body.program,
        "surface": body.surface,
        "status": body.status or "prospect",
        "current_step_id": None,
        "priority": body.priority or "normale",
        "start_date": body.start_date,
        "target_date": body.target_date,
        "progress": 0,
        "next_step_text": body.next_step_text,
        "notes": body.notes,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    doc.update(body.model_dump(include=set(ProjectDetails.model_fields)))
    if doc.get("mission_user_id"):
        await task_assignments.set_mission(db, user, doc, {})
    check_dates(doc)
    doc["drive_category"] = body.drive_category
    if project_sync.enabled(user):
        doc.update(finance_revision=1, finance_pending=True)
    await db.projects.insert_one(doc)

    if body.template_id:
        tpl = await db.project_templates.find_one({"id": body.template_id}, {"_id": 0})
        if tpl:
            if not body.type or body.type == "architecture":
                await db.projects.update_one(
                    {"id": pid}, {"$set": {"type": tpl.get("type", body.type)}}
                )
            step_name_to_id = {}
            for s in sorted(tpl.get("steps", []), key=lambda x: x.get("order", 0)):
                sid = new_id()
                step_name_to_id[s["name"]] = sid
                await db.project_steps.insert_one({
                    "id": sid,
                    "owner_id": user["id"],
                    "project_id": pid,
                    "name": s["name"],
                    "status": "non_commencee",
                    "order": s.get("order", 0),
                    "start_date": None,
                    "target_date": None,
                    "progress": 0,
                    "notes": None,
                    "created_at": now_iso(),
                    "updated_at": now_iso(),
                })
            for t in tpl.get("tasks", []):
                await db.tasks.insert_one({
                    "id": new_id(),
                    "owner_id": user["id"],
                    "title": t["title"],
                    "description": None,
                    "project_id": pid,
                    "step_id": step_name_to_id.get(t.get("step_name")),
                    "priority": "normale",
                    "status": "a_faire",
                    "start_date": None,
                    "due_date": None,
                    "estimated_duration_minutes": None,
                    "subtasks": [],
                    "checklist": [],
                    "reminder_at": None,
                    "notes": None,
                    "responsible_id": user["id"],
                    "created_at": now_iso(),
                    "updated_at": now_iso(),
                })
    doc = await db.projects.find_one({"id": pid}, {"_id": 0})
    await project_sync.publish(db, finance_db, doc, user)
    if background_tasks is not None:
        try:
            await drive_sync.enqueue(db, user, doc, background_tasks)
        except Exception as exc:
            logger.warning("Drive scheduling failed (%s)", type(exc).__name__)
    return doc


@org_router.get("/drive/callback")
async def drive_callback(state: str, code: str = ""):
    return await drive_sync.callback(db, state, code)


@org_router.post("/projects/{pid}/drive/connect")
async def drive_connect(pid: str, user: dict = Depends(get_current_user)):
    await get_project(pid, user)
    return await drive_sync.authorize(db, user, pid)


@org_router.get("/projects/{pid}/drive")
async def drive_state(pid: str, user: dict = Depends(get_current_user)):
    return await drive_sync.status(db, user, await get_project(pid, user))


@org_router.post("/projects/{pid}/drive")
async def drive_create(pid: str, background_tasks: BackgroundTasks, user: dict = Depends(get_current_user)):
    project = await get_project(pid, user)
    await drive_sync.enqueue(db, user, project, background_tasks)
    return await drive_sync.status(db, user, project)


@org_router.get("/projects/{pid}/drive/uploads")
async def pending_uploads(pid: str, user: dict = Depends(get_current_user)):
    return await drive_transfers.pending(db, user, await get_project(pid, user))


@org_router.post("/projects/{pid}/drive/uploads")
async def start_upload(pid: str, body: drive_transfers.Upload, user: dict = Depends(get_current_user)):
    return await drive_transfers.start(db, user, await get_project(pid, user), body)


@org_router.put("/projects/{pid}/drive/uploads/{transfer_id}")
async def upload_block(pid: str, transfer_id: UUID4, request: Request, offset: int = Query(ge=0),
                       user: dict = Depends(get_current_user)):
    return await drive_transfers.push(db, user, await get_project(pid, user), transfer_id, offset, request)


@org_router.get("/projects/{pid}/drive/files")
async def drive_inventory(pid: str, user: dict = Depends(get_current_user)):
    return await project_files.inventory(db, user, await get_project(pid, user))


@org_router.post("/projects/{pid}/drive/files/{key}")
async def drive_copy(pid: str, key: str, user: dict = Depends(get_current_user)):
    return await project_files.copy_one(db, user, await get_project(pid, user), key)


@org_router.put("/projects/{pid}/drive/automatic")
async def drive_automatic(pid: str, body: project_files.Automatic, user: dict = Depends(get_current_user)):
    return await project_files.preference(db, user, await get_project(pid, user), body.enabled)


@org_router.post("/projects/{pid}/drive/archive")
async def project_archive(pid: str, body: project_files.Selection, user: dict = Depends(get_current_user)):
    return await project_files.archive(db, user, await get_project(pid, user), body)


@org_router.post("/projects/{pid}/sync-finance")
async def retry_project_sync(pid: str, user: dict = Depends(get_current_user)):
    project = await get_project(pid, user)
    if not project_sync.enabled(user) or not project.get("finance_revision"):
        raise HTTPException(status_code=409, detail="Projet non lié à Finance")
    await project_sync.publish(db, finance_db, project, user)
    if project.get("finance_pending"):
        raise HTTPException(status_code=503, detail="Synchronisation en attente")
    return {"ok": True}


@org_router.get("/projects/{pid}")
async def get_project(pid: str, user: dict = Depends(get_current_user)):
    p = await db.projects.find_one({"id": pid, "owner_id": user["id"]}, {"_id": 0})
    if not p:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    p["finance_enabled"] = project_sync.enabled(user)
    return p


async def save_project_changes(pid, updates, user):
    query = {"id": pid, "owner_id": user["id"]}
    # Pre-existing projects stay independent until their identities are reconciled.
    linked = await db.projects.find_one({**query, "finance_revision": {"$exists": True}}, {"_id": 1})
    change = {"$set": updates}
    if linked:
        change["$inc"] = {"finance_revision": 1}
        updates["finance_pending"] = True
    result = await db.projects.update_one(query, change)
    if not result.matched_count:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    project = await get_project(pid, user)
    await project_sync.publish(db, finance_db, project, user)
    return project


@org_router.put("/projects/{pid}")
async def update_project(pid: str, body: ProjectUpdate, user: dict = Depends(get_current_user)):
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items()
               if v is not None or k == "mission_user_id"}
    if not updates:
        raise HTTPException(status_code=400, detail="Aucune donnée à mettre à jour")
    if updates.get("drive_category") and updates["drive_category"] not in drive_sync.CATEGORIES:
        raise HTTPException(422, "Catégorie de projet inconnue")
    if {"mission_lead", "mission_user_id", "start_date", "target_date"} & updates.keys():
        existing = await get_project(pid, user)
        await task_assignments.set_mission(db, user, updates, existing)
        if {"start_date", "target_date"} & updates.keys():
            check_dates({**existing, **updates})
    updates["updated_at"] = now_iso()
    return await save_project_changes(pid, updates, user)


@org_router.delete("/projects/{pid}")
async def delete_project(pid: str, user: dict = Depends(get_current_user)):
    project = await save_project_changes(pid, {"status": "archive", "updated_at": now_iso()}, user)
    return {"ok": True, "status": "archive", "finance_pending": project.get("finance_pending", False)}


# ------------------------------------------------------------------ steps
@org_router.get("/projects/{pid}/steps")
async def list_steps(pid: str, user: dict = Depends(get_current_user)):
    steps = await db.project_steps.find(
        {"project_id": pid, "owner_id": user["id"]}, {"_id": 0}
    ).sort("order", 1).to_list(500)
    return steps


@org_router.post("/projects/{pid}/steps")
async def create_step(pid: str, body: StepBody, user: dict = Depends(get_current_user)):
    project = await db.projects.find_one({"id": pid, "owner_id": user["id"]})
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    order = body.order
    if order is None:
        count = await db.project_steps.count_documents(
            {"project_id": pid, "owner_id": user["id"]}
        )
        order = count
    doc = {
        "id": new_id(),
        "owner_id": user["id"],
        "project_id": pid,
        "name": body.name,
        "status": body.status or "non_commencee",
        "order": order,
        "start_date": body.start_date,
        "target_date": body.target_date,
        "progress": body.progress or 0,
        "notes": body.notes,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    await db.project_steps.insert_one(doc)
    await recompute_progress(pid, user["id"])
    return clean(doc)


@org_router.put("/steps/{sid}")
async def update_step(sid: str, body: StepUpdate, user: dict = Depends(get_current_user)):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if "status" in updates:
        if updates["status"] == "terminee":
            updates["progress"] = 100
        elif updates["status"] == "non_commencee" and "progress" not in updates:
            updates["progress"] = 0
    updates["updated_at"] = now_iso()
    step = await db.project_steps.find_one({"id": sid, "owner_id": user["id"]})
    if not step:
        raise HTTPException(status_code=404, detail="Étape introuvable")
    await db.project_steps.update_one({"id": sid}, {"$set": updates})
    await recompute_progress(step["project_id"], user["id"])
    return await db.project_steps.find_one({"id": sid}, {"_id": 0})


@org_router.delete("/steps/{sid}")
async def delete_step(sid: str, user: dict = Depends(get_current_user)):
    step = await db.project_steps.find_one({"id": sid, "owner_id": user["id"]})
    if not step:
        raise HTTPException(status_code=404, detail="Étape introuvable")
    await db.project_steps.delete_one({"id": sid})
    await recompute_progress(step["project_id"], user["id"])
    return {"ok": True}


# ------------------------------------------------------------------ tasks
def studio_today():
    return datetime.now(ZoneInfo("Africa/Casablanca")).date()


async def validate_task(changes, user, existing=None):
    agenda.validate(changes.get("reminder_at"))
    existing = existing or {}
    owner = user["id"]
    if "title" in changes:
        changes["title"] = (changes["title"] or "").strip()
        if not changes["title"]:
            raise HTTPException(422, "Titre requis")
    if "status" in changes and changes["status"] not in task_assignments.STATUSES:
        raise HTTPException(422, "Statut inconnu")
    if "priority" in changes and changes["priority"] not in {"normale", "importante", "urgente"}:
        raise HTTPException(422, "Priorité inconnue")
    await task_assignments.set_task(db, user, changes, existing)
    if "project_id" in changes:
        pid = changes["project_id"] or None
        if pid and not await db.projects.find_one({"id": pid, "owner_id": owner}):
            raise HTTPException(422, "Projet introuvable")
        changes["project_id"] = pid
        if pid != existing.get("project_id"):
            changes.setdefault("step_id", None)
    if changes.get("step_id") and not await db.project_steps.find_one({
        "id": changes["step_id"], "project_id": changes.get("project_id", existing.get("project_id")),
        "owner_id": owner
    }):
        raise HTTPException(422, "Étape étrangère au projet")
    if {"start_date", "due_date"} & changes.keys():
        for key in ("start_date", "due_date"):
            if key in changes:
                value = changes[key]
                try:
                    changes[key] = date.fromisoformat(value).isoformat() if value else None
                except ValueError:
                    raise HTTPException(422, "Date invalide")
        task = {**existing, **changes}
        if task.get("start_date") and task.get("due_date") and task["start_date"][:10] > task["due_date"][:10]:
            raise HTTPException(422, "Échéance antérieure au début")


async def with_responsibles(tasks, user):
    ids = {task.get("responsible_id") for task in tasks if not task.get("assigned_user_id")} - {None, "", user["id"]}
    assigned = {task["assigned_user_id"] for task in tasks if task.get("assigned_user_id")}
    members = {}
    if assigned and user.get("role") == "direction":
        members = {p["id"]: p["name"] for p in await task_assignments.directory(db, user, assigned)}
    names = {user["id"]: user.get("name") or user.get("email")}
    if ids:
        people = await db.contacts.find({"owner_id": user["id"], "id": {"$in": list(ids)}},
                                        {"id": 1, "name": 1}).to_list(len(ids))
        names.update({person["id"]: person["name"] for person in people})
    today = studio_today().isoformat()
    for task in tasks:
        if task.get("assigned_user_id"):
            task["responsible_name"] = members.get(task["assigned_user_id"])
        else:
            task["responsible_name"] = names.get(task.get("responsible_id"))
        task["overdue"] = bool(task.get("due_date") and task["due_date"][:10] < today
                               and task["status"] not in {"terminee", "annulee"})
    return tasks


@org_router.get("/task-assignees")
async def team_members(user: dict = Depends(get_current_user)):
    return await task_assignments.directory(db, user)


@org_router.get("/assigned-tasks")
async def assigned_tasks(user: dict = Depends(get_current_user)):
    return await task_assignments.received(db, user["id"])


@org_router.get("/assigned-missions")
async def assigned_missions(user: dict = Depends(get_current_user)):
    return await task_assignments.missions(db, user["id"])


@org_router.put("/assigned-tasks/{tid}/status")
async def assigned_status(tid: str, body: task_assignments.StatusChange, user: dict = Depends(get_current_user)):
    return await task_assignments.change_status(db, user, tid, body.status)


@org_router.get("/tasks")
async def list_tasks(
    project_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    view: Optional[str] = None,
    responsible_id: Optional[str] = None,
    assigned_user_id: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    q = {"owner_id": user["id"]}
    if project_id:
        q["project_id"] = project_id
    if status:
        q["status"] = status
    if priority:
        q["priority"] = priority

    if responsible_id:
        q["responsible_id"] = None if responsible_id == "unassigned" else responsible_id
        # Contact IDs and account IDs occupy independent namespaces.
        q["assigned_user_id"] = None
    if assigned_user_id:
        q["assigned_user_id"] = assigned_user_id
    tasks = await db.tasks.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)

    if view:
        today = studio_today().isoformat()
        week_end = (studio_today() + timedelta(days=7)).isoformat()
        open_statuses = {"a_faire", "en_cours", "en_attente", "bloquee", "a_verifier"}

        def due(t):
            return (t.get("due_date") or "")[:10]

        if view == "today":
            tasks = [t for t in tasks if due(t) == today and t["status"] in open_statuses]
        elif view == "week":
            tasks = [
                t for t in tasks
                if due(t) and today <= due(t) <= week_end and t["status"] in open_statuses
            ]
        elif view == "overdue":
            tasks = [
                t for t in tasks
                if due(t) and due(t) < today and t["status"] in open_statuses
            ]
    return await with_responsibles(tasks, user)


@org_router.post("/tasks")
async def create_task(body: TaskBody, user: dict = Depends(get_current_user)):
    if not body.title or not body.title.strip():
        raise HTTPException(status_code=400, detail="Le titre est obligatoire")
    doc = {
        "id": new_id(),
        "owner_id": user["id"],
        "title": body.title.strip(),
        "description": body.description,
        "project_id": body.project_id,
        "step_id": body.step_id,
        "priority": body.priority or "normale",
        "status": body.status or "a_faire",
        "start_date": body.start_date,
        "due_date": body.due_date,
        "estimated_duration_minutes": body.estimated_duration_minutes,
        "subtasks": body.subtasks or [],
        "checklist": body.checklist or [],
        "reminder_at": body.reminder_at,
        "notes": body.notes,
        "responsible_id": None if body.assigned_user_id else user["id"],
        "assigned_user_id": body.assigned_user_id,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    if "responsible_id" in body.model_fields_set:
        doc["responsible_id"] = body.responsible_id
    await validate_task(doc, user)
    await db.tasks.insert_one(doc)
    return (await with_responsibles([clean(doc)], user))[0]


@org_router.get("/tasks/{tid}")
async def get_task(tid: str, user: dict = Depends(get_current_user)):
    t = await db.tasks.find_one({"id": tid, "owner_id": user["id"]}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    return (await with_responsibles([t], user))[0]


@org_router.put("/tasks/{tid}")
async def update_task(tid: str, body: TaskUpdate, user: dict = Depends(get_current_user)):
    existing = await get_task(tid, user)
    clearable = {"reminder_at", "responsible_id", "assigned_user_id", "project_id", "step_id", "due_date", "start_date"}
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k in clearable}
    await validate_task(updates, user, existing)
    if not updates:
        raise HTTPException(status_code=400, detail="Aucune donnée à mettre à jour")
    updates["updated_at"] = now_iso()
    res = await db.tasks.update_one(
        {"id": tid, "owner_id": user["id"]}, {"$set": updates}
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    return await get_task(tid, user)


@org_router.delete("/tasks/{tid}")
async def delete_task(tid: str, user: dict = Depends(get_current_user)):
    res = await db.tasks.delete_one({"id": tid, "owner_id": user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    return {"ok": True}


# ------------------------------------------------------------------ dashboard
@org_router.get("/dashboard")
async def dashboard(user: dict = Depends(get_current_user)):
    oid = user["id"]
    today = studio_today().isoformat()
    open_statuses = {"a_faire", "en_cours", "en_attente", "bloquee", "a_verifier"}
    tasks = await db.tasks.find({"owner_id": oid}, {"_id": 0}).to_list(2000)

    def due(t):
        return (t.get("due_date") or "")[:10]

    today_tasks = [t for t in tasks if due(t) == today and t["status"] in open_statuses]
    overdue = [t for t in tasks if due(t) and due(t) < today and t["status"] in open_statuses]
    urgent = [t for t in tasks if t.get("priority") == "urgente" and t["status"] in open_statuses]

    projects = await db.projects.find(
        {"owner_id": oid, "status": {"$nin": ["termine", "archive"]}}, {"_id": 0}
    ).to_list(500)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    stale = [p for p in projects if (p.get("updated_at") or "") < cutoff]

    docs = await db.documents.find({"owner_id": oid}, {"_id": 0}).to_list(3000)
    documents_a_verifier = len([d for d in docs if d.get("status") == "a_verifier"])
    cutoff3 = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    documents_a_preparer = len([
        d for d in docs
        if d.get("status") == "brouillon" and (d.get("created_at") or "") < cutoff3
    ])

    contacts = await db.contacts.find({"owner_id": oid}, {"_id": 0}).to_list(3000)
    clients_a_relancer = len([
        c for c in contacts
        if c.get("next_action_date") and c["next_action_date"][:10] <= today
        and c.get("status") != "archive"
    ])

    week_end = (studio_today() + timedelta(days=7)).isoformat()
    meetings = await db.meetings.find({"owner_id": oid}, {"_id": 0, "site": 0}).to_list(3000)
    prochains_rendez_vous = len([
        m for m in meetings
        if m.get("date") and today <= m["date"][:10] <= week_end
    ])

    decisions_recentes = await db.decisions.count_documents({"owner_id": oid})
    notes_importantes = await db.notes.count_documents({"owner_id": oid, "pinned": True})

    return {
        "today_tasks": len(today_tasks),
        "overdue_tasks": len(overdue),
        "urgent_tasks": len(urgent),
        "active_projects": len(projects),
        "stale_projects": len(stale),
        "documents_a_verifier": documents_a_verifier,
        "documents_a_preparer": documents_a_preparer,
        "clients_a_relancer": clients_a_relancer,
        "prochains_rendez_vous": prochains_rendez_vous,
        "decisions_recentes": decisions_recentes,
        "notes_importantes": notes_importantes,
    }


# ==================================================================
# PHASE 2 — Contacts, Documents, Meetings, Decisions, Notes
# ==================================================================
def strip_none(model: BaseModel) -> dict:
    # Only fields sent by the client; model defaults never overwrite stored values.
    return {k: v for k, v in model.model_dump(exclude_unset=True).items() if v is not None}


def source_key(owner_id, *parts) -> str:
    return ":".join([owner_id, *map(str, parts)])


def text_hash(text) -> str:
    return hashlib.sha256((text or "").encode()).hexdigest()[:16]


async def convert_once(collection, key, doc):
    """Insert doc once per source key; concurrent or repeated calls get the first one."""
    found = await collection.find_one({"source_key": key, "owner_id": doc["owner_id"]}, {"_id": 0})
    if found:
        return found, True
    doc["source_key"] = key
    try:
        await collection.insert_one(doc)
    except DuplicateKeyError:
        return await collection.find_one({"source_key": key, "owner_id": doc["owner_id"]}, {"_id": 0}), True
    return clean(doc), False


async def conversion_indexes(database):
    for name in ("tasks", "decisions"):
        await database[name].create_index("source_key", unique=True, sparse=True)


# ------------------------------------------------------------------ contacts
class ContactBody(BaseModel):
    name: str
    organization: Optional[str] = None
    role: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    type: Optional[str] = "prospect"
    status: Optional[str] = "nouveau"
    source: Optional[str] = None
    project_ids: Optional[List[str]] = None
    last_contact_date: Optional[str] = None
    next_action_text: Optional[str] = None
    next_action_date: Optional[str] = None
    notes: Optional[str] = None


class ContactUpdate(ContactBody):
    name: Optional[str] = None


@org_router.get("/contacts")
async def list_contacts(type: Optional[str] = None, status: Optional[str] = None,
                        user: dict = Depends(get_current_user)):
    q = {"owner_id": user["id"]}
    if type:
        q["type"] = type
    if status:
        q["status"] = status
    return await db.contacts.find(q, {"_id": 0}).sort("updated_at", -1).to_list(2000)


@org_router.post("/contacts")
async def create_contact(body: ContactBody, user: dict = Depends(get_current_user)):
    doc = {
        "id": new_id(), "owner_id": user["id"], **body.model_dump(),
        "project_ids": body.project_ids or [],
        "created_at": now_iso(), "updated_at": now_iso(),
    }
    await db.contacts.insert_one(doc)
    return clean(doc)


@org_router.get("/contacts/{cid}")
async def get_contact(cid: str, user: dict = Depends(get_current_user)):
    c = await db.contacts.find_one({"id": cid, "owner_id": user["id"]}, {"_id": 0})
    if not c:
        raise HTTPException(status_code=404, detail="Contact introuvable")
    pids = c.get("project_ids", [])
    projects = await db.projects.find({"id": {"$in": pids}, "owner_id": user["id"]}, {"_id": 0}).to_list(500)
    meetings = await db.meetings.find({"contact_id": cid, "owner_id": user["id"]}, {"_id": 0, "site": 0}).sort("date", -1).to_list(500)
    notes = await db.notes.find({"contact_id": cid, "owner_id": user["id"]}, {"_id": 0}).sort("created_at", -1).to_list(500)
    documents = await db.documents.find({"project_id": {"$in": pids}, "owner_id": user["id"]}, {"_id": 0}).to_list(500)
    return {"contact": c, "projects": projects, "meetings": meetings, "notes": notes, "documents": documents}


@org_router.put("/contacts/{cid}")
async def update_contact(cid: str, body: ContactUpdate, user: dict = Depends(get_current_user)):
    updates = strip_none(body)
    updates["updated_at"] = now_iso()
    res = await db.contacts.update_one({"id": cid, "owner_id": user["id"]}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Contact introuvable")
    return await db.contacts.find_one({"id": cid}, {"_id": 0})


@org_router.delete("/contacts/{cid}")
async def delete_contact(cid: str, user: dict = Depends(get_current_user)):
    res = await db.contacts.delete_one({"id": cid, "owner_id": user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Contact introuvable")
    await db.tasks.update_many({"owner_id": user["id"], "responsible_id": cid, "assigned_user_id": None},
                               {"$set": {"responsible_id": None, "updated_at": now_iso()}})
    return {"ok": True}


# ------------------------------------------------------------------ documents
class DocumentFields(BaseModel):
    title: str
    folder: Optional[document_folders.Folder] = None
    project_id: Optional[str] = None
    step_id: Optional[str] = None
    category: Optional[str] = "plan"
    version: Optional[str] = None
    date: Optional[str] = None
    status: Optional[str] = "brouillon"
    external_link: Optional[str] = None
    comment: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("external_link")
    @classmethod
    def check_link(cls, value):
        return document_files.private_link(value)


class DocumentBody(DocumentFields):
    awaiting_file: bool = False


class DocumentUpdate(DocumentFields):
    title: Optional[str] = None


@org_router.get("/documents")
async def list_documents(project_id: Optional[str] = None, category: Optional[str] = None,
                         status: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {"owner_id": user["id"]}
    if project_id:
        q["project_id"] = project_id
    if category:
        q["category"] = category
    if status:
        q["status"] = status
    rows = await db.documents.find(q, {"_id": 0}).sort("updated_at", -1).to_list(3000)
    return [document_folders.classify(doc) for doc in rows]


async def check_document_project(doc, user):
    pid = doc.get("project_id")
    if not pid:
        if doc.get("category") in document_folders.CONTRACTS or doc.get("folder"):
            raise HTTPException(422, "Projet requis pour ce classement")
    elif not await db.projects.find_one({"id": pid, "owner_id": user["id"]}, {"_id": 1}):
        raise HTTPException(422, "Projet introuvable")


@org_router.post("/documents")
async def create_document(body: DocumentBody, user: dict = Depends(get_current_user)):
    doc = {
        "id": new_id(), "owner_id": user["id"], **body.model_dump(),
        "created_at": now_iso(), "updated_at": now_iso(),
    }
    await check_document_project(doc, user)
    await db.documents.insert_one(doc)
    await document_folders.promote(db.documents, doc, now_iso())
    return document_folders.classify(clean(doc))


async def complete_document_upload(did, user):
    """Run once, after successful attachment storage. Failed uploads preserve the previous file."""
    result = await db.documents.find_one_and_update(
        {"id": did, "owner_id": user["id"], "awaiting_file": True,
         "attachment": {"$exists": True}},
        {"$set": {"awaiting_file": False}}, projection={"_id": 0},
    )
    if result:
        result["awaiting_file"] = False
        await document_folders.promote(db.documents, result, now_iso())


@org_router.put("/documents/{did}")
async def update_document(did: str, body: DocumentUpdate, user: dict = Depends(get_current_user)):
    updates = strip_none(body)
    query = {"id": did, "owner_id": user["id"]}
    if updates.keys() & {"project_id", "category", "folder"}:
        current = await db.documents.find_one(query, {"category": 1, "project_id": 1, "folder": 1})
        if not current:
            raise HTTPException(404, "Document introuvable")
        await check_document_project({**current, **updates}, user)
    updates["updated_at"] = now_iso()
    doc = await db.documents.find_one_and_update(
        query, {"$set": updates}, projection={"_id": 0}, return_document=True,
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document introuvable")
    return document_folders.classify(doc)


@org_router.delete("/documents/{did}")
async def delete_document(did: str, user: dict = Depends(get_current_user)):
    key = {"id": did, "owner_id": user["id"]}
    doc = await db.documents.find_one_and_delete(key)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    if doc.get("attachment"):
        await db.document_files.delete_one({"_id": doc["attachment"]["blob_id"], **key})
    return {"ok": True}


@org_router.put("/documents/{did}/file")
async def attach_document(did: str, request: Request, background_tasks: BackgroundTasks, user: dict = Depends(get_current_user)):
    metadata = await document_files.upload(db, {"id": did, "owner_id": user["id"]}, request, now_iso())
    await complete_document_upload(did, user)
    if drive_sync.configured() and drive_sync.owner(user):
        doc = await db.documents.find_one({"id": did, "owner_id": user["id"]}, {"project_id": 1})
        if doc:
            background_tasks.add_task(project_files.after_save, db, user, doc.get("project_id"), "document", did)
    return metadata


@org_router.get("/documents/{did}/file")
async def download_document(did: str, user: dict = Depends(get_current_user)):
    return await document_files.download(db, {"id": did, "owner_id": user["id"]})


# ------------------------------------------------------------------ meetings
class MeetingBody(BaseModel):
    title: str
    project_id: Optional[str] = None
    contact_id: Optional[str] = None
    type: Optional[str] = "reunion_client"
    date: Optional[str] = None
    time: Optional[str] = None
    location: Optional[str] = None
    video_link: Optional[str] = None
    agenda: Optional[str] = None
    notes: Optional[str] = None
    decisions_text: Optional[str] = None
    actions: Optional[List[dict]] = None
    document_ids: Optional[List[str]] = None
    next_step_text: Optional[str] = None


class MeetingUpdate(MeetingBody):
    title: Optional[str] = None


@org_router.get("/meetings")
async def list_meetings(project_id: Optional[str] = None, type: Optional[str] = None,
                        date_from: Optional[str] = None, date_to: Optional[str] = None,
                        user: dict = Depends(get_current_user)):
    q = {"owner_id": user["id"]}
    if project_id:
        q["project_id"] = project_id
    if type:
        q["type"] = type
    if date_from or date_to:
        q["date"] = {}
        if date_from:
            q["date"]["$gte"] = date_from
        if date_to:
            q["date"]["$lte"] = date_to
    return await db.meetings.find(q, {"_id": 0, "site.photos": 0, "site.specialties": 0, "site.header": 0, "site.prior": 0, "site.follow": 0,
        "site.checks": 0, "site.points": 0, "site.participants": 0, "site.summary": 0}).sort("date", -1).to_list(2000)


@org_router.post("/meetings")
async def create_meeting(body: MeetingBody, user: dict = Depends(get_current_user)):
    if body.type == "visite_chantier":
        if not body.project_id or not await db.projects.find_one({"id": body.project_id, "owner_id": user["id"]}):
            raise HTTPException(status_code=422, detail="Projet requis pour cette visite")
        try:
            date.fromisoformat(body.date or "")
        except ValueError:
            raise HTTPException(status_code=422, detail="Date de visite invalide")
    doc = {
        "id": new_id(), "owner_id": user["id"], **body.model_dump(),
        "actions": body.actions or [], "document_ids": body.document_ids or [],
        "created_at": now_iso(), "updated_at": now_iso(),
    }
    await db.meetings.insert_one(doc)
    return clean(doc)


@org_router.get("/meetings/{mid}")
async def get_meeting(mid: str, user: dict = Depends(get_current_user)):
    return await owned_meeting(mid, user, False)


async def owned_meeting(mid, user, include_photos=True):
    projection = {"_id": 0} if include_photos else {"_id": 0, "site.photos": 0}
    m = await db.meetings.find_one({"id": mid, "owner_id": user["id"]}, projection)
    if not m:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    return m


@org_router.get("/site-templates")
async def site_templates(user: dict = Depends(get_current_user)):
    return {"can_review": site_catalog.reviewer(user), "items": await site_catalog.catalog(db, user)}


@org_router.post("/site-templates/{code}/approve")
async def approve_site_template(code: str, body: site_catalog.Approval, user: dict = Depends(get_current_user)):
    await site_catalog.approve(db, code, body, user)
    return await site_templates(user)


@org_router.get("/projects/{pid}/site-reserves")
async def site_reserves(pid: str, user: dict = Depends(get_current_user)):
    await get_project(pid, user)
    return await site_visits.register(db, pid, user["id"])


@org_router.get("/meetings/{mid}/site")
async def site_detail(mid: str, response: Response, user: dict = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    return await site_visits.snapshot(db, await owned_meeting(mid, user))


@org_router.put("/meetings/{mid}/site")
async def save_site(mid: str, request: Request, response: Response, background_tasks: BackgroundTasks, user: dict = Depends(get_current_user),
                    compact: bool = False):
    response.headers["Cache-Control"] = "private, no-store"
    visit = await owned_meeting(mid, user)
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > 11_000_000:
            raise HTTPException(413, "Trop de données pour cette visite")
        payload.extend(chunk)
    try:
        body = site_visits.Report.model_validate_json(payload)
    except ValidationError:
        raise HTTPException(422, "Contenu de visite invalide")
    saved = await site_visits.save(db, visit, body, user)
    if saved["final"]:
        background_tasks.add_task(project_files.after_save, db, user, visit.get("project_id"), "pv", mid)
    if compact:
        # Only omit bytes the client already has. Keep the immutable DB copy intact.
        saved = {**saved, "photos": [photo if source.image else {**photo, "image": ""}
                                    for photo, source in zip(saved["photos"], body.photos)]}
    return saved


@org_router.get("/meetings/{mid}/site/pdf")
async def site_pdf(mid: str, user: dict = Depends(get_current_user), revision: Optional[int] = None):
    visit = await owned_meeting(mid, user)
    report = visit.get("site")
    if not report:
        raise HTTPException(409, "Enregistrez la visite avant export")
    if revision is not None and revision != report["revision"]:
        raise HTTPException(409, "Cette version a changé. Rouvrez la visite pour consulter le PDF.")
    if not report["final"]:
        # Another visit may have closed a reserve without changing this
        # draft’s own revision. Never print stale details or sign a live view.
        current = await site_visits.snapshot(db, visit)
        if any(current.get(k) != report.get(k) for k in ("header", "prior", "follow")):
            raise HTTPException(409, "Rouvrez et enregistrez le brouillon actualisé avant export.")
    content = await run_in_threadpool(render_site_pdf, mid, report)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="SMK-PV-{mid[:8]}-v{report["revision"]}.pdf"',
        "Cache-Control": "private, no-store",
    })


@org_router.put("/meetings/{mid}")
async def update_meeting(mid: str, body: MeetingUpdate, user: dict = Depends(get_current_user)):
    updates = strip_none(body)
    for _ in range(5):
        original = await get_meeting(mid, user)
        if original["type"] == "visite_chantier" or updates.get("type") == "visite_chantier":
            if original.get("site", {}).get("final") or any(
                key in updates and updates[key] != original.get(key) for key in ("project_id", "date", "type")
            ):
                raise HTTPException(409, "Visite verrouillée")
        change = dict(updates, updated_at=now_iso())
        query = {"id": mid, "owner_id": user["id"], "site.final": {"$ne": True}}
        if "actions" in updates:
            change["actions"] = keep_conversions(updates["actions"], original.get("actions") or [])
            # Write only over the list just read; a concurrent conversion or addition forces a re-read.
            query["actions"] = original.get("actions")
        res = await db.meetings.update_one(query, {"$set": change})
        if res.matched_count:
            return await get_meeting(mid, user)
        if "actions" not in updates:
            break
    if "actions" in updates:
        raise HTTPException(409, "Actions modifiées simultanément, rechargez la réunion")
    raise HTTPException(status_code=404, detail="Réunion introuvable")


def keep_conversions(actions, previous):
    # Recorded actions are append-only through PUT and keep their task link.
    actions = [dict(a) for a in actions]
    if len(actions) < len(previous) or any(
            actions[i].get("text") != old.get("text") for i, old in enumerate(previous)):
        raise HTTPException(409, "Actions modifiées entre-temps, rechargez la réunion")
    for i, old in enumerate(previous):
        actions[i]["converted_to_task_id"] = old.get("converted_to_task_id")
    for action in actions[len(previous):]:
        action["converted_to_task_id"] = None
    return actions


class ActionBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@org_router.post("/meetings/{mid}/actions")
async def add_meeting_action(mid: str, body: ActionBody, user: dict = Depends(get_current_user)):
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Action vide")
    await get_meeting(mid, user)
    res = await db.meetings.update_one(
        {"id": mid, "owner_id": user["id"], "site.final": {"$ne": True}},
        {"$push": {"actions": {"text": text, "converted_to_task_id": None}}, "$set": {"updated_at": now_iso()}})
    if not res.matched_count:
        raise HTTPException(409, "Visite verrouillée")
    return await get_meeting(mid, user)


@org_router.delete("/meetings/{mid}")
async def delete_meeting(mid: str, user: dict = Depends(get_current_user)):
    if (await get_meeting(mid, user)).get("site"):
        raise HTTPException(409, "Visite avec PV conservée pour le suivi")
    res = await db.meetings.delete_one({"id": mid, "owner_id": user["id"], "site": {"$exists": False}})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    return {"ok": True}


@org_router.post("/meetings/{mid}/actions/{action_index}/convert-to-task")
async def meeting_action_to_task(mid: str, action_index: int, user: dict = Depends(get_current_user)):
    m = await db.meetings.find_one({"id": mid, "owner_id": user["id"]})
    if not m:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    if m.get("site", {}).get("final"):
        raise HTTPException(409, "Visite verrouillée")
    actions = m.get("actions", [])
    if action_index < 0 or action_index >= len(actions):
        raise HTTPException(status_code=404, detail="Action introuvable")
    action = actions[action_index]
    # idempotency: if already converted, return the existing task, do not create a duplicate
    existing_id = action.get("converted_to_task_id")
    if existing_id:
        existing = await db.tasks.find_one({"id": existing_id, "owner_id": user["id"]}, {"_id": 0})
        if existing:
            return {"ok": True, "task_id": existing_id, "already_converted": True,
                    "meeting": await get_meeting(mid, user)}
    text = action.get("text", "Action")
    task, again = await convert_once(db.tasks, source_key(user["id"], "meeting-action", mid, action_index, text_hash(text)), {
        "id": new_id(), "owner_id": user["id"], "title": text,
        "description": None, "project_id": m.get("project_id"), "step_id": None,
        "priority": "normale", "status": "a_faire", "start_date": None, "due_date": None,
        "estimated_duration_minutes": None, "subtasks": [], "checklist": [],
        "reminder_at": None, "notes": f"Issue de la réunion: {m.get('title')}",
        "responsible_id": user["id"], "created_at": now_iso(), "updated_at": now_iso(),
    })
    slot = f"actions.{action_index}"
    meeting_key = {"id": mid, "owner_id": user["id"]}
    linked = await db.meetings.update_one(
        {**meeting_key, "site.final": {"$ne": True}, f"{slot}.text": action.get("text"),
         f"{slot}.converted_to_task_id": {"$in": [None, task["id"]]}},
        {"$set": {f"{slot}.converted_to_task_id": task["id"], "updated_at": now_iso()}})
    meeting = await db.meetings.find_one(meeting_key, {"_id": 0, "site.photos": 0})
    current = ((meeting or {}).get("actions") or [])[action_index:action_index + 1]
    if not current or current[0].get("converted_to_task_id") != task["id"]:
        # Clean up only the new task from a failed link, even if the meeting was deleted.
        if not again and not linked.matched_count:
            await db.tasks.delete_one({"id": task["id"], "owner_id": user["id"], "source_key": task["source_key"]})
        if meeting is None:
            raise HTTPException(404, "Réunion introuvable")
        raise HTTPException(409, "Action modifiée ou visite verrouillée pendant la conversion")
    return {"ok": True, "task_id": task["id"], "already_converted": again, "meeting": meeting}


@org_router.post("/meetings/{mid}/convert-decision")
async def meeting_to_decision(mid: str, user: dict = Depends(get_current_user)):
    m = await db.meetings.find_one({"id": mid, "owner_id": user["id"]})
    if not m:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    text = (m.get("decisions_text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Aucune décision à enregistrer")
    doc, again = await convert_once(db.decisions, source_key(user["id"], "meeting-decision", mid, text_hash(text)), {
        "id": new_id(), "owner_id": user["id"], "title": text[:80],
        "description": text, "project_id": m.get("project_id"), "step_id": None,
        "date": m.get("date") or date.today().isoformat(),
        "origin": f"Réunion: {m.get('title')}", "meeting_id": mid,
        "justification": None, "impact": None, "document_id": None,
        "notes": None, "created_at": now_iso(),
    })
    return {**doc, "already_converted": again}


# ------------------------------------------------------------------ decisions
class DecisionBody(BaseModel):
    title: str
    description: Optional[str] = None
    project_id: Optional[str] = None
    step_id: Optional[str] = None
    date: Optional[str] = None
    origin: Optional[str] = None
    meeting_id: Optional[str] = None
    justification: Optional[str] = None
    impact: Optional[str] = None
    document_id: Optional[str] = None
    notes: Optional[str] = None


class DecisionUpdate(DecisionBody):
    title: Optional[str] = None


@org_router.get("/decisions")
async def list_decisions(project_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {"owner_id": user["id"]}
    if project_id:
        q["project_id"] = project_id
    return await db.decisions.find(q, {"_id": 0}).sort("date", -1).to_list(2000)


@org_router.post("/decisions")
async def create_decision(body: DecisionBody, user: dict = Depends(get_current_user)):
    doc = {
        "id": new_id(), "owner_id": user["id"], **body.model_dump(),
        "date": body.date or date.today().isoformat(), "created_at": now_iso(),
    }
    await db.decisions.insert_one(doc)
    return clean(doc)


@org_router.put("/decisions/{did}")
async def update_decision(did: str, body: DecisionUpdate, user: dict = Depends(get_current_user)):
    updates = strip_none(body)
    res = await db.decisions.update_one({"id": did, "owner_id": user["id"]}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Décision introuvable")
    return await db.decisions.find_one({"id": did}, {"_id": 0})


@org_router.delete("/decisions/{did}")
async def delete_decision(did: str, user: dict = Depends(get_current_user)):
    res = await db.decisions.delete_one({"id": did, "owner_id": user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Décision introuvable")
    return {"ok": True}


# ------------------------------------------------------------------ notes
class NoteBody(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    category: Optional[str] = "idee"
    project_id: Optional[str] = None
    contact_id: Optional[str] = None
    tags: Optional[List[str]] = None
    pinned: Optional[bool] = False


@org_router.get("/notes")
async def list_notes(category: Optional[str] = None, project_id: Optional[str] = None,
                     pinned: Optional[bool] = None, user: dict = Depends(get_current_user)):
    q = {"owner_id": user["id"]}
    if category:
        q["category"] = category
    if project_id:
        q["project_id"] = project_id
    if pinned is not None:
        q["pinned"] = pinned
    return await db.notes.find(q, {"_id": 0}).sort("updated_at", -1).to_list(2000)


@org_router.post("/notes")
async def create_note(body: NoteBody, user: dict = Depends(get_current_user)):
    doc = {
        "id": new_id(), "owner_id": user["id"], **body.model_dump(),
        "tags": body.tags or [], "pinned": bool(body.pinned),
        "created_at": now_iso(), "updated_at": now_iso(),
    }
    await db.notes.insert_one(doc)
    return clean(doc)


@org_router.put("/notes/{nid}")
async def update_note(nid: str, body: NoteBody, user: dict = Depends(get_current_user)):
    updates = strip_none(body)
    updates["updated_at"] = now_iso()
    res = await db.notes.update_one({"id": nid, "owner_id": user["id"]}, {"$set": updates})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Note introuvable")
    return await db.notes.find_one({"id": nid}, {"_id": 0})


@org_router.delete("/notes/{nid}")
async def delete_note(nid: str, user: dict = Depends(get_current_user)):
    res = await db.notes.delete_one({"id": nid, "owner_id": user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Note introuvable")
    return {"ok": True}


@org_router.post("/notes/{nid}/convert-to-task")
async def note_to_task(nid: str, user: dict = Depends(get_current_user)):
    n = await db.notes.find_one({"id": nid, "owner_id": user["id"]})
    if not n:
        raise HTTPException(status_code=404, detail="Note introuvable")
    title = (n.get("title") or n.get("content") or "Note")[:120]
    task, again = await convert_once(db.tasks, source_key(user["id"], "note-task", nid, text_hash(title + "|" + (n.get("content") or ""))), {
        "id": new_id(), "owner_id": user["id"], "title": title, "description": n.get("content"),
        "project_id": n.get("project_id"), "step_id": None, "priority": "normale",
        "status": "a_faire", "start_date": None, "due_date": None,
        "estimated_duration_minutes": None, "subtasks": [], "checklist": [],
        "reminder_at": None, "notes": None, "responsible_id": user["id"],
        "created_at": now_iso(), "updated_at": now_iso(),
    })
    return {"ok": True, "task_id": task["id"], "already_converted": again}


@org_router.post("/notes/{nid}/convert-to-decision")
async def note_to_decision(nid: str, user: dict = Depends(get_current_user)):
    n = await db.notes.find_one({"id": nid, "owner_id": user["id"]})
    if not n:
        raise HTTPException(status_code=404, detail="Note introuvable")
    title = (n.get("title") or n.get("content") or "Décision")[:80]
    doc, again = await convert_once(db.decisions, source_key(user["id"], "note-decision", nid, text_hash(title + "|" + (n.get("content") or ""))), {
        "id": new_id(), "owner_id": user["id"],
        "title": title,
        "description": n.get("content"), "project_id": n.get("project_id"), "step_id": None,
        "date": date.today().isoformat(), "origin": "Note", "meeting_id": None,
        "justification": None, "impact": None, "document_id": None, "notes": None,
        "created_at": now_iso(),
    })
    return {"ok": True, "decision_id": doc["id"], "already_converted": again}


# ------------------------------------------------------------------ seed
TEMPLATES = [
    {"name": "Villa", "type": "construction_neuve", "steps": [
        "Relevé & programme", "Esquisse (ESQ)", "Avant-projet (APS/APD)",
        "Permis de construire", "Dossier de consultation (DCE)", "Suivi de chantier", "Réception"]},
    {"name": "Appartement", "type": "architecture_interieure", "steps": [
        "Relevé existant", "Concept & moodboard", "Plans d'aménagement",
        "Choix matériaux", "Dossier technique", "Suivi travaux"]},
    {"name": "Commerce", "type": "amenagement", "steps": [
        "Analyse du local", "Concept commercial", "Plans & vitrine",
        "Dossier autorisations", "Chiffrage & DCE", "Chantier & livraison"]},
    {"name": "Restaurant", "type": "amenagement", "steps": [
        "Programme & flux", "Concept & ambiance", "Plans cuisine & salle",
        "Normes & sécurité", "Dossier technique", "Suivi de chantier", "Réception"]},
    {"name": "Bureau", "type": "amenagement", "steps": [
        "Analyse des besoins", "Space planning", "Aménagement & mobilier",
        "Dossier technique", "Chantier & installation"]},
    {"name": "Rénovation intérieure", "type": "renovation", "steps": [
        "Diagnostic existant", "Esquisse rénovation", "Plans détaillés",
        "Dossier travaux", "Suivi de chantier", "Réception"]},
    {"name": "Étude urbaine", "type": "urbanisme", "steps": [
        "Diagnostic territorial", "Enjeux & orientations", "Scénarios d'aménagement",
        "Plan directeur", "Restitution"]},
    {"name": "Concours", "type": "concours", "steps": [
        "Analyse du programme", "Parti architectural", "Développement projet",
        "Rendu & maquette", "Dépôt du concours"]},
    {"name": "Suivi de chantier", "type": "suivi_chantier", "steps": [
        "Préparation chantier", "Installation", "Gros œuvre",
        "Second œuvre", "Finitions", "Réception & levée réserves"]},
]

EXAMPLE_TASKS = {
    "Esquisse (ESQ)": ["Finaliser les plans d'esquisse", "Préparer le rendu client"],
    "Relevé & programme": ["Organiser la visite du terrain"],
}


async def seed():
    email = os.environ["FOUNDER_EMAIL"].strip().lower()
    password = os.environ["FOUNDER_PASSWORD"]
    name = os.environ.get("FOUNDER_NAME", "Studio SMK")

    user = await db.users.find_one({"email": email})
    if not user:
        uid = new_id()
        await db.users.insert_one({
            "id": uid, "email": email, "name": name,
            "password_hash": hash_password(password), "created_at": now_iso(),
        })
        logger.info(f"Seeded founder user {email}")
    else:
        uid = user["id"]
        if not user.get("password_managed") and not verify_password(password, user["password_hash"]):
            await db.users.update_one(
                {"id": uid, "password_hash": user["password_hash"], "password_managed": {"$ne": True}},
                {"$set": {"password_hash": hash_password(password)}}
            )
            await db.auth_sessions.delete_many({"uid": uid})

    # templates
    for tpl in TEMPLATES:
        existing = await db.project_templates.find_one({"name": tpl["name"]})
        steps = [{"name": s, "order": i} for i, s in enumerate(tpl["steps"])]
        tasks = []
        for s in tpl["steps"]:
            for tt in EXAMPLE_TASKS.get(s, []):
                tasks.append({"title": tt, "step_name": s})
        payload = {"name": tpl["name"], "type": tpl["type"], "steps": steps, "tasks": tasks}
        if existing:
            await db.project_templates.update_one({"id": existing["id"]}, {"$set": payload})
        else:
            payload["id"] = new_id()
            await db.project_templates.insert_one(payload)

    # example project
    if os.environ.get("SEED_EXAMPLE_PROJECT") == "true":
        existing = await db.projects.find_one({"owner_id": uid, "reference": "SMK-DEMO"})
        if not existing:
            pid = new_id()
            await db.projects.insert_one({
                "id": pid, "owner_id": uid, "name": "Villa Anfa",
                "reference": "SMK-DEMO", "type": "construction_neuve",
                "discipline": "Architecture", "client_name": "Famille Berrada",
                "address": "Boulevard de l'Océan", "city": "Casablanca",
                "description": "Villa contemporaine de 320 m² avec patio et piscine.",
                "program": "R+1, 4 chambres, patio, piscine", "surface": "320 m²",
                "status": "en_cours", "current_step_id": None, "priority": "importante",
                "start_date": date.today().isoformat(),
                "target_date": (date.today() + timedelta(days=180)).isoformat(),
                "progress": 0, "next_step_text": "Valider l'avant-projet avec le client",
                "notes": "Projet de démonstration.",
                "created_at": now_iso(), "updated_at": now_iso(),
            })
            steps_names = TEMPLATES[0]["steps"]
            step_ids = {}
            for i, sn in enumerate(steps_names):
                sid = new_id()
                step_ids[sn] = sid
                st = "terminee" if i == 0 else ("en_cours" if i == 1 else "non_commencee")
                pr = 100 if i == 0 else (40 if i == 1 else 0)
                await db.project_steps.insert_one({
                    "id": sid, "owner_id": uid, "project_id": pid, "name": sn,
                    "status": st, "order": i, "start_date": None, "target_date": None,
                    "progress": pr, "notes": None,
                    "created_at": now_iso(), "updated_at": now_iso(),
                })
            await recompute_progress(pid, uid)
            demo_tasks = [
                ("Finaliser les plans d'esquisse", "Esquisse (ESQ)", "en_cours", "importante",
                 date.today().isoformat()),
                ("Préparer le rendu client", "Esquisse (ESQ)", "a_faire", "urgente",
                 date.today().isoformat()),
                ("Relancer le bureau d'études structure", None, "a_faire", "normale",
                 (date.today() - timedelta(days=2)).isoformat()),
            ]
            for title, sn, stt, pri, dd in demo_tasks:
                await db.tasks.insert_one({
                    "id": new_id(), "owner_id": uid, "title": title, "description": None,
                    "project_id": pid, "step_id": step_ids.get(sn) if sn else None,
                    "priority": pri, "status": stt, "start_date": None, "due_date": dd,
                    "estimated_duration_minutes": None, "subtasks": [], "checklist": [],
                    "reminder_at": None, "notes": None, "responsible_id": uid,
                    "created_at": now_iso(), "updated_at": now_iso(),
                })
            logger.info("Seeded example project Villa Anfa")


async def init_org():
    await security.indexes(db)
    await drive_transfers.indexes(db)
    await db.drive_states.create_index("expires", expireAfterSeconds=0)
    await db.users.create_index("email", unique=True)
    await db.projects.create_index("owner_id")
    await finance_db.projects.create_index("org_project_key", unique=True, sparse=True)
    await finance_db.clients.create_index("source_org_project", unique=True, sparse=True)
    await db.tasks.create_index("owner_id")
    await db.tasks.create_index([("assigned_user_id", 1), ("owner_id", 1), ("assigned_at", -1)])
    await db.projects.create_index([("mission_user_id", 1), ("owner_id", 1), ("mission_assigned_at", -1)])
    await db.meetings.create_index([("owner_id", 1), ("project_id", 1), ("site.final", 1)])
    await db.project_steps.create_index([("project_id", 1), ("order", 1)])
    await conversion_indexes(db)
    await seed()


@org_router.get("/")
async def org_root():
    return {"message": "SMK Organisation API"}


# Contract bytes never enter list responses.
@org_router.get("/projects/{pid}/contracts")
async def contract_list(pid: str, response: Response, user: dict = Depends(get_current_user)):
    q = contracts.scope(user, pid)
    await get_project(pid, user)
    response.headers["Cache-Control"] = "private, no-store"
    rows = db.contracts.find(q, {"_id": 0, "project_id": 1, "version": 1, "created": 1,
                                 "receipt": 1, "values": 1, "events.state": 1, "events.at": 1}).sort("version", -1)
    return {"versions": await rows.to_list(None), "fields": list(contracts.FIELDS),
            "template": bool(await db.contract_templates.find_one({"_id": user["id"]}, {"_id": 1}))}


async def contract_body(request, limit=5_000_000):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "Gabarit limité à 5 Mo" if limit == 5_000_000 else "Confirmation trop volumineuse")
        data.extend(chunk)
    return bytes(data)


@org_router.post("/projects/{pid}/contracts/preview")
async def contract_preview(pid: str, request: Request, response: Response, user: dict = Depends(get_current_user)):
    contracts.scope(user, pid)
    project = await get_project(pid, user)
    response.headers["Cache-Control"] = "private, no-store"
    return await contracts.preview(db, project, user, await contract_body(request), JWT_SECRET_ORG)


@org_router.post("/projects/{pid}/contracts/confirm")
async def contract_confirm(pid: str, request: Request, background_tasks: BackgroundTasks, response: Response, user: dict = Depends(get_current_user)):
    contracts.scope(user, pid)
    # Base64 of up to 5 MB of source + 14 MB of rendered documents + ticket.
    raw = await contract_body(request, 25_400_000)
    project = await get_project(pid, user)
    response.headers["Cache-Control"] = "private, no-store"
    record = await contracts.confirm(db, project, user, raw, JWT_SECRET_ORG)
    background_tasks.add_task(project_files.after_save, db, user, pid, "contract", record["version"])
    return record


@org_router.post("/projects/{pid}/contracts")
async def contract_create(pid: str, request: Request, background_tasks: BackgroundTasks, user: dict = Depends(get_current_user)):
    contracts.scope(user, pid)
    project = await get_project(pid, user)
    record = await contracts.generate(db, project, user, await contract_body(request))
    background_tasks.add_task(project_files.after_save, db, user, pid, "contract", record["version"])
    return record


@org_router.get("/projects/{pid}/contracts/{version}/{fmt}")
async def contract_download(pid: str, version: int, fmt: str, user: dict = Depends(get_current_user)):
    if fmt not in ("docx", "pdf"):
        raise HTTPException(404)
    item = await db.contracts.find_one(dict(contracts.scope(user, pid), version=version), {fmt: 1})
    if not item:
        raise HTTPException(404)
    return Response(item[fmt], media_type="application/pdf" if fmt == "pdf" else
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="SMK-V{version}.{fmt}"',
                             "Cache-Control": "private, no-store"})


@org_router.post("/projects/{pid}/contracts/{version}/{state}")
async def contract_mark(pid: str, version: int, state: str, user: dict = Depends(get_current_user)):
    if state not in contracts.STATES:
        raise HTTPException(422)
    query = dict(contracts.scope(user, pid), version=version)
    result = await db.contracts.update_one({**query, "events.state": {"$ne": state}},
        {"$push": {"events": {"state": state, "at": now_iso(), "by": user["id"]}}})
    if not result.matched_count:
        raise HTTPException(409, "Statut déjà enregistré ou version introuvable")
    return {"ok": True}


@org_router.get("/projects/{pid}/ledger")
async def project_ledger(pid: str, month: str = Query("", pattern=r"^(?:[0-9]{4}-(?:0[1-9]|1[0-2]))?$"),
                         user: dict = Depends(get_current_user)):
    await get_project(pid, user)
    return await studio_finance.ledger(finance_db, user, pid, month)


@org_router.get("/agenda")
async def agenda_items(user: dict = Depends(get_current_user)):
    return await agenda.events(db, user["id"], finance=finance_db, user=user)


@org_router.post("/agenda/{key}/read")
async def read_reminder(key: str, user: dict = Depends(get_current_user)):
    if not any(e["key"] == key and e["pending"] for e in await agenda.events(db, user["id"], finance=finance_db, user=user)):
        raise HTTPException(404, "Rappel indisponible")
    await db.read_alerts.update_one({"_id": key}, {"$setOnInsert": {"owner_id": user["id"], "at": now_iso()}}, upsert=True)
    return {"ok": True}


@org_router.get("/direction")
async def direction(month: str = Query(..., pattern=r"^[0-9]{4}-(?:0[1-9]|1[0-2])$"),
                    user: dict = Depends(get_current_user)):
    if not os.getenv("FOUNDER_EMAIL") or user.get("email", "").lower() != os.environ["FOUNDER_EMAIL"].strip().lower():
        raise HTTPException(403, "Accès direction requis")
    scope = {"owner_id": user["id"]}
    projects = {}
    async for project in db.projects.find({**scope, "status": {"$ne": "archive"}},
                                          {"id": 1, "name": 1, "mission_lead": 1, "target_date": 1, "status": 1}):
        projects[project["id"]] = dict(clean(project), tasks=0, done=0, late=0, issues=0, contract=None)
    today = studio_today().isoformat()
    async for task in db.tasks.find({**scope, "status": {"$ne": "annulee"}},
                                    {"project_id": 1, "status": 1, "due_date": 1}):
        row = projects.get(task.get("project_id"))
        if row:
            row["tasks"] += 1
            if task.get("status") == "terminee":
                row["done"] += 1
            elif task.get("due_date") and task["due_date"] < today:
                row["late"] += 1
    async for version in db.contracts.find(scope, {"project_id": 1, "events": 1, "version": 1}).sort("version", -1):
        row = projects.get(version["project_id"])
        if row and row["contract"] is None:
            row["contract"] = {"version": version["version"], "states": [e["state"] for e in version["events"]]}
    for event in await agenda.events(db, user["id"]):
        if event["kind"] == "issue" and event["project_id"] in projects:
            projects[event["project_id"]]["issues"] += 1
    summary = await studio_finance.ledger(finance_db, user, month=month) if project_sync.enabled(user) else None
    return {"finance": summary, "projects": sorted(projects.values(), key=lambda p: p.get("target_date") or "9999")}
