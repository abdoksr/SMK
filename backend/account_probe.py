"""Loopback-only acceptance of both portals in a fresh maintenance.isolated_mongo process.

No live configuration, network transport, outbound mail, durable secrets or HTTP route.
"""
import asyncio
import base64
import logging
import os
from pathlib import Path
import re
import secrets
import time

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor.totp import TOTP
import httpx
from pymongo import MongoClient


def require(valid):
    if not valid:
        raise RuntimeError("Isolated account check failed")


def prepare():
    uri = os.getenv("MONGO_URL", "")
    match = re.fullmatch(r"mongodb://verification:[A-Za-z0-9_-]{64}@127\.0\.0\.1:([0-9]{1,5})/"
                         r"\?directConnection=true&authSource=admin", uri)
    require(os.getenv("SMK_ISOLATED_QA") == "yes" and match and 0 < int(match[1]) <= 65535)
    require(not Path(__file__).with_name(".env").exists())
    safe = {name: os.environ[name] for name in ("HOME", "LANG", "PATH") if name in os.environ}
    os.environ.clear()
    os.environ.update(safe, MONGO_URL=uri, PYTHON_DOTENV_DISABLED="1", SMK_PREVIEW_PROBE="",
                      SMK_PROTECT_EXISTING_ACCOUNTS="true", FRONTEND_URL="http://127.0.0.1",
                      SMK_MFA_KEY=Fernet.generate_key().decode(), DB_NAME="qa_fin_" + secrets.token_hex(12),
                      DB_NAME_ORG="qa_org_" + secrets.token_hex(12), FOUNDER_EMAIL="org@example.org",
                      ADMIN_EMAIL="finance@example.org")
    for key in ("ADMIN_PASSWORD", "FOUNDER_PASSWORD", "JWT_SECRET", "JWT_SECRET_ORG"):
        os.environ[key] = secrets.token_urlsafe(36)
    with MongoClient(uri, serverSelectionTimeoutMS=3000) as local:
        options = local.admin.command("getCmdLineOpts")["parsed"]
        require(Path(options["storage"]["dbPath"]).name.startswith("smk-verify-"))
        require(options["net"]["bindIp"] in ("127.0.0.1", ["127.0.0.1"]))
        require(not set(local.list_database_names()) & {os.environ["DB_NAME"], os.environ["DB_NAME_ORG"]})


async def exercise(api, org):
    base, key, prefix = ("org/auth", "token", "FOUNDER") if org else ("auth", "access_token", "ADMIN")
    email = os.environ[prefix + "_EMAIL"]
    initial = os.environ[prefix + "_PASSWORD"]
    changed, recovered = secrets.token_urlsafe(24), secrets.token_urlsafe(24)

    async def call(path, body=None, token=None, status=200):
        headers = {"Authorization": "Bearer " + token} if token else {}
        response = await api.request("GET" if body is None else "POST", base + path, headers=headers, json=body)
        require(response.status_code == status and "no-store" in response.headers["Cache-Control"])
        require(all(field not in response.text for field in ("password_hash", "mfa_secret", "mfa_backups",
                                                              "bootstrap_guard", "password_recovery")))
        return response.json()

    async def login(password, otp=None, status=200):
        return await call("/login", dict(email=email, password=password, otp=otp), status=status)

    token = (await login(initial))[key]
    old = (await login(initial))[key]
    await call("/security/password", dict(current_password=initial, new_password=changed), token)
    await call("/me", token=old, status=401)
    proof = dict(current_password=changed)
    config = await call("/security/mfa/setup", proof, token)
    otp = TOTP(base64.b32decode(config["secret"]), 6, hashes.SHA1(), 30).generate(time.time()).decode()
    backups = (await call("/security/mfa/confirm", dict(proof, otp=otp), token))["backup_codes"]
    require(len(set(backups)) == 8)
    require(await login(changed) == {"mfa_required": True})
    await login(changed, otp, 403)
    reset_codes = (await call("/security/recovery-codes", dict(proof, otp=backups[0]), token))["recovery_codes"]
    await login(changed, backups[0], 403)
    reset = dict(email=email, new_password=recovered, recovery_code=reset_codes[0])
    await call("/reset-password", reset, status=403)
    await call("/reset-password", dict(reset, otp=backups[1]))
    await call("/me", token=token, status=401)
    await call("/reset-password", dict(reset, otp=backups[2]), status=400)
    await login(initial, status=401)
    require(await login(recovered) == {"mfa_required": True})
    active = (await login(recovered, backups[2]))[key]
    require((await call("/security", token=active))["mfa_enabled"])
    await call("/logout", {}, active)
    await call("/me", token=active, status=401)


async def run():
    import server
    try:
        await server.startup()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app), trust_env=False,
                                     base_url="http://127.0.0.1/api/") as api:
            for org in (False, True):
                await exercise(api, org)
        await server.startup()
        for var in ("DB_NAME", "DB_NAME_ORG"):
            db = server.client[os.environ[var]]
            require(await db.users.count_documents({"password_managed": True, "mfa_secret": {"$exists": True}}) == 1)
            require(await db.auth_sessions.count_documents({}) == 0)
    finally:
        # The caller owns the ephemeral process and discards its entire temporary directory.
        server.client.close()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        prepare()
        asyncio.run(run())
    except Exception:
        raise SystemExit("Isolated account check failed") from None
