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


@router.post("/sheet/{action}")
async def sheet(pid: str, request: Request, action: Literal["review", "pdf", "checklist"],
                scale: str = "auto", confirmed: bool = False, user=Depends(director)):
    await access(pid, user)
    data = await bounded(request, "application/pdf", service.PDF_LIMIT)
    result = await run_in_threadpool(service.sheet, data, scale, action, confirmed)
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    if action == "review":
        return Response(result, media_type="application/json", headers=headers)
    filename = "SMK-Planche-cotee.pdf" if action == "pdf" else "SMK-Fiche-controle.pdf"
    headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return Response(result, media_type="application/pdf", headers=headers)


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


async def _stairs(pid, request, user, fmt):
    import stair_service
    _, scope = await access(pid, user)
    data = await bounded(request, "application/json", 4096)
    model = stair_service.Request if fmt is None else stair_service.Choice
    try:
        body = model.model_validate_json(data)
    except ValueError as exc:
        raise HTTPException(422, "Vérifiez les cotes en mm et les deux dimensions de trémie. / Check mm units and both opening dimensions.") from exc
    if fmt is None:
        result = await run_in_threadpool(stair_service.review, body, JWT_SECRET_ORG, scope)
        from fastapi.responses import JSONResponse
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    blob = await run_in_threadpool(stair_service.export, body, JWT_SECRET_ORG, scope, fmt)
    return Response(blob, media_type="application/pdf" if fmt == "pdf" else "application/dxf",
                    headers={"Content-Disposition": f'attachment; filename="SMK-escalier-{body.kind}.{fmt}"',
                             "Cache-Control": "no-store"})


@router.post("/stairs/review")
async def stair_review(pid: str, request: Request, user=Depends(director)):
    return await _stairs(pid, request, user, None)


@router.post("/stairs/export/{fmt}")
async def stair_export(pid: str, fmt: Literal["pdf", "dxf"], request: Request, user=Depends(director)):
    return await _stairs(pid, request, user, fmt)


@router.post("/building/export")
async def building_export(pid: str, request: Request, user=Depends(director)):
    data = await dispatch(pid,request,user,"building")
    return Response(data,media_type="application/zip",headers={
        "Content-Disposition": 'attachment; filename="SMK-Maison-L.zip"', "Cache-Control": "no-store"})


@router.post("/building/check")
async def building_check(pid: str, request: Request, user=Depends(director)):
    from starlette.formparsers import MultiPartParser, MultiPartException
    from starlette.datastructures import UploadFile
    _, scope = await access(pid,user)
    limit = 4 << 20
    data = await bounded(request,"multipart/form-data",service.JSON_LIMIT+limit+8192)

    async def stream():
        yield data
        yield b""

    try:
        form = await MultiPartParser(request.headers,stream(),max_files=1,max_fields=1).parse()
        try:
            choice, item = form.get("choice"), form.get("file")
            if not isinstance(choice,str) or len(choice.encode())>service.JSON_LIMIT or not isinstance(item,UploadFile):
                raise ValueError
            body = service.Choice.model_validate_json(choice)
            raw = await item.read(limit+1)
            if len(raw)>limit:
                raise HTTPException(413, "ZIP trop volumineux. / ZIP too large.")
        finally:
            await form.close()
    except (ValueError, MultiPartException) as exc:
        raise HTTPException(422,"Variante et ZIP requis. / Choice and ZIP required.") from exc
    return await run_in_threadpool(service.serve,body,JWT_SECRET_ORG,scope,"check",raw)
