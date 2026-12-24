"""Self-service credentials shared by both portals without cross-portal grants.

Each credential mutation is a compare-and-swap on the user document. Session
epochs fence late logins even if session cleanup and login are concurrent.
"""
import base64
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import os
import re
import secrets
import time

import bcrypt
from bson import ObjectId
from cryptography.fernet import Fernet, InvalidToken as InvalidSeal
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, SecretStr
from starlette.concurrency import run_in_threadpool

import studio_security as security

PERIOD = 30
SETUP_SECONDS = 600
RETRY = "Compte modifié. Reconnectez-vous avant de réessayer."
BAD_FACTOR = "Code de vérification incorrect, expiré ou déjà utilisé."
BAD_RECOVERY = "Adresse ou code de récupération incorrect."
DUMMY = bcrypt.hashpw(secrets.token_bytes(32), bcrypt.gensalt())


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Payload):
    email: EmailStr
    password: SecretStr
    otp: SecretStr | None = None


class Proof(Payload):
    current_password: SecretStr
    otp: SecretStr | None = None


class Change(Proof):
    new_password: SecretStr


class Reset(Payload):
    email: EmailStr
    recovery_code: SecretStr
    new_password: SecretStr
    otp: SecretStr | None = None


def now():
    return datetime.now(timezone.utc)


def uid(user, portal):
    return user["id"] if portal == "org" else str(user["_id"])


def public(user, portal):
    return {"id": uid(user, portal), **{k: user[k] for k in ("email", "name", "role", "created_at") if k in user}}


def cipher():
    try:
        raw = os.environ["SMK_MFA_KEY"]
        if any(raw == os.getenv(k) for k in ("SMK_DRIVE_KEY", "SMK_BACKUP_KEY", "JWT_SECRET", "JWT_SECRET_ORG")):
            raise ValueError
        return Fernet(raw.encode())
    except (ValueError, KeyError):
        raise HTTPException(503, "Configuration de la double authentification indisponible.") from None


def enabled(user):
    # Corrupt encrypted data cannot silently turn off the password's second factor.
    return "mfa_secret" in user


def otp_key(user, portal, sealed):
    try:
        data = cipher().decrypt(sealed.encode())
        prefix = (portal + ":" + uid(user, portal) + ":").encode()
        if not data.startswith(prefix) or len(data) != len(prefix) + 20:
            raise InvalidSeal
        return data[len(prefix):]
    except (AttributeError, InvalidSeal):
        raise HTTPException(503, "Double authentification indisponible.") from None


def authenticator(key):
    return TOTP(key, 6, hashes.SHA1(), PERIOD)


def verify_otp(key, value, last):
    counter = int(time.time()) // PERIOD
    if re.fullmatch(r"[0-9]{6}", value):
        for step in (counter, counter - 1, counter + 1):
            if step > last:
                try:
                    authenticator(key).verify(value.encode(), step * PERIOD)
                    return step
                except InvalidToken:
                    pass
    raise HTTPException(403, BAD_FACTOR)


def fingerprint(user, portal, purpose, value):
    normalized = value.strip().replace("-", "").upper()
    if len(normalized) > 64 or not normalized.isascii():
        return ""
    return sha256(f"{portal}:{uid(user, portal)}:{purpose}:{normalized}".encode()).hexdigest()


def codes(user, portal, purpose):
    # 128 bits per code, independent of the TOTP seed and the session keys.
    raw = [secrets.token_hex(16).upper() for _ in range(8 if purpose == "mfa" else 4)]
    formatted = ["-".join(s[i:i + 8] for i in range(0, len(s), 8)) for s in raw]
    return formatted, [fingerprint(user, portal, purpose, s) for s in raw]


def factor(user, portal, otp):
    if not enabled(user):
        return {}
    value = otp.get_secret_value().strip() if otp else ""
    if len(value) > 6:
        digest = fingerprint(user, portal, "mfa", value)
        backups = user.get("mfa_backups", [])
        if digest and any(secrets.compare_digest(digest, item) for item in backups):
            return {"mfa_backups": [item for item in backups if item != digest]}
        raise HTTPException(403, BAD_FACTOR)
    key = otp_key(user, portal, user["mfa_secret"])
    return {"mfa_last": verify_otp(key, value, user.get("mfa_last", -1))}


async def password_matches(user, password):
    raw = password.get_secret_value().encode()
    if len(raw) > 72:
        return False
    try:
        digest = user["password_hash"].encode() if user else DUMMY
        return await run_in_threadpool(bcrypt.checkpw, raw, digest) and bool(user)
    except (ValueError, TypeError):
        return False


async def password_change(user, portal, password):
    raw = password.get_secret_value().encode()
    if not 12 <= len(raw) <= 72 or not raw.strip():
        raise HTTPException(422, "Le mot de passe doit contenir de 12 à 72 octets UTF-8.")
    if await password_matches(user, password):
        raise HTTPException(422, "Choisissez un mot de passe différent.")
    new_hash = await run_in_threadpool(bcrypt.hashpw, raw, bcrypt.gensalt())
    changes = {"password_hash": new_hash.decode(), "password_managed": True, "password_recovery": []}
    prefix = "FOUNDER" if portal == "org" else "ADMIN"
    if user["email"] == os.getenv(prefix + "_EMAIL", "").strip().lower():
        # This digest only checks bootstrap configuration. It can never authenticate a user.
        changes["bootstrap_guard"] = user.get("bootstrap_guard", user["password_hash"])
    return changes


async def persist(db, user, portal, changes, *, rotate=True, session=None, unset=()):
    # A simultaneous login must not consume the same TOTP, backup or reset twice.
    expected = {"_id": user["_id"], "disabled": {"$ne": True}, "email": user["email"],
                "password_hash": user["password_hash"], "security_revision": user.get("security_revision"),
                "auth_epoch": user.get("auth_epoch")}
    values = {**changes, "security_revision": secrets.token_hex(16)}
    if rotate:
        values["auth_epoch"] = secrets.token_hex(16)
    update = {"$set": values}
    if unset:
        update["$unset"] = {name: "" for name in unset}
    if not (await db.users.update_one(expected, update)).matched_count:
        raise HTTPException(409, RETRY)
    if not rotate:
        return
    owner = uid(user, portal)
    if session:
        await db.auth_sessions.update_one(session, {"$set": {"epoch": values["auth_epoch"]}})
    await db.auth_sessions.delete_many({"uid": owner, "epoch": {"$ne": values["auth_epoch"]}})
    await db.mfa_enrollments.delete_many({"_id": owner, "epoch": user.get("auth_epoch")})


async def login(db, portal, secret, data, request):
    email = data.email.lower().strip()
    await security.throttle(db, email, request)
    user = await db.users.find_one({"email": email})
    if not await password_matches(user, data.password):
        raise HTTPException(401, "Email ou mot de passe incorrect")
    security.role(user, portal, "GET")
    if enabled(user):
        if not data.otp or not data.otp.get_secret_value().strip():
            return {"mfa_required": True}
        await persist(db, user, portal, factor(user, portal, data.otp), rotate=False)
    value = await security.issue(db, uid(user, portal), portal, secret, epoch=user.get("auth_epoch"))
    return {"user": public(user, portal), "token" if portal == "org" else "access_token": value}


async def subject(db, portal, secret, request, *, personal=False):
    identity = await security.identity(db, request, portal, secret)
    key = {"id": identity} if portal == "org" else {"_id": ObjectId(identity)}
    user = await db.users.find_one(key)
    # A viewer may maintain their own credentials. The ordinary write boundary remains intact.
    security.role(user, portal, "GET" if personal else request.method)
    if user.get("auth_epoch") != request.state.epoch:
        raise HTTPException(401, "Session fermée")
    return user


def routes(portal, database, secret, prefix=""):
    """Mount the same private account actions on each portal's own database."""
    router = APIRouter(prefix=prefix, tags=["account"])

    async def personal(request: Request):
        return await subject(database(), portal, secret(), request, personal=True)

    async def prove(request, user, body):
        await security.throttle(database(), user["email"], request, scope="security")
        if not await password_matches(user, body.current_password):
            raise HTTPException(400, "Mot de passe actuel incorrect.")
        return factor(user, portal, body.otp)

    @router.get("/security")
    async def status(response: Response, user=Depends(personal)):
        response.headers["Cache-Control"] = "private, no-store"
        try:
            cipher()
            available = True
        except HTTPException:
            available = False
        return dict(mfa_available=available, mfa_enabled=enabled(user),
                    backup_codes_remaining=len(user.get("mfa_backups", [])),
                    recovery_codes_remaining=len(user.get("password_recovery", [])))

    @router.post("/security/mfa/setup")
    async def setup(body: Proof, request: Request, response: Response, user=Depends(personal)):
        response.headers["Cache-Control"] = "private, no-store"
        if enabled(user):
            raise HTTPException(409, "Double authentification déjà activée")
        await prove(request, user, body)
        owner = uid(user, portal)
        raw = secrets.token_bytes(20)
        sealed = cipher().encrypt((portal + ":" + owner + ":").encode() + raw).decode()
        pending = {"_id": owner, "session": request.state.session["_id"], "epoch": user.get("auth_epoch"),
                   "secret": sealed, "nonce": secrets.token_hex(16), "expires": now() + timedelta(seconds=SETUP_SECONDS)}
        await database().mfa_enrollments.replace_one({"_id": owner}, pending, upsert=True)
        uri = authenticator(raw).get_provisioning_uri(user["email"], issuer="SMK " + portal.title())
        return dict(secret=base64.b32encode(raw).decode(), uri=uri, expires_in=SETUP_SECONDS)

    @router.post("/security/mfa/confirm")
    async def confirm(body: Proof, request: Request, response: Response, user=Depends(personal)):
        response.headers["Cache-Control"] = "private, no-store"
        if enabled(user):
            raise HTTPException(409, "Double authentification déjà activée")
        await prove(request, user, body)
        db = database()
        key = {"_id": uid(user, portal), "session": request.state.session["_id"],
               "epoch": user.get("auth_epoch"), "expires": {"$gt": now()}}
        pending = await db.mfa_enrollments.find_one(key)
        if not pending:
            raise HTTPException(409, "Configuration expirée. Recommencez.")
        value = body.otp.get_secret_value().strip() if body.otp else ""
        step = verify_otp(otp_key(user, portal, pending["secret"]), value, -1)
        if not await db.mfa_enrollments.find_one_and_delete({**key, "nonce": pending["nonce"]}):
            raise HTTPException(409, RETRY)
        raw, hashes_ = codes(user, portal, "mfa")
        await persist(db, user, portal, {"mfa_secret": pending["secret"], "mfa_last": step,
                                       "mfa_backups": hashes_}, session=request.state.session)
        return {"backup_codes": raw}

    @router.post("/security/mfa/disable")
    async def disable(body: Proof, request: Request, user=Depends(personal)):
        if not enabled(user):
            raise HTTPException(409, "Double authentification inactive")
        await prove(request, user, body)
        await persist(database(), user, portal, {}, session=request.state.session,
                      unset=("mfa_secret", "mfa_last", "mfa_backups"))
        return {"ok": True}

    async def replace_codes(body, request, response, user, purpose):
        response.headers["Cache-Control"] = "private, no-store"
        changes = await prove(request, user, body)
        raw, hashed = codes(user, portal, purpose)
        changes["mfa_backups" if purpose == "mfa" else "password_recovery"] = hashed
        await persist(database(), user, portal, changes, session=request.state.session)
        return {"backup_codes" if purpose == "mfa" else "recovery_codes": raw}

    @router.post("/security/mfa/codes")
    async def backups(body: Proof, request: Request, response: Response, user=Depends(personal)):
        if not enabled(user):
            raise HTTPException(409, "Double authentification inactive")
        return await replace_codes(body, request, response, user, "mfa")

    @router.post("/security/recovery-codes")
    async def recovery(body: Proof, request: Request, response: Response, user=Depends(personal)):
        return await replace_codes(body, request, response, user, "password")

    @router.post("/security/password")
    async def change(body: Change, request: Request, user=Depends(personal)):
        changes = await prove(request, user, body)
        changes.update(await password_change(user, portal, body.new_password))
        await persist(database(), user, portal, changes, session=request.state.session)
        return {"ok": True}

    @router.post("/security/revoke")
    async def revoke(body: Proof, request: Request, user=Depends(personal)):
        changes = await prove(request, user, body)
        await persist(database(), user, portal, changes, session=request.state.session)
        return {"ok": True}

    @router.post("/reset-password")
    async def reset(body: Reset, request: Request):
        db = database()
        email = body.email.lower().strip()
        await security.throttle(db, email, request, scope="reset")
        user = await db.users.find_one({"email": email})
        if not user or user.get("disabled"):
            raise HTTPException(400, BAD_RECOVERY)
        digest = fingerprint(user, portal, "password", body.recovery_code.get_secret_value())
        if not digest or not any(secrets.compare_digest(digest, item) for item in user.get("password_recovery", [])):
            raise HTTPException(400, BAD_RECOVERY)
        security.role(user, portal, "GET")
        changes = factor(user, portal, body.otp)
        changes.update(await password_change(user, portal, body.new_password))
        await persist(db, user, portal, changes)
        return {"ok": True}

    return router
