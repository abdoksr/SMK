"""Portal separation, short-lived revocable sessions and login throttling."""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import jwt
from fastapi import HTTPException
from pymongo import ReturnDocument


def validate_config():
    for key in ("MONGO_URL", "DB_NAME", "DB_NAME_ORG", "FOUNDER_EMAIL", "ADMIN_EMAIL",
                "ADMIN_PASSWORD", "FOUNDER_PASSWORD", "JWT_SECRET", "JWT_SECRET_ORG", "FRONTEND_URL"):
        if not os.getenv(key, "").strip():
            raise RuntimeError("Missing server variable " + key)
    for a, b in (("DB_NAME", "DB_NAME_ORG"), ("JWT_SECRET", "JWT_SECRET_ORG"),
                 ("FOUNDER_PASSWORD", "ADMIN_PASSWORD")):
        if os.environ[a] == os.environ[b]:
            raise RuntimeError("Use distinct values for " + a + " and " + b)
    for key in ("JWT_SECRET", "JWT_SECRET_ORG"):
        if len(os.environ[key].strip()) < 32:
            raise RuntimeError("Use at least 32 random characters for " + key)
    for key in ("ADMIN_PASSWORD", "FOUNDER_PASSWORD"):
        if not 12 <= len(os.environ[key].encode()) <= 72:
            raise RuntimeError("Expected 12 to 72 bytes for " + key)
    for url in os.environ["FRONTEND_URL"].split(","):
        parts = urlsplit(url.strip())
        if (not parts.hostname or parts.username or parts.path or parts.query or parts.fragment
                or (parts.scheme != "https" and not (parts.scheme == "http" and
                    parts.hostname in ("127.0.0.1", "localhost")))):
            raise RuntimeError("Invalid frontend origin")


async def check_primary_accounts(finance, org):
    """Prevent a fresh deployment from silently replacing existing credentials."""
    if os.getenv("SMK_PROTECT_EXISTING_ACCOUNTS") != "true":
        return
    import bcrypt
    for db, prefix in ((finance, "ADMIN"), (org, "FOUNDER")):
        address = os.environ[prefix + "_EMAIL"].strip().lower()
        primary = await db.users.find_one({"email": address})
        if primary is None:
            if await db.users.find_one({}, {"_id": 1}):
                raise RuntimeError("Check existing account for " + prefix + "_EMAIL")
            continue
        if not bcrypt.checkpw(os.environ[prefix + "_PASSWORD"].encode(), primary.get("bootstrap_guard", primary["password_hash"]).encode()):
            raise RuntimeError("Existing account protected. Check " + prefix + "_PASSWORD")


async def indexes(db):
    for name in ("auth_sessions", "login_attempts", "mfa_enrollments"):
        await db[name].create_index("expires", expireAfterSeconds=0)


async def throttle(db, email, request, *, scope="login"):
    now = datetime.now(timezone.utc)
    bucket = int(now.timestamp()) // 300
    ip = request.client.host if request.client else "unknown"
    for prefix, subject, limit in ((scope, email, 10), ("source", ip, 100)):
        key = hashlib.sha256(f"{prefix}:{subject}:{bucket}".encode()).hexdigest()
        attempt = await db.login_attempts.find_one_and_update(
            {"_id": key}, {"$inc": {"count": 1}, "$setOnInsert": {"expires": now+timedelta(minutes=10)}},
            upsert=True, return_document=ReturnDocument.AFTER)
        if attempt["count"] > limit:
            raise HTTPException(429, "Veuillez réessayer dans quelques minutes.", headers={"Retry-After": "300"})


def role(user, portal, method):
    if not user or user.get("disabled"):
        raise HTTPException(401, "Compte indisponible")
    if portal == "org":
        founder = user["email"].lower() == os.environ["FOUNDER_EMAIL"].strip().lower()
        name = "direction" if founder else user.get("role", "collaborator")
        allowed = {"direction"} if founder else {"collaborator", "viewer"}
    else:
        name = user.get("role")
        allowed = {"admin", "viewer"}
    if name not in allowed or (name == "viewer" and method not in ("GET", "HEAD")):
        raise HTTPException(403, "Accès refusé")
    user["role"] = name


async def issue(db, uid, portal, secret, *, epoch=None):
    expires = datetime.now(timezone.utc) + timedelta(hours=12)
    sid = secrets.token_urlsafe(32)
    await db.auth_sessions.insert_one({"_id": sid, "uid": uid, "expires": expires, "epoch": epoch})
    return jwt.encode(dict(sub=uid, jti=sid, aud=portal, exp=expires), secret, algorithm="HS256")


async def identity(db, request, portal, secret):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Non authentifié")
    try:
        claims = jwt.decode(auth[7:], secret, algorithms=["HS256"], audience=portal,
                            options={"require": ["exp", "jti", "sub", "aud"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Session expirée ou invalide")
    session = {"_id": claims["jti"], "uid": claims["sub"]}
    record = await db.auth_sessions.find_one({**session, "expires": {"$gt": datetime.now(timezone.utc)}})
    if not record:
        raise HTTPException(401, "Session fermée")
    request.state.epoch = record.get("epoch")
    request.state.session = session
    return claims["sub"]
