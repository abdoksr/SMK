"""Ephemeral architectural study, subject to existing Organisation privileges."""
from math import isfinite
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool
from org_routes import JWT_SECRET_ORG
from space_program import access
from studio_ops import director
import guide_service as service
import regulation_catalog
import regulation_reader
import regulation_zoning

router = APIRouter(prefix="/api/org/projects/{pid}/design/guide")


async def bounded(request, media_type, limit):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() not in ((media_type,) if isinstance(media_type, str) else media_type):
        raise HTTPException(415, "Type de fichier inattendu. / Unexpected media type.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk) > limit:
            raise HTTPException(413, "Taille limite dépassée. / Upload too large.")
        data.extend(chunk)
    return bytes(data)


@router.get("/regulations")
async def regulations(pid: str, user=Depends(director)):
    await access(pid, user)
    return dict(items=regulation_catalog.items(), revision=regulation_catalog.REVISION,
                plans=list(regulation_zoning.PLANS.values()))


@router.post("/regulations/read")
async def read_regulation(pid: str, request: Request, start: int = 1, count: int = 3,
                          ocr_lang: Literal["fra", "ara", "fra+ara", "ara+fra"] = "fra+ara",
                          user=Depends(director)):
    _, scope = await access(pid, user)
    raw = await bounded(request, "application/pdf", regulation_reader.PDF_LIMIT)
    return await run_in_threadpool(service.read_regulation, raw, start, count, ocr_lang, JWT_SECRET_ORG, scope)


@router.post("/regulations/link")
async def link_clause(pid: str, request: Request, user=Depends(director)):
    _, scope = await access(pid,user)
    data = await bounded(request, "application/json", 16384)
    try:
        payload = service.LinkClause.model_validate_json(data)
    except ValueError as exc:
        raise HTTPException(422, "Référence incomplète. / Incomplete reference.") from exc
    return service.link_clause(payload,JWT_SECRET_ORG,scope)


@router.post("/document")
async def document(pid: str, request: Request, user=Depends(director)):
    _, scope = await access(pid, user)
    data = await bounded(request, "application/pdf", service.PDF_LIMIT)
    return await run_in_threadpool(service.document, data, JWT_SECRET_ORG, scope)


@router.post("/impact")
async def impact(pid: str, request: Request, user=Depends(director)):
    _, scope = await access(pid, user)
    data = await bounded(request, ("application/pdf", "image/png", "image/jpeg"), service.PDF_LIMIT)
    return await run_in_threadpool(service.impact, data, JWT_SECRET_ORG, scope)


@router.post("/revise")
async def revise(pid: str, request: Request, user=Depends(director)):
    _, scope = await access(pid, user)
    data = await bounded(request, "application/json", service.JSON_LIMIT)
    try:
        payload = service.Revision.model_validate_json(data)
    except ValueError as err:
        raise HTTPException(422, "Révision invalide. / Invalid revision.") from err
    return await run_in_threadpool(service.revise, payload, JWT_SECRET_ORG, scope)


@router.post("/excerpt")
async def excerpt(pid: str, request: Request, page: int, box: str, user=Depends(director)):
    await access(pid, user)
    try:
        values = [float(x) for x in box.split(",")] if len(box) <= 128 else []
        if len(values) != 4 or not all(isfinite(x) and 0 <= x <= 1 for x in values):
            raise ValueError
    except ValueError as err:
        raise HTTPException(422, "Extrait incorrect. / Invalid crop.") from err
    data = await bounded(request, "application/pdf", service.PDF_LIMIT)
    return Response(await run_in_threadpool(service.worker, data, page, values), media_type="image/png")


async def dispatch(pid, request, user, fmt):
    _, scope = await access(pid, user)
    data = await bounded(request, "application/json", service.JSON_LIMIT)
    try:
        payload = (service.Review if fmt == "review" else service.Choice).model_validate_json(data)
    except ValueError as err:
        raise HTTPException(422, "Vérifiez la demande et les réponses. / Invalid brief or replies.") from err
    return await run_in_threadpool(service.serve, payload, JWT_SECRET_ORG, scope, fmt)


@router.post("/review")
async def review(pid: str, request: Request, user=Depends(director)):
    return await dispatch(pid, request, user, "review")


@router.post("/preview")
async def preview(pid: str, request: Request, user=Depends(director)):
    return await dispatch(pid, request, user, "preview")


@router.post("/export/{fmt}")
async def export(pid: str, request: Request, fmt: Literal["pdf", "dxf"], user=Depends(director)):
    data = await dispatch(pid, request, user, fmt)
    return Response(data, media_type="application/"+fmt,
                    headers={"Content-Disposition": f'attachment; filename="SMK-etude.{fmt}"'})
