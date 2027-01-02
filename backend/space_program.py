"""Authenticated concept studies. All geometry is derived from validated inputs."""
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import hmac
import json
from math import log
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

import brief_dialogue
import architecture_brief
import architecture_engine
import brief_interpreter
import concept_files
import plan_revision
import level_review
import cad_review
import studio_plan
import org_routes as org
from studio_ops import director

router = APIRouter(prefix="/api/org/projects/{pid}/design")
GROUPS = ("living", "service", "circulation", "private", "outdoor", "other")
# The style belongs to an export. Keep it out of approved briefs, saved
# studies and revision tokens, including requests from older clients.
SheetStyle = Literal["classic", "presentation", "technique"]
StackStyle = Literal[SheetStyle, "both"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Brief(Input):
    text: str = Field(min_length=1, max_length=4000)
    lang: Literal["fr", "en"] = "fr"


class Room(Input):
    name: str = Field(min_length=1, max_length=64)
    area: Decimal = Field(gt=0, le=10000, decimal_places=2, max_digits=7)
    count: int = Field(strict=True, ge=1, le=30)
    group: Literal["living", "private", "service", "circulation", "outdoor", "other"]

    @field_validator("name")
    @classmethod
    def valid_label(cls, value):
        if not value.isprintable():
            raise ValueError("Invalid name")
        return value


class DraftRoom(Room):
    area: Decimal | None = Field(None, gt=0, le=10000, decimal_places=2, max_digits=7)


class DraftDimensions(Input):
    width: float | None = Field(None, gt=0, le=1000)
    depth: float | None = Field(None, gt=0, le=1000)
    wall: float | None = Field(None, gt=0, le=1)
    partition: float | None = Field(None, gt=0, le=1)
    min_door: float | None = Field(None, gt=0, le=3)


class Answer(Brief):
    reply: str = Field(min_length=1, max_length=500)
    rooms: list[DraftRoom] | None = Field(None, max_length=30)
    envelope: DraftDimensions | None = None


class Edit(Brief):
    rooms: list[Room] = Field(min_length=1, max_length=30)


class Study(Input):
    engine: Literal["2.8"] | None = None
    balanced: bool = Field(False, strict=True)
    living_consent: str | None = Field(None, pattern="^[a-f0-9]{64}$")
    depth: Decimal | None = Field(None, gt=0, le=1000, decimal_places=3)
    wall: Decimal | None = Field(None, gt=0, le=1, decimal_places=3)
    partition: Decimal | None = Field(None, gt=0, le=1, decimal_places=3)
    min_door: Decimal | None = Field(None, gt=0, le=3, decimal_places=3)
    token: str | None = Field(None, pattern="^[a-f0-9]{64}$")
    variant: str | None = Field(None, pattern="^[a-f0-9]{16}$")
    confirmed: bool | None = Field(None, strict=True)
    text: str = Field(default="", max_length=4000)
    lang: Literal["fr", "en"] = "fr"
    rooms: list[Room] = Field(min_length=1, max_length=30)
    width: Decimal = Field(gt=0, le=1000, decimal_places=3, max_digits=7)
    layout: Literal["horizontal", "vertical"] = "horizontal"
    grouped: bool = Field(strict=True, default=True)
    studio: bool | None = Field(strict=True, default=None)
    accepted_area: Decimal | None = Field(default=None, gt=0, le=1000, decimal_places=2)

    @model_validator(mode="after")
    def check_count(self):
        if not self.engine and (self.balanced or any(getattr(self, field) is not None for field in
                                    ("depth", "wall", "partition", "min_door", "token", "variant", "confirmed", "living_consent"))
                                or self.width*100 % 1):
            raise ValueError("Choose the architecture engine for this study.")
        if self.engine and (self.studio is not None or self.accepted_area is not None):
            raise ValueError("Conflicting study versions")
        if sum(room.count for room in self.rooms) > 30:
            raise ValueError("30 rooms maximum")
        return self


def bands(cells, span):
    """Find the minimum total squared log aspect ratio over ordered strip partitions.

    Only the footprint and requested areas constrain this diagram. No guessed
    setbacks, walls, circulation, structural or regulatory assumptions.
    """
    best = [(0, [])]
    for end in range(1, len(cells) + 1):
        choices = []
        for start in range(end):
            strip = cells[start:end]
            height = sum(c["area"] for c in strip) / span
            cost = sum(log(c["area"] / (height * height)) ** 2 for c in strip)
            prev, cuts = best[start]
            choices.append((prev + cost, cuts + [end]))
        best.append(min(choices))
    return best[-1][1]


def _living_challenge(study, scope):
    """Separate opt-in, bound to one owner, project, mode and exact brief.

    Only returned following a failed direct search. Never store the challenge
    with an archived drawing or reuse its value as the drawing approval.
    """
    payload = study.model_dump(mode="json", exclude_none=True,
                               exclude={"token", "variant", "confirmed", "living_consent"})
    data = architecture_engine.digest(["smk:living-trial:v1", scope, payload])
    return hmac.new(org.JWT_SECRET_ORG.encode(), data.encode(), sha256).hexdigest()


def evaluate(study, *, scope=None):
    if study.engine != "2.8":
        raise HTTPException(422, "Version 2.8 requise" if study.lang == "fr" else "Version 2.8 required")
    env = {k: getattr(study, k) for k in ("width", "depth", "wall", "partition")}
    env["min_door"] = study.min_door or Decimal("0.8")
    try:
        consent = study.living_consent
        if consent and (not scope or not hmac.compare_digest(consent, _living_challenge(study, scope))):
            raise HTTPException(409, "Accord invalide pour cette étude. Relancez le contrôle." if study.lang == "fr"
                                else "Permission does not match this study. Check again.")
        report, plans = architecture_engine.evaluate(
            study.text, [r.model_dump() for r in study.rooms], env, study.lang,
            balanced=study.balanced, allow_living=bool(consent))
        if scope and report.get("requires_living_consent") and not plans:
            report["living_consent"] = _living_challenge(study, scope)
        return report, plans
    except brief_dialogue.Unclear as exc:
        raise HTTPException(422, str(exc)) from exc


def diagram(study, *, commit=False, scope=None):
    """Derive the geometry server-side for every preview, save and export."""
    if study.engine:
        fr = study.lang == "fr"
        if not study.confirmed or not study.variant or not study.token:
            raise HTTPException(422, "Validez la variante avant de dessiner." if fr else "Approve an option before drawing.")
        report, plans = evaluate(study, scope=scope)
        if report["feasible"] and report["token"] == study.token:
            for candidate in plans:
                if candidate["id"] == study.variant:
                    return candidate
        raise HTTPException(409, "Étude modifiée. Vérifiez la faisabilité et validez à nouveau." if fr else
                            "Study changed. Check feasibility and approve again.")
    rooms = [r.model_dump() for r in study.rooms]
    envelope = brief_interpreter.envelope(study.text)
    if study.studio or (study.studio is None and studio_plan.eligible(rooms, envelope)):
        fr = study.lang == "fr"
        if float(study.width) != envelope.get("width"):
            raise HTTPException(422, "Vérifiez la largeur de l’enveloppe et relancez l’analyse." if fr
                                else "Check the envelope width and analyse the brief again.")
        if not studio_plan.supported_orientation(study.text):
            raise HTTPException(422, "Cette variante prévoit une entrée au nord, un séjour au sud et une cuisine ouverte."
                                if fr else "This layout requires a north entrance, south lounge and open kitchen.")
        try:
            plan = studio_plan.generate(rooms, envelope, study.lang)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if (commit and plan["area"] != plan["requested_area"]
                and study.accepted_area != Decimal(str(plan["area"]))):
            raise HTTPException(422, "Validez la surface utile proposée avant d’enregistrer ou d’exporter." if fr
                                else "Accept the proposed net area before saving or exporting.")
        return plan
    return zoning(study)


def zoning(study):
    ordered = sorted(study.rooms, key=lambda r: GROUPS.index(r.group)) if study.grouped else study.rooms
    cells = []
    for row in ordered:
        for i in range(row.count):
            name = row.name + (" " + str(i + 1) if row.count > 1 else "")
            cells.append(dict(name=name, area=float(row.area), group=row.group, number=len(cells) + 1))
    total = sum(r.area * r.count for r in study.rooms)
    w, h = float(study.width), float(total / study.width)
    vertical = study.layout == "vertical"
    span = h if vertical else w
    start, offset = 0, 0.0
    for end in bands(cells, span):
        strip = cells[start:end]
        thickness = sum(c["area"] for c in strip) / span
        pos = 0.0
        for cell in strip:
            length = cell["area"] / thickness
            if min(length, thickness) < 0.01 or max(w, h) > 10000:
                raise HTTPException(422, "Vérifiez la largeur et les surfaces du programme." if study.lang == "fr"
                                    else "Check the width and room areas.")
            bounds = (offset, pos, thickness, length) if vertical else (pos, offset, length, thickness)
            cell.update(zip(("x", "y", "w", "h"), (round(n, 8) for n in bounds)))
            pos += length
        start, offset = end, offset + thickness
    outdoor = sum(r.area * r.count for r in study.rooms if r.group == "outdoor")
    return dict(width=w, depth=round(h, 8), area=float(total), outdoor=float(outdoor), cells=cells)


async def access(pid, user):
    project = await org.get_project(pid, user)
    return project, {"project_id": pid, "owner_id": user["id"]}


@router.post("/analyse")
async def analyse(pid: str, body: Brief, user=Depends(director)):
    await access(pid, user)
    try:
        result = await run_in_threadpool(architecture_brief.interpret, body.text, body.lang)
    except brief_dialogue.Unclear as exc:
        raise HTTPException(422, str(exc)) from exc
    result["dialogue"] = brief_dialogue.describe(body.text, result, body.lang)
    if studio_plan.eligible(result["rooms"], result.get("envelope", {})):
        result["studio"] = True
    return result


@router.post("/dialogue")
async def dialogue(pid: str, body: Answer, user=Depends(director)):
    await access(pid, user)
    rows = None if body.rooms is None else [
        dict(r.model_dump(), area=float(r.area) if r.area is not None else None) for r in body.rooms]
    try:
        return await run_in_threadpool(brief_dialogue.answer, body.text, body.reply, body.lang,
                                       rows=rows, envelope=body.envelope.model_dump() if body.envelope else None)
    except brief_dialogue.Unclear as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/edit")
async def propose_edit(pid: str, body: Edit, user=Depends(director)):
    await access(pid, user)
    edit = architecture_brief.parse_edit(body.text)
    if not edit or edit["action"] != "set_area":
        raise HTTPException(422, "Précisez une surface, par exemple « Passe le séjour à 20 m² »." if body.lang == "fr"
                            else "Specify an area, for example “Set the living room to 20 m²”.")
    name = studio_plan.folded(edit["name"])
    matches = [i for i, room in enumerate(body.rooms) if studio_plan.folded(room.name) == name]
    if len(matches) != 1 or body.rooms[matches[0]].count != 1:
        raise HTTPException(422, "Utilisez le nom exact d’une pièce unique." if body.lang == "fr" else
                            "Use the exact name of a single room.")
    return dict(index=matches[0], name=body.rooms[matches[0]].name, area=edit["area"])


@router.post("/feasibility")
async def feasibility(pid: str, body: Study, user=Depends(director)):
    _, scope = await access(pid, user)
    report, plans = await run_in_threadpool(evaluate, body, scope=scope)
    if report.get("feasible"):
        # Review each option before drawing. Never reveal outlines until consent.
        from comfort import review
        for row, plan in zip(report["variants"], plans, strict=True):
            if row["id"] != plan["id"]:
                raise HTTPException(409, "Variantes incohérentes / Inconsistent variants")
            row["usage"] = await run_in_threadpool(review, plan, body.lang)
    return report


@router.post("/preview")
async def preview(pid: str, body: Study, user=Depends(director)):
    _, scope = await access(pid, user)
    plan = await run_in_threadpool(diagram, body, scope=scope)
    return await run_in_threadpool(display_plan, plan, body.lang)


@router.get("/history")
async def history(pid: str, user=Depends(director)):
    _, scope = await access(pid, user)
    rows = org.db.design_studies.find(scope, {"_id": 0, "id": 1, "created": 1, "area": 1, "layout": 1, "count": 1, "revision": 1})
    return {"items": await rows.sort("created", -1).limit(100).to_list(100)}


@router.get("/history/{key}")
async def restore_study(pid: str, key: str, user=Depends(director)):
    _, scope = await access(pid, user)
    item = await org.db.design_studies.find_one({**scope, "id": key}, {"_id": 0, "study": 1, "plan": 1})
    if not item:
        raise HTTPException(404, "Étude introuvable")
    study, plan = item["study"], item["plan"]
    lang = study.get("lang", "fr")
    if plan.get("kind") in ("levels", "dxf"):
        if key != study_id(scope, study, plan):
            raise HTTPException(409, "Intégrité de l’étude / Study integrity")
        if plan["kind"] == "levels":
            item["plan"] = await run_in_threadpool(display_stack, plan, lang)
        else:
            from base64 import b64encode
            data = await run_in_threadpool(cad_review.write, plan)
            item["drawing"] = b64encode(data).decode("ascii")
            plan.update(units="mm", source_id=sha256(data).hexdigest())
            for cell in plan["cells"]:
                cell.update(original_area=cell["area"], original_name=cell["name"])
    elif plan.get("kind") in ("architecture", "studio"):
        item["plan"] = await run_in_threadpool(display_plan, plan, lang)
    return item


@router.post("/save")
async def save(pid: str, body: Study, user=Depends(director)):
    project, scope = await access(pid, user)
    if project.get("status") == "archive":
        raise HTTPException(409, "Projet archivé")
    plan = await run_in_threadpool(diagram, body, commit=True, scope=scope)
    study = body.model_dump(mode="json", exclude_none=True, exclude={"accepted_area", "studio", "token", "confirmed", "living_consent"})
    if plan.get("kind") == "studio":
        study["studio"] = True
    elif body.studio is False:
        study["studio"] = False
    # Treat 10, 10.0 and 10.00 as the same area or width on retries.
    study["width"] = plan["width"]
    for room in study["rooms"]:
        room["area"] = float(room["area"])
    return await store_study(scope, study, plan)


def study_id(scope, study, plan):
    return sha256(json.dumps([scope, study, plan], sort_keys=True).encode()).hexdigest()


async def store_study(scope, study, plan):
    key = study_id(scope, study, plan)
    doc = dict(_id=key, id=key, **scope, created=datetime.now(timezone.utc).isoformat(),
               study=study, plan=plan, area=plan["area"], count=plan["count"] if plan.get("kind") == "levels" else len(plan["cells"]), layout=study["layout"])
    if "revision" in plan:
        doc["revision"] = plan["revision"]["number"]
    try:
        await org.db.design_studies.update_one({"_id": key}, {"$setOnInsert": doc}, upsert=True)
    except DuplicateKeyError:
        if not await org.db.design_studies.find_one({**scope, "_id": key}, {"_id": 1}):
            raise
    return {"id": key}


@router.post("/export/{fmt}")
async def export(pid: str, fmt: Literal["pdf", "dxf", "png", "ifc"], body: Study,
                 user=Depends(director), sheet_style: SheetStyle = "classic"):
    project, scope = await access(pid, user)
    plan = await run_in_threadpool(diagram, body, commit=True, scope=scope)
    return await render_plan(plan, project, fmt, body.lang, sheet_style)


def _attachment(data, filename, fmt):
    return Response(data, media_type={"pdf": "application/pdf", "dxf": "application/dxf", "png": "image/png"}[fmt],
                    headers={"Content-Disposition": f'attachment; filename="{filename}.{fmt}"',
                             "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


async def _checked_file(renderer, model, lang, *args):
    try:
        return await run_in_threadpool(renderer, model, lang, *args)
    except ValueError as exc:
        if getattr(exc, "tickets", None):
            raise HTTPException(422, detail=dict(message=exc.issues[0]["message"], tickets=exc.tickets)) from exc
        raise HTTPException(422, "Échec du contrôle du fichier. Export bloqué." if lang == "fr" else
                            "File validation failed. Export blocked.") from exc


async def render_plan(plan, project, fmt, lang, sheet_style="classic"):
    kind = plan.get("kind")
    if fmt == "ifc":
        if sheet_style != "classic":
            raise HTTPException(422, "Le choix de planche ne s’applique pas à l’IFC." if lang == "fr" else
                                "Sheet styles do not apply to IFC.")
        if kind != "architecture":
            raise HTTPException(422, "Esquisse requise." if lang == "fr" else "Architectural sketch required.")
        return await spatial_export([plan], lang)
    filename = {"architecture": "SMK-ESQUISSE-2D", "studio": "SMK-STUDIO-2D"}.get(kind, "SMK-ETUDE-2D")
    if plan.get("level"):
        filename += "-N" + str(plan["level"]["index"])
    if sheet_style != "classic":
        if kind not in ("architecture", "studio"):
            raise HTTPException(422, "Planche indisponible." if lang == "fr" else "Sheet unavailable.")
        import plan_sheets
        data = await _checked_file(plan_sheets.export, plan, lang, sheet_style, fmt)
        filename += "-" + sheet_style
    elif kind == "architecture":
        import architecture_files
        renderer = {"png": architecture_files.png, "dxf": architecture_files.dxf, "pdf": architecture_files.pdf}[fmt]
        data = await _checked_file(renderer, plan, lang)
    elif fmt == "png":
        raise HTTPException(422, "PNG disponible en V2.8." if lang == "fr" else "PNG requires 2.8.")
    else:
        renderer = concept_files.pdf if fmt == "pdf" else concept_files.dxf
        data = await run_in_threadpool(renderer, plan, project["name"], lang)
    return _attachment(data, filename, fmt)


class Revision(Input):
    # No browser coordinates. An answer must match an actual unresolved
    # choice on the saved drawing. It is replayed before approval and export.
    answers: dict[Annotated[str, Field(pattern=r"^(room|giver|delta|garden)_[0-7]$")],
                  Annotated[str, Field(strict=True, min_length=1, max_length=12)]] = Field(default_factory=dict, max_length=12)
    release_protections: bool = Field(default=False, strict=True)
    protected_minima: dict[Annotated[int, Field(ge=1, le=30)],
                           Annotated[float, Field(strict=True, gt=0, le=10000)]] = Field(default_factory=dict, max_length=30)
    protect_initial: bool = Field(default=False, strict=True)
    source_id: str = Field(pattern="^[a-f0-9]{64}$")
    instruction: str = Field(min_length=1, max_length=240)
    locked_rooms: list[Annotated[int, Field(strict=True, gt=0, le=30)]] = Field(max_length=30)
    lock_envelope: bool = Field(strict=True)
    lang: Literal["fr", "en"] = "fr"

    @field_validator("locked_rooms")
    @classmethod
    def ordered_locks(cls, value):
        return sorted(set(value))


class RevisionChoice(Revision):
    accept_tradeoffs: bool = Field(default=False, strict=True)
    variant: str = Field(pattern="^[a-f0-9]{16}$")
    token: str = Field(pattern="^[a-f0-9]{64}$")
    confirmed: bool = Field(strict=True)


class Reprint(Input):
    confirmed: bool = Field(strict=True)
    lang: Literal["fr", "en"] = "fr"


async def original(pid, key, user, lang):
    """Require an immutable architecture study owned by this project and user."""
    project, scope = await access(pid, user)
    item = await org.db.design_studies.find_one({**scope, "id": key}, {"_id": 0, "study": 1, "plan": 1})
    if not item:
        raise HTTPException(404, "Étude introuvable" if lang == "fr" else "Study not found")
    study, plan = item["study"], item["plan"]
    if plan.get("kind") != "architecture" or key != study_id(scope, study, plan):
        raise HTTPException(409, "Étude incompatible ou modifiée." if lang == "fr" else "Incompatible or changed study.")
    # Recover the verified root of legacy 2.8 revisions in memory. Never
    # accept progressively changed intermediate targets as the original brief.
    if plan.get("revision") and not plan["revision"].get("original_targets"):
        node = plan
        visited = {key}
        while node.get("revision") and not node["revision"].get("original_targets"):
            parent = node["revision"].get("parent_id")
            if not isinstance(parent, str) or parent in visited or len(visited) > 100:
                raise HTTPException(409, "Historique incomplet." if lang == "fr" else "Incomplete history.")
            visited.add(parent)
            doc = await org.db.design_studies.find_one({**scope, "id": parent}, {"_id": 0, "study": 1, "plan": 1})
            if not doc or study_id(scope, doc["study"], doc["plan"]) != parent:
                raise HTTPException(409, "Version d’origine indisponible." if lang == "fr" else "Source unavailable.")
            node = doc["plan"]
        plan["revision"]["original_targets"] = (node.get("revision", {}).get("original_targets")
                or [dict(number=c["number"], requested=c["requested"]) for c in node["cells"]])
    return project, scope, study, plan


def revision_candidates(study, source, body):
    options = body.model_dump(exclude={"variant", "token", "confirmed", "accept_tradeoffs"})
    return plan_revision.revise(source, body.source_id, study["text"], options)


def chosen_revision(study, source, body):
    if not body.confirmed:
        raise HTTPException(422, "Confirmez la modification." if body.lang == "fr" else "Confirm the change.")
    report, choices = revision_candidates(study, source, body)
    if report["feasible"] and report["token"] == body.token:
        for plan in choices:
            if plan["id"] == body.variant:
                if plan["revision"]["tradeoffs"] and not body.accept_tradeoffs:
                    raise HTTPException(422, "Confirmez les écarts au programme initial." if body.lang == "fr" else
                                        "Confirm deviations from the original brief.")
                return plan
    raise HTTPException(409, "Choix périmé ou incompatible. Relancez la vérification." if body.lang == "fr" else
                        "Outdated or invalid choice. Check the change again.")


@router.post("/revision/propose")
async def propose_revision(pid: str, body: Revision, user=Depends(director)):
    _, _, study, source = await original(pid, body.source_id, user, body.lang)
    report, _ = await run_in_threadpool(revision_candidates, study, source, body)
    return report


@router.post("/revision/preview")
async def preview_revision(pid: str, body: RevisionChoice, user=Depends(director)):
    _, _, study, source = await original(pid, body.source_id, user, body.lang)
    plan = await run_in_threadpool(chosen_revision, study, source, body)
    return await run_in_threadpool(display_plan, plan, body.lang)


@router.post("/revision/save")
async def save_revision(pid: str, body: RevisionChoice, user=Depends(director)):
    project, scope, study, source = await original(pid, body.source_id, user, body.lang)
    if project.get("status") == "archive":
        raise HTTPException(409, "Projet archivé" if body.lang == "fr" else "Archived project")
    plan = await run_in_threadpool(chosen_revision, study, source, body)
    rooms = [dict(name=c["name"], area=c["requested"], group=c["group"], count=1) for c in plan["cells"]]
    return await store_study(scope, dict(study, rooms=rooms, lang=body.lang, variant=plan["id"]), plan)


@router.post("/revision/export/{fmt}")
async def export_revision(pid: str, fmt: Literal["pdf", "dxf", "png", "ifc"], body: RevisionChoice,
                          user=Depends(director), sheet_style: SheetStyle = "classic"):
    project, _, study, source = await original(pid, body.source_id, user, body.lang)
    plan = await run_in_threadpool(chosen_revision, study, source, body)
    return await render_plan(plan, project, fmt, body.lang, sheet_style)


@router.post("/history/{key}/export/{fmt}")
async def reprint(pid: str, key: str, fmt: Literal["pdf", "dxf", "png", "ifc"], body: Reprint,
                  user=Depends(director), sheet_style: SheetStyle = "classic"):
    project, _, study, plan = await original(pid, key, user, body.lang)
    if not body.confirmed:
        raise HTTPException(422, "Confirmez cet export." if body.lang == "fr" else "Confirm this export.")
    try:
        await run_in_threadpool(plan_revision.validated, plan, study["text"], body.lang)
    except ValueError as exc:
        raise HTTPException(409, "Le contrôle de cette version a échoué." if body.lang == "fr" else
                            "This version failed validation.") from exc
    return await render_plan(plan, project, fmt, body.lang, sheet_style)


async def spatial_export(floors, lang):
    from spatial_ifc import export
    try:
        data = await run_in_threadpool(export, floors, lang)
    except ValueError as exc:
        raise HTTPException(422, "Volumes non vérifiés." if lang == "fr" else "Unverified volumes.") from exc
    return Response(data, media_type="application/x-step", headers={
        "Content-Disposition": 'attachment; filename="SMK-ETUDE.ifc"', "Cache-Control": "private, no-store"})


class StackMove(Input):
    index: int = Field(strict=True, ge=0, le=2)
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,24}$")
    offset_mm: int = Field(strict=True, ge=-1000, le=1000)


class SiteBrief(Input):
    # Integer mm and exact room counts. Omitted values remain unknown.
    width: int | None = Field(default=None, strict=True, gt=0, le=1000000)
    depth: int | None = Field(default=None, strict=True, gt=0, le=1000000)
    north: int | None = Field(default=None, strict=True, ge=0, le=1000000)
    south: int | None = Field(default=None, strict=True, ge=0, le=1000000)
    east: int | None = Field(default=None, strict=True, ge=0, le=1000000)
    west: int | None = Field(default=None, strict=True, ge=0, le=1000000)
    party: list[Literal["north","south","west","east"]] | None = Field(default=None, max_length=4)
    street: Literal["north","south","east","west"] | None = None
    kitchen: Literal["open","closed"] | None = None
    parking: int | None = Field(default=None, strict=True, ge=0, le=20)
    living: int | None = Field(default=None, strict=True, ge=0, le=36)
    office: int | None = Field(default=None, strict=True, ge=0, le=36)
    bedroom: int | None = Field(default=None, strict=True, ge=0, le=36)
    dressing: int | None = Field(default=None, strict=True, ge=0, le=36)
    wc: int | None = Field(default=None, strict=True, ge=0, le=36)

    @field_validator("party")
    @classmethod
    def party_sides(cls, value):
        if value and len(value) != len(set(value)):
            raise ValueError("Repeated party wall")
        return sorted(value) if value else value


class StackBrief(Brief):
    site: SiteBrief | None = None
    compact: bool = Field(default=False, strict=True)
    optimize: bool = Field(default=False, strict=True)
    studio: bool = Field(default=False, strict=True)
    hinges: dict[Annotated[str, Field(pattern=r"^N[0-2]-P[0-9]{2}$")],
                 Literal["left","right"]] = Field(default_factory=dict, max_length=48)
    moves: list[StackMove] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def check_options(self):
        if self.hinges and not self.studio:
            raise ValueError("Hinge overrides require Studio")
        if sum((self.compact, self.optimize, self.studio)) > 1:
            raise ValueError("Select one distribution")
        if (len({(m.index,m.id) for m in self.moves}) != len(self.moves)
                or any(not m.offset_mm or (m.id == "hall" and m.index) for m in self.moves)):
            raise ValueError("One nonzero adjustment per element")
        return self


class StackChoice(StackBrief):
    token: str = Field(pattern="^[a-f0-9]{64}$")
    confirmed: bool = Field(strict=True)


class StackExport(StackChoice):
    index: int = Field(strict=True, ge=0, le=2)


async def stack(pid, user, body):
    _, scope = await access(pid, user)
    kw = dict(token=body.token, confirmed=body.confirmed) if isinstance(body, StackChoice) else {}
    try:
        return await run_in_threadpool(level_review.review, scope, body.text, body.lang,
                                       compact=body.compact, optimize=body.optimize, studio=body.studio, hinges=body.hinges,
                                       moves=[m.model_dump() for m in body.moves],
                                       site=body.site.model_dump(exclude_none=True) if body.site else None, **kw)
    except ValueError as exc:
        raise HTTPException(422, "Vérifier les niveaux et l’escalier." if body.lang == "fr"
                            else "Check storeys and staircase.") from exc


@router.post("/levels/compare")
async def compare_modes(pid: str, body: Brief, user=Depends(director)):
    await access(pid, user)
    try:
        return await run_in_threadpool(level_review.compare_modes, body.text, body.lang)
    except ValueError as exc:
        raise HTTPException(422, "Vérifiez le programme. / Check the brief.") from exc


@router.post("/levels/review")
async def review_stack(pid: str, body: StackBrief, user=Depends(director)):
    return await stack(pid, user, body)


@router.post("/levels/preview")
async def preview_stack(pid: str, body: StackChoice, user=Depends(director)):
    plan = await stack(pid, user, body)
    return await run_in_threadpool(display_stack, plan, body.lang)


@router.post("/levels/export/{fmt}")
async def export_stack(pid: str, fmt: Literal["dxf", "pdf", "png", "ifc", "zip"], body: StackExport,
                       user=Depends(director), sheet_style: StackStyle = "classic"):
    floors = (await stack(pid, user, body))["floors"]
    return await render_stack(floors, body, fmt, sheet_style)


async def render_stack(floors, body, fmt, sheet_style):
    if body.index >= len(floors):
        raise HTTPException(422, "Niveau inconnu." if body.lang == "fr" else "Unknown storey.")
    if fmt == "zip":
        if sheet_style != "classic":
            raise HTTPException(422, "Le ZIP comprend les deux vues. / Both styles are included.")
        import level_exchange
        data = await _checked_file(level_exchange.exchange, floors, body.lang)
        return Response(data, media_type="application/zip",headers={
            "Content-Disposition": 'attachment; filename="SMK-ECHANGE.zip"',
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
    if sheet_style == "both":
        if fmt != "pdf":
            raise HTTPException(422, "Le dossier complet requiert le PDF." if body.lang == "fr" else
                                "The complete set requires PDF.")
        import plan_sheets
        data = await _checked_file(plan_sheets.dossier, floors, body.lang)
        return _attachment(data, "SMK-NIVEAUX-presentation-technique", fmt)
    if fmt == "ifc" and sheet_style == "classic":
        return await spatial_export(floors, body.lang)
    return await render_plan(floors[body.index], {}, fmt, body.lang, sheet_style)


class CadChange(Input):
    number: int = Field(strict=True, ge=1, le=80)
    name: str | None = Field(None, min_length=1, max_length=64)
    edge: Literal["east", "north"] | None = None
    offset_mm: int | None = Field(None, strict=True, ge=-3000, le=3000)

    @model_validator(mode="after")
    def check_change(self):
        if (self.edge is None) != (self.offset_mm is None) or not (self.name or self.edge):
            raise ValueError("Supply a label or a signed offset with its matching edge.")
        return self


class CadSource(Input):
    dimension_rooms: bool = Field(False, strict=True)
    lang: Literal["fr","en"] = "fr"
    file_b64: str = Field(min_length=4, max_length=2796204)
    changes: list[CadChange] = Field(default_factory=list, max_length=80)
    locked_rooms: list[Annotated[int, Field(strict=True, ge=1, le=80)]] = Field(default_factory=list, max_length=80)


class CadCopy(CadSource):
    token: str = Field(pattern="^[a-f0-9]{64}$")
    confirmed: bool = Field(strict=True)


async def _cad(pid, request, user, *, export=False, snapshot=False):
    project, scope = await access(pid, user)
    if snapshot and project.get("status") == "archive":
        raise HTTPException(409, "Projet archivé / Archived project")
    data = bytearray()
    async for fragment in request.stream():
        if len(data)+len(fragment) > 2820000:
            raise HTTPException(413, "DXF 2 MiB max.")
        data.extend(fragment)
    try:
        source = (CadCopy if export else CadSource).model_validate_json(data)
    except ValueError as exc:
        # Never mirror an uploaded drawing into a validation response.
        raise HTTPException(422, "Vérifier le fichier et les changements. / Check file and edits.") from exc
    result = await run_in_threadpool(cad_review.review, scope, source, export=export, snapshot=snapshot)
    if snapshot:
        # Only retain the vetted 2D projection, never the upload, handles, metadata
        # or original file. Reconstruct a clean copy for every subsequent edit.
        plan = {k: result[k] for k in ("cells", "geometry", "bounds", "extras") if k in result}
        plan.update(kind="dxf", area=round(sum(c["area"] for c in plan["cells"]), 6))
        study = dict(layout="dxf", lang=source.lang, locked_rooms=sorted(source.locked_rooms))
        return await store_study(scope, study, json.loads(json.dumps(plan, allow_nan=False)))
    return result


def _drawing(payload, name):
    return Response(payload, media_type="application/dxf", headers={
        "Content-Disposition": f'attachment; filename="SMK-{name}.dxf"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/cad/example")
async def cad_sample(pid: str, lang: Literal["fr","en"] = "fr", user=Depends(director)):
    await access(pid, user)
    return _drawing(await run_in_threadpool(cad_review.example, lang), "EXEMPLE")


@router.post("/cad/review")
async def cad_measure(pid: str, request: Request, user=Depends(director)):
    return await _cad(pid, request, user)


@router.post("/cad/export")
async def cad_copy(pid: str, request: Request, user=Depends(director)):
    return _drawing(await _cad(pid, request, user, export=True), "COPIE")


@router.post("/cad/save")
async def save_drawing(pid: str, request: Request, user=Depends(director)):
    return await _cad(pid, request, user, export=True, snapshot=True)


def _with_sheets(plan, lang, **workspace):
    import plan_sheets
    sheets = plan_sheets.previews(plan, lang)
    if sheets:
        workspace["sheets"] = sheets
    return dict(plan, workspace=workspace) if workspace else plan


def display_plan(plan, lang):
    """Transient analysis only. Never change the digest of a stored drawing."""
    if plan.get("kind") == "studio":
        return _with_sheets(plan, lang)
    if plan.get("kind") != "architecture":
        return plan
    from comfort import review
    from bim_geometry import scene
    try:
        building = scene([plan], lang)
    except ValueError:
        building = None
    return _with_sheets(plan, lang, comfort=review(plan, lang), scene=building)


def display_stack(result, lang):
    from comfort import review
    from bim_geometry import scene
    import audit_openings
    floors = result["floors"]
    access = audit_openings.review(floors)
    studio = floors[0]["level"].get("studio")==95
    try:
        building = scene(floors, lang)
        if studio:
            if not access["ok"]:
                raise ValueError("Invalid 2D openings")
            audit_openings.compare_scene(access,building["elements"])
    except ValueError:
        building = None
        if studio:
            result = dict(result, scene_issue=(
                "Vue 3D suspendue. Vérifiez les ouvertures et les niveaux avant de reprendre la maquette."
                if lang=="fr" else "3D preview withheld. Review openings and storeys before resuming the model."))
    if building is not None:
        # Mirror only the presentation overlay generated on the two A3 sheets.
        # Keep the approved geometry, revision token and persisted floors intact.
        from studio_accessories import meal_area
        ground = floors[0]
        dressed = meal_area(ground)
        building["meal"] = [{k: obj[k] for k in ("cell", "kind", "polygon")}
                            for obj in dressed["objects"][len(ground["objects"]):]
                            if obj["kind"] in ("dining_table", "dining_chair")]
    from level_edits import handles, metrics
    import site_review
    if studio and "studio" not in result:
        import studio86
        result = dict(result, studio=studio86.assess(floors, lang))
    return dict(result, scene=building, metrics=metrics(floors),
                access=access, services=site_review.services(floors),
                floors=[_with_sheets(f, lang, comfort=review(f, lang),
                                     handles=handles(f, lang, floors=floors)) for f in floors])


SectionInput = dict[Literal["slab","target","ceiling","flight","landing"],
                    Annotated[str, Field(pattern="^[0-9]{0,5}$")]]


class StackSave(StackChoice):
    section: SectionInput = Field(default_factory=dict)


class SectionSave(Input):
    confirmed: Literal[True]
    section: SectionInput


@router.post("/levels/history/{key}/save")
async def store_section(pid: str, key: str, body: SectionSave, user=Depends(director)):
    project, scope = await access(pid, user)
    if project.get("status") == "archive":
        raise HTTPException(409, "Projet archivé / Archived project")
    item = await org.db.design_studies.find_one({**scope, "id":key, "layout":"levels"},
                                               {"_id":0, "study":1, "plan":1})
    if not item:
        raise HTTPException(404, "Étude introuvable / Study not found")
    if key != study_id(scope, item["study"], item["plan"]):
        raise HTTPException(409, "Intégrité de l’étude / Study integrity")
    return await store_study(scope, dict(item["study"], section=body.section), item["plan"])


@router.post("/levels/save")
async def save_stack(pid: str, body: StackSave, user=Depends(director)):
    project, scope = await access(pid, user)
    if project.get("status") == "archive":
        raise HTTPException(409, "Projet archivé / Archived project")
    result = await stack(pid, user, body)
    floors = result["floors"]
    area = round(sum(c["area_mm2"] for f in floors for c in f["cells"] if c["role"] != "stairs") / 1e6, 2)
    plan = dict(kind="levels", floors=floors, area=area, count=sum(len(f["cells"])-1 for f in floors))
    study = dict(layout="levels", text=body.text, lang=body.lang, section=body.section)
    if body.site:
        study["site"] = body.site.model_dump(exclude_none=True)
    if body.compact:
        study["compact"] = True
    if body.optimize:
        study["optimize"] = True
    if body.studio:
        study["studio"] = True
    if body.hinges:
        study["hinges"] = body.hinges
    if body.moves:
        study["moves"] = [m.model_dump() for m in body.moves]
    return await store_study(scope, study, json.loads(json.dumps(plan, allow_nan=False)))


class SavedFloor(Reprint):
    index: int = Field(strict=True, ge=0, le=2)


@router.post("/levels/history/{key}/export/{fmt}")
async def reprint_stack(pid: str, key: str, fmt: Literal["dxf", "pdf", "png", "ifc", "zip"],
                        body: SavedFloor, user=Depends(director), sheet_style: StackStyle = "classic"):
    floors = await saved_stack(pid, key, body, user)
    return await render_stack(floors, body, fmt, sheet_style)


async def saved_stack(pid, key, body, user):
    _, scope = await access(pid, user)
    item = await org.db.design_studies.find_one({**scope, "id": key, "layout": "levels"},
                                               {"_id": 0, "study": 1, "plan": 1})
    if not item:
        raise HTTPException(404, "Étude introuvable / Study not found")
    if not body.confirmed or study_id(scope, item["study"], item["plan"]) != key:
        raise HTTPException(409, "Vérifier cette version / Review this version")
    floors = item["plan"]["floors"]
    if body.index >= len(floors):
        raise HTTPException(422, "Niveau inconnu / Unknown storey")
    try:
        await run_in_threadpool(level_review.validate_stack, floors)
    except ValueError as exc:
        raise HTTPException(409, "Niveaux incompatibles / Incompatible levels") from exc
    return floors


@router.post("/levels/check")
@router.post("/levels/history/{key}/check")
async def check_exchange(pid: str, request: Request, key: str | None = None, user=Depends(director)):
    """Read the ZIP in memory and compare only against the approved project."""
    from starlette.formparsers import MultiPartParser, MultiPartException
    from starlette.datastructures import UploadFile
    from guide_routes import bounded
    import level_exchange
    await access(pid,user)
    limit=level_exchange.LIMIT
    buf = await bounded(request, "multipart/form-data", limit+65536)

    async def stream():
        yield buf
        yield b""

    try:
        form=await MultiPartParser(request.headers,stream(),max_files=1,max_fields=1).parse()
        try:
            choice, item = form.get("choice"),form.get("file")
            if not isinstance(choice,str) or len(choice)>32768 or not isinstance(item,UploadFile):
                raise ValueError
            body=(SavedFloor if key is not None else StackExport).model_validate_json(choice)
            raw=await item.read(limit+1)
            if len(raw)>limit:
                raise HTTPException(413,"ZIP trop volumineux. / ZIP too large.")
        finally:
            await form.close()
    except (ValueError,MultiPartException) as exc:
        raise HTTPException(422,"Étude et ZIP requis. / Study and ZIP required.") from exc
    floors = (await saved_stack(pid,key,body,user) if key is not None else
              (await stack(pid,user,body))["floors"])
    if body.index>=len(floors):
        raise HTTPException(422, "Niveau inconnu. / Unknown storey.")
    return await _checked_file(level_exchange.exchange,floors,body.lang,raw)
