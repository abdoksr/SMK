"""Project-scoped, ephemeral studies. Never accept drawing coordinates from the client."""
import hmac
import json
from threading import BoundedSemaphore
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from guide_service import signature
import stair_design
import stair_sheet

_gate = BoundedSemaphore(1)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    width: int = Field(ge=800, le=20000)
    depth: int = Field(ge=800, le=20000)
    height: int = Field(ge=2000, le=6000)
    flight: int = Field(ge=800, le=2000)
    going: int = Field(ge=220, le=400)
    gap: int = Field(ge=50, le=2000)
    slab: int = Field(ge=60, le=600)
    guard: int = Field(ge=600, le=1500)
    clearance: int = Field(ge=1500, le=3500)
    elevation: int = Field(default=0, ge=-10000, le=60000)
    risers: int | None = Field(default=None, ge=10, le=42)
    landing: int | None = Field(default=None, ge=800, le=4000)
    opening_width: int | None = Field(default=None, ge=500, le=20000)
    opening_depth: int | None = Field(default=None, ge=500, le=20000)
    mode: Literal["standard", "balanced"] = "standard"
    turn: Literal["left", "right"] = "right"
    lang: Literal["fr", "en"] = "fr"

    @model_validator(mode="after")
    def paired(self):
        if (self.opening_width is None) != (self.opening_depth is None):
            raise ValueError("Both dimensions of the opening are needed")
        return self


class Choice(Request):
    kind: Literal["straight", "l", "u", "winder", "spiral"]
    confirmed: bool
    token: str = Field(pattern="^[a-f0-9]{64}$")


def _study(body, secret, scope):
    spec = body.model_dump(include=set(Request.model_fields))
    options = stair_design.compare(spec)
    # Bind acceptance to the inputs, source project and actual geometry. If
    # calculation results change while a sheet is open it must be reviewed again.
    raw = json.dumps([spec, options], sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    return spec, options, signature(secret, scope, "stair.sheet.v1", raw).hex()


def review(body, secret, scope):
    if not _gate.acquire(timeout=5):
        raise HTTPException(503, "Calcul occupé. Réessayez. / Busy, try again.")
    try:
        spec, options, token = _study(body, secret, scope)
        rows = []
        for option in options:
            row = {k: v for k, v in option.items() if k not in ("steps", "exit")}
            if option["ok"]:
                row.update(svg=stair_sheet.svg(spec, option), scale=stair_sheet.layout(spec, option)["plan"][2])
            rows.append(row)
        x, y, right, top = stair_sheet.VIEWS["plan"]
        return dict(options=rows, token=token, plan_view=[x, 297-top, right-x, top-y])
    finally:
        _gate.release()


def export(body, secret, scope, fmt):
    if not _gate.acquire(timeout=5):
        raise HTTPException(503, "Calcul occupé. Réessayez. / Busy, try again.")
    try:
        spec, options, token = _study(body, secret, scope)
        if not body.confirmed or not hmac.compare_digest(token, body.token):
            raise HTTPException(409, "Relancez et confirmez l’étude. / Review and confirm the study again.")
        selected = next((row for row in options if row["kind"] == body.kind and row["ok"]), None)
        if not selected:
            raise HTTPException(422, "Cette forme ne peut pas être tracée. / This stair cannot be drawn.")
        return {"pdf": stair_sheet.pdf, "dxf": stair_sheet.dxf}[fmt](spec, selected)
    finally:
        _gate.release()
