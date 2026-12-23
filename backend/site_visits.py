"""Site visit records and immutable snapshots for validated minutes."""
from datetime import date, datetime, timezone
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field, ConfigDict

POINTS = [
    ("before", "plans", "Plans de référence et indices en vigueur", "Reference plans and revisions"),
    ("before", "scope", "Zones à visiter, lots et intervenants attendus", "Areas, trades and expected attendees"),
    ("before", "previous", "PV précédent et corrections à revoir", "Previous minutes and actions to review"),
    ("during", "progress", "Avancement par zone et écarts au planning", "Progress by area and schedule deviations"),
    ("during", "layout", "Implantation, niveaux et dimensions observés", "Observed layout, levels and dimensions"),
    ("during", "openings", "Ouvertures, réservations et passages techniques", "Openings and service penetrations"),
    ("during", "materials", "Matériaux et références des échantillons", "Materials and sample references"),
    ("during", "finish", "Finitions, défauts visibles et localisation", "Finishes and location of visible defects"),
    ("during", "coordination", "Interfaces entre les lots et points bloquants", "Trade coordination and blockers"),
    ("during", "evidence", "Photos repérées et pièces justificatives", "Indexed photos and supporting documents"),
    ("after", "actions", "Décisions, responsables et délais de reprise", "Decisions, assignees and deadlines"),
    ("after", "next", "Prochaine visite et documents à transmettre", "Next visit and documents to send"),
]


class Form(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_max_length=2000, extra="forbid")


class Check(Form):
    result: Literal["", "ok", "issue", "na", "unverified"] = ""
    note: str = ""
    assignee: str = Field("", max_length=150)
    due: str = Field("", max_length=10)


class Follow(Form):
    closed: bool = False
    note: str = ""


class Report(Form):
    revision: int = Field(ge=0)
    participants: str = ""
    phase: str = ""
    summary: str = ""
    next_date: str = ""
    checks: dict[str, Check]
    follow: dict[str, Follow] = Field(default_factory=dict)
    finalize: bool = False


async def previous(db, visit):
    query = {"owner_id": visit["owner_id"], "project_id": visit["project_id"],
             "site.final": True, "id": {"$ne": visit["id"]}}
    issues, closed = {}, set()
    async for row in db.meetings.find(query, {"site": 1, "id": 1, "date": 1}):
        saved = row["site"]
        if row["date"] > visit["date"]:
            continue
        for _, key, label, english in saved["points"]:
            check = saved["checks"][key]
            if check["result"] == "issue":
                issues[row["id"] + ":" + key] = dict(check, label=label, english=english, date=row["date"])
        closed.update(k for k, item in saved["follow"].items() if item["closed"])
    return {k: v for k, v in issues.items() if k not in closed}


async def snapshot(db, visit):
    if visit.get("type") != "visite_chantier" or not visit.get("project_id"):
        raise HTTPException(422, "Visite de chantier avec projet requise")
    report = visit.get("site")
    if report and report["final"]:
        return report
    project = await db.projects.find_one({"id": visit["project_id"], "owner_id": visit["owner_id"]})
    if not project:
        raise HTTPException(404, "Projet introuvable")
    if not report:
        report = dict(revision=0, final=False, participants="", phase="", summary="", next_date="",
                      checks={key: Check().model_dump() for _, key, _, _ in POINTS}, points=POINTS, follow={})
    report["prior"] = await previous(db, visit)
    report["follow"] = {key: report["follow"].get(key, Follow().model_dump()) for key in report["prior"]}
    report["header"] = dict(project=project["name"], reference=project.get("reference"), title=visit["title"],
                            date=visit["date"], time=visit.get("time"), location=visit.get("location") or project.get("address"),
                            lead=project.get("mission_lead"), notes=visit.get("notes"),
                            decisions=visit.get("decisions_text"), actions=[a.get("text", "") for a in visit.get("actions") or []])
    return report


def valid_date(value, minimum):
    try:
        if date.fromisoformat(value).isoformat() != value or value < minimum:
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Date invalide ou antérieure à la visite")


async def save(db, visit, body, user):
    current = await snapshot(db, visit)
    if current["final"] or current["revision"] != body.revision or body.follow.keys() != current["prior"].keys():
        raise HTTPException(409, "Fiche modifiée ou validée. Rouvrez la visite.")
    if body.checks.keys() != current["checks"].keys():
        raise HTTPException(422, "Liste de contrôle incomplète")
    if body.next_date:
        valid_date(body.next_date, visit["date"])
    for check in body.checks.values():
        if check.result != "issue":
            check.assignee = check.due = ""
        if check.due:
            valid_date(check.due, visit["date"])
        if body.finalize:
            if not check.result or (check.result in ("issue", "unverified") and not check.note):
                raise HTTPException(422, "Renseignez les résultats et précisez les écarts ou points non vérifiés")
            if check.result == "issue" and not (check.assignee and check.due):
                raise HTTPException(422, "Responsable et échéance requis pour chaque réserve")
    if body.finalize and (not body.participants or not body.phase or any(not f.note for f in body.follow.values())):
        raise HTTPException(422, "Précisez les présents, la phase et le suivi des réserves")
    stamp = datetime.now(timezone.utc).isoformat()
    report = {**current, **body.model_dump(exclude={"finalize"}), "revision": body.revision + 1,
              "final": body.finalize, "author": user.get("name") or user["id"], "saved_at": stamp}
    query = {"id": visit["id"], "owner_id": user["id"], "updated_at": visit.get("updated_at"),
             "site.revision": body.revision if body.revision else {"$exists": False}}
    result = await db.meetings.update_one(query, {"$set": {"site": report, "updated_at": stamp}})
    if not result.matched_count:
        raise HTTPException(409, "Visite modifiée simultanément")
    return report
