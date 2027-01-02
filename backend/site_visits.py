"""Site visit records and immutable snapshots for validated minutes."""
from collections import Counter
from datetime import date, datetime, timezone
from typing import Literal
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from bson import BSON
import site_pdf
import site_photos
import site_catalog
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
    # A client can recognise its last acknowledged write after a lost response.
    # This is not authority to change a revision or replay a finalisation.
    save_id: str = Field("", pattern=r"^([0-9a-f]{32})?$")
    participants: str = ""
    phase: str = ""
    summary: str = ""
    next_date: str = ""
    checks: dict[str, Check]
    follow: dict[str, Follow] = Field(default_factory=dict)
    finalize: bool = False
    templates: dict[str, str] = Field(default_factory=dict, max_length=11)
    photos: list[site_photos.Photo] = Field(default_factory=list, max_length=12)


async def register(db, project_id, owner_id, visit=None):
    """Read immutable PV snapshots only. A repeated check is not the same issue.

    The date and the order of validation can differ, including on the same day.
    Opening events are indexed first to preserve identity across backdated PVs.
    Never return binary evidence, unvalidated drafts or orphaned follow-ups.
    """
    query = {"owner_id": owner_id, "project_id": project_id, "site.final": True}
    if visit:
        query.update(id={"$ne": visit["id"]}, date={"$lte": visit["date"]})
    fields = {"id": 1, "date": 1, "site.points": 1, "site.checks": 1, "site.follow": 1,
              "site.revision": 1, "site.author": 1, "site.saved_at": 1, "site.header.title": 1,
              "site.photos.target": 1}
    issues, reviews = {}, []
    async for row in db.meetings.find(query, fields).sort([("date", 1), ("site.saved_at", 1), ("id", 1)]):
        saved = row["site"]
        photos = Counter(p["target"] for p in saved.get("photos", []))
        source = dict(visit_id=row["id"], date=row["date"], title=saved.get("header", {}).get("title"),
                      revision=saved.get("revision"), author=saved.get("author"), saved_at=saved.get("saved_at"))
        for _, key, label, english in saved.get("points", []):
            check = saved.get("checks", {}).get(key, {})
            if check.get("result") != "issue":
                continue
            ref = row["id"] + ":" + key
            opening = dict(source, status="opened", note=check["note"], photo_count=photos[key])
            issues[ref] = dict(check, id=ref, label=label, english=english, date=row["date"],
                               events=[opening], closed=False)
        for ref, item in saved.get("follow", {}).items():
            reviews.append((ref, dict(source, status="closed" if item["closed"] else "reviewed",
                                      note=item["note"], photo_count=photos[ref])))
    for ref, event in reviews:
        issue = issues.get(ref)
        if not issue:
            continue
        if issue["closed"]:
            event["status"] = "evidence"
        elif event["status"] == "closed":
            issue["closed"] = True
        issue["events"].append(event)
    return list(issues.values())


async def previous(db, visit):
    issues = await register(db, visit["project_id"], visit["owner_id"], visit)
    active = {}
    for issue in issues:
        if not issue["closed"]:
            events = issue.pop("events")
            if len(events) > 1:
                issue["last_review"] = events[-1]
            active[issue["id"]] = issue
    return active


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
    # Refresh the view without changing the saved snapshot in memory. Keep
    # large photo payloads shared, copy only the editable follow-up entries.
    report = dict(report, follow={k: dict(v) for k, v in report["follow"].items()})
    # Another report may have closed a reserve while this draft was in progress.
    # Retain its observations and evidence without reopening it on later visits.
    active = await previous(db, visit)
    photographed = {p["target"] for p in report.get("photos", [])}
    for key, item in report.get("prior", {}).items():
        if key not in active and (key in photographed or report["follow"][key]["note"]):
            active[key] = dict(item, closed_elsewhere=True)
    report["prior"] = active
    report["follow"] = {key: report["follow"].get(key, Follow().model_dump()) for key in report["prior"]}
    for key, item in active.items():
        if item.get("closed_elsewhere"):
            report["follow"][key]["closed"] = True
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
    if ("photos" not in body.model_fields_set and current.get("photos")) or (
            "templates" not in body.model_fields_set and current.get("specialties")):
        raise HTTPException(409, "Rechargez la nouvelle version du formulaire")
    catalog = {item["code"]: item for item in await site_catalog.catalog(db, user)}
    selected = []
    for code, version in body.templates.items():
        item = catalog.get(code)
        if not item or item["version"] != version:
            raise HTTPException(409, "Version de checklist différente, relisez la phase")
        if body.finalize and not item.get("approved_at"):
            raise HTTPException(403, "Brouillon à valider par Khaoula")
        selected.append(item)
    if body.finalize and body.templates != {x["code"]: x["version"] for x in current.get("specialties", [])}:
        raise HTTPException(409, "Enregistrez le choix des phases avant validation")
    base = [p for p in current["points"] if p[0] != "special"]
    points = base + [["special", key, item["title"] + " · " + fr, item["english"] + " · " + en]
                     for item in selected for _, key, fr, en in item["points"]]
    if body.checks.keys() != {point[1] for point in points}:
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
    for key, item in current["prior"].items():
        if item.get("closed_elsewhere") and not body.follow[key].closed:
            raise HTTPException(409, "Réserve déjà levée dans une autre visite. Rouvrez la fiche.")
    targets = set(body.checks) | set(body.follow)
    photos = await run_in_threadpool(site_photos.prepare, body.photos, current.get("photos", []), targets)
    if body.finalize and any(p["target"] in body.checks and not body.checks[p["target"]].note for p in photos):
        raise HTTPException(422, "Ajoutez une observation pour chaque contrôle photographié")
    stamp = datetime.now(timezone.utc).isoformat()
    report = {**current, **body.model_dump(exclude={"finalize", "templates", "photos"}),
              "points": points, "specialties": selected, "photos": photos, "revision": body.revision + 1,
              "final": body.finalize, "author": user.get("name") or user["id"], "saved_at": stamp}
    query = {"id": visit["id"], "owner_id": user["id"], "updated_at": visit.get("updated_at"),
             "site.final": {"$ne": True},
             "site.revision": body.revision if body.revision else {"$exists": False}}
    if len(BSON.encode({**visit, "site": report})) > 15_000_000:
        raise HTTPException(413, "Volume maximal de la visite dépassé")
    # Render the exact candidate before locking it. The revision check below
    # still rejects edits racing with this potentially expensive operation.
    if body.finalize:
        try:
            await run_in_threadpool(site_pdf.render, visit["id"], report)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(422, "PDF non généré. Le PV reste modifiable. Vérifiez les photos et le texte.") from exc
    result = await db.meetings.update_one(query, {"$set": {"site": report, "updated_at": stamp}})
    if not result.matched_count:
        raise HTTPException(409, "Visite modifiée simultanément")
    return report
