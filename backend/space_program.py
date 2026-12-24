"""SMK concept studies. A dimensional block study never edits the BIM or project fields."""
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from math import log
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

import brief_interpreter
import concept_files
import org_routes as org
from studio_ops import director

router = APIRouter(prefix="/api/org/projects/{pid}/design")
GROUPS = ("living", "service", "circulation", "private", "outdoor", "other")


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


class Study(Input):
    text: str = Field(default="", max_length=4000)
    lang: Literal["fr", "en"] = "fr"
    rooms: list[Room] = Field(min_length=1, max_length=30)
    width: Decimal = Field(gt=0, le=1000, decimal_places=2, max_digits=6)
    layout: Literal["horizontal", "vertical"] = "horizontal"
    grouped: bool = Field(strict=True, default=True)

    @model_validator(mode="after")
    def check_count(self):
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


def diagram(study):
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
    return await run_in_threadpool(brief_interpreter.analyse, body.text, body.lang)


@router.post("/preview")
async def preview(pid: str, body: Study, user=Depends(director)):
    await access(pid, user)
    return diagram(body)


@router.get("/history")
async def history(pid: str, user=Depends(director)):
    _, scope = await access(pid, user)
    rows = org.db.design_studies.find(scope, {"_id": 0, "id": 1, "created": 1, "area": 1, "layout": 1, "count": 1})
    return {"items": await rows.sort("created", -1).limit(100).to_list(100)}


@router.get("/history/{key}")
async def restore_study(pid: str, key: str, user=Depends(director)):
    _, scope = await access(pid, user)
    item = await org.db.design_studies.find_one({**scope, "id": key}, {"_id": 0, "study": 1, "plan": 1})
    if not item:
        raise HTTPException(404, "Étude introuvable")
    return item


@router.post("/save")
async def save(pid: str, body: Study, user=Depends(director)):
    project, scope = await access(pid, user)
    if project.get("status") == "archive":
        raise HTTPException(409, "Projet archivé")
    plan = diagram(body)
    study = body.model_dump(mode="json")
    # Treat 10, 10.0 and 10.00 as the same area or width on retries.
    study["width"] = plan["width"]
    for room in study["rooms"]:
        room["area"] = float(room["area"])
    key = sha256(json.dumps([scope, study, plan], sort_keys=True).encode()).hexdigest()
    doc = dict(_id=key, id=key, **scope, created=datetime.now(timezone.utc).isoformat(),
               study=study, plan=plan, area=plan["area"], count=len(plan["cells"]), layout=body.layout)
    try:
        await org.db.design_studies.update_one({"_id": key}, {"$setOnInsert": doc}, upsert=True)
    except DuplicateKeyError:
        if not await org.db.design_studies.find_one({**scope, "_id": key}, {"_id": 1}):
            raise
    return {"id": key}


@router.post("/export/{fmt}")
async def export(pid: str, fmt: Literal["pdf", "dxf"], body: Study, user=Depends(director)):
    project, _ = await access(pid, user)
    plan = diagram(body)
    renderer = concept_files.pdf if fmt == "pdf" else concept_files.dxf
    data = await run_in_threadpool(renderer, plan, project["name"], body.lang)
    return Response(data, media_type="application/pdf" if fmt == "pdf" else "application/dxf",
                    headers={"Content-Disposition": f'attachment; filename="SMK-ETUDE-2D.{fmt}"',
                             "Cache-Control": "private, no-store"})
