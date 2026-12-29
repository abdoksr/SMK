"""Project-bound evidence, consent and exports. No PDF or plan cache."""
from base64 import urlsafe_b64encode
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from threading import BoundedSemaphore
from typing import Literal
import zlib

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated
from fastapi import HTTPException

import guide
import guide_rules
import regulation_catalog
import regulation_checks
import regulation_local
from regulation_zoning import Zoning
from archicad_reference import drawing_reference

PDF_LIMIT = 8*1024**2
JSON_LIMIT = 768*1024
WORKER_OUTPUT_LIMIT = 2_500_000
_gate = BoundedSemaphore(1)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Reply(Input):
    key: str = Field(min_length=1, max_length=30)
    value: str = Field(min_length=1, max_length=500)


class Evidence(Input):
    receipt: str = Field(min_length=1, max_length=600000)


ShortLabel = Annotated[str, StringConstraints(max_length=140)]
Metres = Annotated[float, Field(strict=True, gt=0, le=1000, allow_inf_nan=False)]
Measurement = Literal["court_width", "court_depth", "max_height", "road_width", "front_setback", "back_setback", "left_setback", "right_setback"]


class ParcelContext(Input):
    city: ShortLabel = ""
    zone: ShortLabel = ""
    lot: ShortLabel = ""
    phase: ShortLabel = ""
    usage: Literal["", "R+2", "R+2 C", "R+3", "R+3 C"] = ""
    note: ShortLabel = ""
    reference: ShortLabel = ""



ClauseToken = Annotated[str, StringConstraints(min_length=1, max_length=6000)]


class LinkClause(Input):
    zoning: Zoning | None = None
    plot: ParcelContext
    proof: ClauseToken
    edition: str = Field(min_length=3, max_length=120)
    target: str = Field(min_length=1, max_length=32)
    readback: str = Field(min_length=1, max_length=10)
    checked: bool = Field(strict=True)


class Territory(ParcelContext):
    # Project measurements/targets. None deliberately means not documented.
    slab_mm: int | None = Field(default=None, strict=True, ge=180, le=350)
    finish_mm: int | None = Field(default=None, strict=True, ge=0, le=400)
    min_clear_mm: int | None = Field(default=None, strict=True, ge=2000, le=5000)
    ground_rise_mm: int | None = Field(default=None, strict=True, ge=0, le=5000)
    zoning: Zoning | None = None
    local_rules: list[ClauseToken] = Field(default_factory=list, max_length=12)
    source_ids: list[Annotated[str, StringConstraints(pattern=r"^(0[1-9]|[12][0-9]|3[0-6])$")]] = Field(
        default_factory=list, max_length=36)
    max_coverage_pct: Annotated[float, Field(strict=True, gt=0, le=100, allow_inf_nan=False)] | None = None
    confirmed: bool = Field(default=False, strict=True)
    measurements: dict[Measurement, Metres] = Field(default_factory=dict)


class Beam(Input):
    level: int = Field(strict=True,ge=1,le=4)
    x: int = Field(strict=True,ge=0,le=100000)
    y: int = Field(strict=True,ge=0,le=100000)
    right: int = Field(strict=True,gt=0,le=100000)
    top: int = Field(strict=True,gt=0,le=100000)
    drop: int = Field(strict=True,ge=180,le=1500)


class Review(Input):
    beams: list[Beam] = Field(default_factory=list,max_length=16)
    stair_kind: Literal["u", "l"] = "u"
    territory: Territory | None = None
    text: str = Field(max_length=4000, default="")
    answers: list[Reply] = Field(default_factory=list, max_length=16)
    document: Evidence | None = None
    impact: Evidence | None = None
    adjustments: dict[Literal["site", "court", "side", "rooms", "street", "reception", "kitchen", "privacy", "garage",
                              "lock_side", "lock_court", "lock_rooms", "lock_stair", "rear", "salon_m2"],
                      Annotated[str, StringConstraints(min_length=1, max_length=500)]] = Field(default_factory=dict, max_length=15)
    balanced: bool = Field(default=False, strict=True)
    lang: Literal["fr", "en"] = "fr"


class Revision(Review):
    index: int = Field(default=0, ge=0, le=2, strict=True)
    change: str = Field(min_length=1, max_length=500)


class Choice(Review):
    building_views: bool = Field(default=False, strict=True)
    # A graphic view of the same approved study, never a solver input.
    sheet_style: Literal["classic","presentation","technique"] = "classic"
    token: str = Field(pattern="^[a-f0-9]{64}$")
    confirmed: bool = Field(strict=True)
    index: int = Field(ge=0, le=2, strict=True)
    floor: int = Field(default=0, ge=0, le=4, strict=True)


def worker(data, page=None, box=None):
    if not data.startswith(b"%PDF-") or len(data) > PDF_LIMIT:
        raise HTTPException(422, "PDF invalide ou trop volumineux. / Invalid or oversized PDF.")
    args = [sys.executable, "-B", str(Path(__file__).with_name("guide_worker.py"))]
    if page is not None:
        args.extend([str(page), json.dumps(box, allow_nan=False)])
    return _worker(args, data, 110 if page is None else 18)


def _worker(args, data, timeout, *, max_output=WORKER_OUTPUT_LIMIT):
    if not _gate.acquire(timeout=4):
        raise HTTPException(503, "Lecture occupée. Réessayez. / Reader busy.")
    try:
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=dict(PATH=os.defpath, LANG="C.UTF-8", OPENBLAS_NUM_THREADS="1",
                                       OMP_THREAD_LIMIT="1", PYTHONNOUSERSITE="1"),
                              start_new_session=True) as child:
            try:
                output, _ = child.communicate(data, timeout=timeout)
            except subprocess.TimeoutExpired as err:
                if os.name == "posix":
                    os.killpg(child.pid, signal.SIGKILL)
                else:
                    child.kill()
                child.communicate()
                raise HTTPException(422, "Lecture trop longue. Isolez les pages utiles. / Reader timed out.") from err
            if child.returncode == 2:
                raise HTTPException(422, output[:400].decode(errors="replace"))
            if child.returncode or not output or len(output) > max_output:
                raise HTTPException(422, "Échec de lecture PDF. Vérifiez le fichier. / PDF read failure.")
            return output
    finally:
        _gate.release()


def signature(secret, scope, purpose, payload):
    context = json.dumps([purpose, scope], sort_keys=True).encode()
    return hmac.digest(secret.encode(), b"smk.guide.v1\0"+context+b"\0"+payload, "sha256")


def cipher(secret, scope, purpose="document"):
    return Fernet(urlsafe_b64encode(signature(secret, scope, purpose, b"")))


def link_clause(body, secret, scope):
    return regulation_local.bind(body, cipher(secret,scope,"local-excerpt"), cipher(secret,scope,"local-rule"))


def read_regulation(data, start, count, ocr_lang, secret=None, scope=None):
    # Share the existing gate with the other PDF and geometry jobs.
    if not _gate.acquire(timeout=4):
        raise HTTPException(503, "Lecture occupée. Réessayez. / Reader busy.")
    try:
        batch = regulation_catalog.inspect_pdf(data, start, count, ocr_lang)
        if secret and scope:
            regulation_local.decorate(batch,cipher(secret,scope,"local-excerpt"), pdf=data)
        return batch
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        _gate.release()


def document(data, secret, scope):
    content = worker(data)
    receipt = cipher(secret, scope).encrypt(zlib.compress(content))
    if len(receipt) > 600000:
        raise HTTPException(413, "Trop de lignes. Isolez la tranche. / Too many rows.")
    result = json.loads(content)
    return dict(document=dict(receipt=receipt.decode()), pages=result["pages"], lots=len(result["lots"]),
                rules=guide_rules.public(result["rules"], "fr"), warnings=result["warnings"])


def sheet(data, scale, action, confirmed):
    """Pass the PDF only through stdin. The reader reanalyses it on each export."""
    if not data.startswith(b"%PDF-") or len(data) > PDF_LIMIT:
        raise HTTPException(422, "Choisissez un PDF lisible de 8 Mio maximum.")
    # Only short numeric arguments reach the child, where the supported scales
    # are checked without importing PDFium into the web process.
    if scale != "auto" and not (len(scale) <= 3 and scale.isascii() and scale.isdigit()):
        raise HTTPException(422, "Sélectionnez une échelle proposée ou la détection automatique.")
    if action == "pdf" and not confirmed:
        raise HTTPException(422, "Confirmez l’échelle et les cotes proposées avant de télécharger le plan.")
    args = [sys.executable, "-B", str(Path(__file__).with_name("sheet_worker.py")),
            scale, action, "1" if confirmed else "0"]
    return _worker(args, data, 35, max_output=WORKER_OUTPUT_LIMIT if action == "review" else 12 << 20)


def impact(data, secret, scope):
    # Use a distinct key for regulatory evidence and surveyed site evidence.
    if (not data.startswith((b"%PDF-", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))
            or len(data) > PDF_LIMIT):
        raise HTTPException(422, "Plan PDF, PNG ou JPEG requis. / PDF, PNG or JPEG plan required.")
    args = [sys.executable, "-B", str(Path(__file__).with_name("impact_worker.py"))]
    raw = _worker(args, data, 40)
    result = json.loads(raw)
    receipt = cipher(secret, scope, "impact").encrypt(zlib.compress(raw))
    if len(receipt) > 600000:
        raise HTTPException(413, "Plan trop complexe. / Site plan too complex.")
    return dict(impact=dict(receipt=receipt.decode()), **result)


def _evidence(item, secret, scope, purpose):
    if item:
        try:
            compressed = cipher(secret, scope, purpose).decrypt(item.receipt.encode(), ttl=3600)
            obj = zlib.decompressobj()
            raw = obj.decompress(compressed, 2500001)
            if len(raw) > 2500000 or obj.unconsumed_tail or not obj.eof:
                raise InvalidToken
            return json.loads(raw)
        except (InvalidToken, zlib.error, ValueError) as err:
            raise HTTPException(409, "Lecture expirée ou invalide. Réimportez le document. / Upload again.") from err


def evidence(body, secret, scope):
    return _evidence(body.document, secret, scope, "document")


def impact_evidence(body, secret, scope):
    return _evidence(body.impact, secret, scope, "impact")


def evaluate(body, secret, scope):
    doc = evidence(body, secret, scope)
    survey = impact_evidence(body, secret, scope)
    if not body.text and doc is None:
        raise HTTPException(422, "Ajoutez une phrase ou un PDF. / Add a brief or PDF.")
    data = body.model_dump(include=set(Review.model_fields))
    territory = data.get("territory") or {}
    local = regulation_local.resolve(territory.get("local_rules",[]),territory,
                                     cipher(secret,scope,"local-rule")) if territory.get("local_rules") else []
    try:
        result, plans = guide.Conversation(body.text, data["answers"], doc, body.lang, body.balanced,
                                           impact=survey, adjustments=body.adjustments, stair_kind=body.stair_kind,
                                           ground_rise_mm=territory.get("ground_rise_mm")).run()
    except guide.InvalidReply as error:
        raise HTTPException(422, str(error)) from error
    except (ValueError, ArithmeticError) as error:
        raise HTTPException(422, "Programme non vérifiable. Revoyez les cotes. / Cannot verify dimensions.") from error
    if body.beams or (body.stair_kind == "l" and territory.get("slab_mm")):
        if body.stair_kind != "l":
            raise HTTPException(422, "Poutres réservées à l’étude en L. / Select the L stair first.")
        from corner_stair import coordinate
        try:
            for choice, stack in zip(result["choices"], plans, strict=True):
                if territory.get("slab_mm"):
                    for plan in stack:
                        plan["level"]["stairs"]["slab_mm"] = territory["slab_mm"]
                choice["coordination"] = coordinate(stack, body.lang, data["beams"])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    elif body.stair_kind == "u":
        data.pop("beams")
        data.pop("stair_kind")
    if plans or body.territory or (doc and not result.get("question")):
        review = regulation_checks.assess(territory, result, plans, doc, survey, body.lang, local_rules=local)
        result["regulation"] = review
        if plans and any(x.get("blocking") for x in review["checks"]):
            result["warnings"].append(
                "Une contradiction avec les pièces confirmées suspend le tracé. Vérifiez le dossier et les cotes."
                if body.lang == "fr" else
                "Drawing paused due to conflicting confirmed evidence. Review the file and measurements.")
            result.update(choices=[], floors=[], alternatives=0, token=None, ready=False)
            return result, []
    if plans:
        import section_height
        try:
            section_height.bind(result, plans, territory.get("ground_rise_mm"), body.balanced)
        except ValueError as error:
            raise HTTPException(422, "Coupe et limite de hauteur à revoir. / Check section and limit.") from error
        import clearance_study
        if not clearance_study.attach(result, plans, territory, body.lang):
            return result, []
        import household_review
        household_review.attach(result["choices"], plans)
        views = [[{k: p.get(k) for k in ("cells", "geometry", "openings", "objects", "level", "width",
                                          "depth", "plot_mm", "parcel", "court_mm", "height_mm", "elevation_mm", "quality", "height_check", "clearance")} for p in stack]
                 for stack in plans]
        payload = json.dumps([data, views, result["regulation"], regulation_catalog.REVISION], sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
        result["token"] = signature(secret, scope, "review", sha256(payload).digest()).hex()
    return result, plans


def revise(body, secret, scope):
    if not _gate.acquire(timeout=5):
        raise HTTPException(503, "Calcul occupé. Réessayez. / Busy, try again.")
    try:
        doc, survey = evidence(body, secret, scope), impact_evidence(body, secret, scope)
        try:
            from guide_revision import SPECIAL
            baseline = None
            if SPECIAL.search(guide.norm(body.change)):
                original = Review(**body.model_dump(exclude={"change","index"}))
                original_report, previous = evaluate(original, secret, scope)
                if body.index < len(previous) and any(f.get("court_mm") for f in previous[body.index]):
                    baseline = guide.edits.snapshot(previous[body.index])
                    baseline["reception"] = original_report["choices"][body.index].get("residential",{}).get("reception")
            adjustments, answers = guide.revision(body.text, [a.model_dump() for a in body.answers],
                                                   body.adjustments, body.change, doc, body.lang,
                                                   body.balanced, impact=survey, baseline=baseline)
            updated = Review(**body.model_dump(exclude={"index", "change", "answers", "adjustments"}),
                             answers=answers, adjustments=adjustments)
        except (guide.InvalidReply, ValueError) as error:
            raise HTTPException(422, str(error)[:400]) from error
        result, _ = evaluate(updated, secret, scope)
        return dict(report=result, answers=[a.model_dump() for a in updated.answers],
                    adjustments=updated.adjustments)
    finally:
        _gate.release()


def _stair_seed(plan):
    stair = (plan.get("level") or {}).get("stairs")
    if not stair:
        return None
    if stair.get("kind") == "l":
        return {k:v for k,v in stair.items() if k not in ("steps","opening_polygon","exit","arrival_label")}
    route = plan["geometry"].get("stair_route")
    if not stair.get("up") or not route or len(route[0]) < 3:
        return stair
    a, b, c = route[0][:3]
    cross = (b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0])
    return dict(stair, turn="right" if cross < 0 else "left")


def serve(body, secret, scope, fmt, raw=None):
    import guide_files
    if not _gate.acquire(timeout=5):
        raise HTTPException(503, "Calcul occupé. Réessayez. / Busy, try again.")
    try:
        result, plans = evaluate(body, secret, scope)
        if fmt == "review":
            return result
        if not body.confirmed or not hmac.compare_digest(result["token"] or "", body.token):
            raise HTTPException(409, "Relancez et confirmez l’analyse. / Review and confirm again.")
        if body.index >= len(plans) or body.floor >= len(plans[body.index]):
            raise HTTPException(422, "Variante ou niveau absent. / Invalid option or level.")
        stack = plans[body.index]
        style = body.sheet_style
        alternate = style != "classic"
        if alternate:
            import studio_sheets
            if not all(studio_sheets.supports(p) for p in stack):
                if fmt != "preview":
                    raise HTTPException(422,"Utilisez la planche classique pour cette géométrie. / Use the classic sheet for this geometry.")
                style = "classic"
        if fmt in ("building","check"):
            if body.stair_kind != "l" or not stack[0].get("stair_review"):
                raise HTTPException(422, "Une étude en L est requise. / An L study is required.")
            import building_exchange
            try:
                if fmt == "check":
                    return building_exchange.check(stack,body.lang,raw,studio=alternate)
                return building_exchange.package(stack,body.lang,studio=alternate,views=body.building_views)
            except ValueError as exc:
                raise HTTPException(422, "Échange non vérifiable. / Invalid exchange.") from exc
        if fmt == "preview":
            section = (guide_files.section_svg(stack, body.lang) if len(stack) in (4,5) and
                       all(p.get("level", {}).get("section") for p in stack) else None)
            if body.stair_kind == "l":
                import vertical_section
                section = vertical_section.svg(stack,body.lang)
            view = {}
            if body.stair_kind == "l":
                import building_views
                if building_views.supports(stack):
                    try:
                        view["building_svg"] = building_views.svg(stack,body.lang)
                    except ValueError as error:
                        raise HTTPException(422,"Façade ou coupe à revoir. / Check elevation or section.") from error
            if alternate:
                view["sheet_style"] = style
                if style == "classic":
                    view["sheet_warning"] = ("Cette géométrie utilise la planche classique." if body.lang=="fr" else
                                             "The classic sheet is used for this geometry.")
            def render(p):
                if style=="classic":
                    return guide_files.svg(p,body.lang)
                return studio_sheets.svg(p,body.lang,style)
            return dict(floors=[dict(guide.floor_summary(p), svg=render(p), cad=drawing_reference(p),
                                    stairs=_stair_seed(p)) for p in stack],
                        warnings=result["warnings"], section_svg=section, **view)
        if alternate:
            import studio_cad
            try:
                return {"pdf": studio_sheets.pdf,"dxf": studio_cad.dxf}[fmt](stack[body.floor],body.lang,style)
            except ValueError as exc:
                raise HTTPException(422,"Planche non vérifiable. / Unverified sheet.") from exc
        return {"pdf": guide_files.pdf, "dxf": guide_files.dxf}[fmt](stack[body.floor], body.lang)
    finally:
        _gate.release()
