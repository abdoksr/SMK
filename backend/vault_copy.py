"""Read-only encrypted archive export. Both portal sessions and fresh direction proof required."""
import asyncio
from datetime import date, datetime
import hashlib
import os
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import SecretStr, StrictBool

import account_security as accounts
import archive_cycle
import offsite
import org_routes as org
import studio_security
from studio_ops import director

router = APIRouter(prefix="/api/org/studio/archives")
HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
_export = asyncio.Lock()


class Confirmation(accounts.Proof):
    finance_token: SecretStr
    confirmed: StrictBool


def valid_day(value):
    try:
        return type(value) is str and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def timestamp(value):
    if type(value) is str:
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is not None:
                return parsed.isoformat()
        except ValueError:
            pass
    return None


@router.get("")
async def inventory(response: Response, user=Depends(director)):
    response.headers.update(HEADERS)
    items = []
    async for item in org.db[archive_cycle.DAYS].find(
            {"status": "verified"}, {"verified_at": 1, "bytes": 1}).sort("_id", -1):
        size = item.get("bytes")
        at = timestamp(item.get("verified_at"))
        if valid_day(item["_id"]) and type(size) is int and 0 < size <= archive_cycle.LIMIT and at:
            items.append(dict(day=item["_id"], bytes=size, verified_at=at))
    last = await org.db[offsite.JOBS].find_one({"status": "verified", "owner": user["id"]},
                                              {"verified_at": 1}, sort=[("verified_at", -1)])
    return {"items": items, "offsite": {"enabled": offsite.enabled(), "last": timestamp((last or {}).get("verified_at"))}}


async def require_admin(token):
    value = token.get_secret_value()
    denied = HTTPException(403, "Reconnectez-vous dans Finance avec le compte administrateur.")
    if not re.fullmatch(r"[a-zA-Z0-9._-]{20,4096}", value):
        raise denied
    # Independent ASGI scope prevents overwriting the Organisation session on the original request.
    other = Request({"type": "http", "method": "POST", "headers": [(b"authorization", b"Bearer " + value.encode())]})
    try:
        admin = await accounts.subject(org.finance_db, "finance", os.environ["JWT_SECRET"], other)
    except HTTPException:
        raise denied from None
    if admin["role"] != "admin" or admin["email"].strip().lower() != os.environ["ADMIN_EMAIL"].strip().lower():
        raise denied


@router.post("/{day}")
async def export(day: str, body: Confirmation, request: Request, user=Depends(director)):
    if not body.confirmed or not valid_day(day):
        raise HTTPException(422, "Vérifiez la date et confirmez le téléchargement.")
    await studio_security.throttle(org.db, user["email"], request, scope="vault")
    await require_admin(body.finance_token)
    owner = await accounts.subject(org.db, "org", org.JWT_SECRET_ORG, request)
    if not await accounts.password_matches(owner, body.current_password):
        raise HTTPException(403, "Confirmation refusée.")
    proof = accounts.factor(owner, "org", body.otp)
    marker = await org.db[archive_cycle.DAYS].find_one({"_id": day, "status": "verified"},
                                                       {"bytes": 1, "sha256": 1})
    if not marker:
        raise HTTPException(404, "Archive vérifiée introuvable.")
    if _export.locked():
        raise HTTPException(409, "Un export est en cours. Réessayez dans un instant.")
    async with _export:
        if proof:
            await accounts.persist(org.db, owner, "org", proof, rotate=False)
        try:
            # _read uses archive_cycle.download in an isolated 0700 directory. Only ciphertext leaves it.
            blob = await asyncio.to_thread(offsite._read, day)
            if len(blob) != marker["bytes"] or hashlib.sha256(blob).hexdigest() != marker["sha256"]:
                raise ValueError("Archive changed")
        except Exception:
            raise HTTPException(503, "Copie vérifiée indisponible.") from None
        # A long read cannot outlive either session.
        await require_admin(body.finance_token)
        current = await accounts.subject(org.db, "org", org.JWT_SECRET_ORG, request)
        director(current)
        if current["id"] != owner["id"] or current["password_hash"] != owner["password_hash"]:
            raise HTTPException(403, "Nouvelle confirmation requise.")
        return Response(blob, media_type="application/octet-stream", headers={
            **HEADERS, "Content-Disposition": f'attachment; filename="SMK-{day}.smkbackup"'})
