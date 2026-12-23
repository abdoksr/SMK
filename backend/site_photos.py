"""Photo evidence stays in the meeting's atomic revision, never on public storage."""
import base64
import binascii
import hashlib
from io import BytesIO
from typing import Annotated, Literal
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from PIL import Image, ImageDraw, ImageOps

Coordinate = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Mark(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["box", "circle", "line"]
    x: Coordinate
    y: Coordinate
    x2: Coordinate
    y2: Coordinate


class Photo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(max_length=160)
    caption: str = Field("", max_length=250)
    marks: list[Mark] = Field(default_factory=list, max_length=30)
    image: str = Field("", max_length=850000)
    digest: str = Field("", max_length=64)


def normalize(payload):
    try:
        raw = base64.b64decode(payload, validate=True)
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
            if max(source.size) > 4096 or source.width * source.height > 6_000_000 or getattr(source, "is_animated", False):
                raise ValueError
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((1500, 1500))
            image.info.clear()
            for quality in (86, 74, 60, 45):
                buf = BytesIO()
                image.save(buf, "JPEG", quality=quality)
                if buf.tell() <= 600_000:
                    return buf.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, binascii.Error):
        pass
    raise HTTPException(422, "Photo invalide ou trop volumineuse")


def prepare(photos, previous, targets):
    known = {p["digest"]: p["image"] for p in previous}
    result = []
    for item in photos:
        if item.target not in targets:
            raise HTTPException(422, "Observation introuvable")
        data = item.model_dump()
        if item.image:
            blob = normalize(item.image)
            data.update(image=base64.b64encode(blob).decode(), digest=hashlib.sha256(blob).hexdigest())
        elif item.digest in known:
            data["image"] = known[item.digest]
        else:
            raise HTTPException(422, "Photo inconnue pour cette visite")
        result.append(data)
    return result


def annotated(photo):
    raw = base64.b64decode(photo["image"], validate=True)
    if hashlib.sha256(raw).hexdigest() != photo["digest"]:
        raise HTTPException(409, "Empreinte photo incorrecte")
    with Image.open(BytesIO(raw)) as image:
        draw = ImageDraw.Draw(image)
        width = max(2, round(max(image.size) * .006))
        for mark in photo["marks"]:
            x, y = mark["x"] * (image.width-1), mark["y"] * (image.height-1)
            u, v = mark["x2"] * (image.width-1), mark["y2"] * (image.height-1)
            bounds = (min(x, u), min(y, v), max(x, u), max(y, v))
            if mark["kind"] == "line":
                draw.line((x, y, u, v), fill="#ed3232", width=width)
            else:
                shape = draw.rectangle if mark["kind"] == "box" else draw.ellipse
                shape(bounds, outline="#ed3232", width=width)
        buf = BytesIO()
        image.save(buf, "JPEG", quality=90)
        buf.seek(0)
        return buf, image.width, image.height
