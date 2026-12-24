"""Offline account lifecycles through both real ASGI routers. No SMTP or real credentials."""
import asyncio
import base64
from datetime import datetime, timedelta, timezone
import os
import re
import secrets
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import bcrypt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi import FastAPI
import httpx
from mongomock_motor import AsyncMongoMockClient
from motor.motor_asyncio import AsyncIOMotorClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import auth
    import account_security as accounts
    import org_routes as org
    import studio_security as security


EMAIL = "primary@example.org"
URL = os.getenv("SMK_TEST_MONGO_URL", "")
PREFIX = {"org": "/api/org/auth", "finance": "/api/auth"}


class Accounts(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if re.fullmatch(r"mongodb://(?:127\.0\.0\.1|localhost)(?::[0-9]+)?/?", URL):
            client = AsyncIOMotorClient(URL, directConnection=True, serverSelectionTimeoutMS=5000)
        else:
            client = AsyncMongoMockClient()
        self.addCleanup(client.close)
        self.dbs = {portal: client["smk_auth_test_" + uuid4().hex] for portal in PREFIX}

        async def cleanup():
            for db in self.dbs.values():
                await client.drop_database(db.name)

        self.addAsyncCleanup(cleanup)
        self.pw = {p: secrets.token_urlsafe(24) for p in PREFIX}
        self.clock = 1800000000
        # Only synthetic fixture passwords use a lower bcrypt cost.
        salt = bcrypt.gensalt
        for ctx in (patch.dict(os.environ, FOUNDER_EMAIL=EMAIL, ADMIN_EMAIL=EMAIL,
                               ADMIN_PASSWORD=self.pw["finance"], FOUNDER_PASSWORD=self.pw["org"],
                               SMK_MFA_KEY=Fernet.generate_key().decode(), JWT_SECRET=secrets.token_urlsafe(48),
                               SMK_PROTECT_EXISTING_ACCOUNTS="true", SEED_EXAMPLE_PROJECT="false"),
                    patch.object(auth, "db", self.dbs["finance"]), patch.object(org, "db", self.dbs["org"]),
                    patch.object(org, "finance_db", self.dbs["finance"]),
                    patch.object(org, "JWT_SECRET_ORG", secrets.token_urlsafe(48)),
                    patch.object(accounts, "time", SimpleNamespace(time=lambda: self.clock)),
                    patch.object(bcrypt, "gensalt", lambda: salt(rounds=4))):
            ctx.start()
            self.addCleanup(ctx.stop)
        await auth.seed_admin()
        await org.init_org()
        app = FastAPI()
        app.include_router(auth.auth_router)
        app.include_router(org.org_router)
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
        self.addAsyncCleanup(self.api.aclose)

    async def call(self, portal, suffix, body=None, token=None, expected=200):
        headers = {"Authorization": "Bearer " + token} if token else {}
        r = await self.api.request("GET" if body is None else "POST", PREFIX[portal] + suffix,
                                   json=body, headers=headers)
        self.assertIn(r.status_code, (expected,) if isinstance(expected, int) else expected, suffix)
        for hidden in ("password_hash", "mfa_secret", "bootstrap_guard", "auth_epoch", "security_revision",
                       "mfa_backups", "password_recovery", "mfa_last"):
            self.assertNotIn(hidden, r.text)
        if r.status_code == 200 and suffix in ("/login", "/security", "/security/mfa/setup",
                "/security/mfa/confirm", "/security/mfa/codes", "/security/recovery-codes"):
            self.assertIn("no-store", r.headers["cache-control"])
        return r.json()

    async def login(self, portal, *, otp=None, email=EMAIL, password=None, expected=200):
        body = {"email": email, "password": password or self.pw[portal], "otp": otp}
        response = await self.call(portal, "/login", body, expected=expected)
        return response.get("access_token") or response.get("token") or response

    async def action(self, portal, token, path, expected=200, **values):
        body = {"current_password": self.pw[portal], **values}
        return await self.call(portal, "/security/" + path, body, token, expected)

    def code(self, setup):
        values = parse_qs(urlsplit(setup["uri"]).query)
        self.assertEqual(values["secret"], [setup["secret"]])
        return TOTP(base64.b32decode(setup["secret"]), 6, hashes.SHA1(), 30).generate(self.clock).decode()

    async def enable(self, portal, token):
        setup = await self.action(portal, token, "mfa/setup")
        self.assertEqual(setup["expires_in"], 600)
        codes = await self.action(portal, token, "mfa/confirm", otp=self.code(setup))
        self.assertEqual(len(set(codes["backup_codes"])), 8)
        return setup, codes["backup_codes"]

    async def test_totp_replay_session_revocation_and_secret_storage(self):
        for portal in PREFIX:
            old = await self.login(portal)
            current = await self.login(portal)
            setup, codes = await self.enable(portal, current)
            await self.call(portal, "/me", token=old, expected=401)
            await self.call(portal, "/me", token=current)
            data = await self.dbs[portal].users.find_one({"email": EMAIL})
            self.assertNotIn(setup["secret"], repr(data))
            self.assertFalse(any(code in repr(data) for code in codes))
            self.assertEqual(await self.login(portal), {"mfa_required": True})
            await self.login(portal, otp=self.code(setup), expected=403)
            self.clock += 30
            otp = self.code(setup)
            attempts = await asyncio.gather(*(self.login(portal, otp=otp, expected=(200, 403, 409)) for _ in range(3)))
            winners = [v for v in attempts if isinstance(v, str)]
            self.assertEqual(len(winners), 1)
            with patch.dict(os.environ, SMK_MFA_KEY=""):
                self.assertEqual(await self.login(portal), {"mfa_required": True})
                await self.login(portal, otp=otp, expected=503)
            await self.action(portal, current, "revoke", otp=codes[0])
            await self.call(portal, "/me", token=winners[0], expected=401)
            await self.call(portal, "/me", token=current)

    async def test_setup_expiry_wrong_session_and_replaced_enrollment(self):
        a, b = await self.login("org"), await self.login("org")
        first = await self.action("org", a, "mfa/setup")
        await self.action("org", b, "mfa/confirm", 409, otp=self.code(first))
        await self.dbs["org"].mfa_enrollments.update_one({}, {"$set": {
            "expires": datetime.now(timezone.utc) - timedelta(seconds=10)}})
        await self.action("org", a, "mfa/confirm", 409, otp=self.code(first))
        await self.action("org", a, "mfa/setup")
        await self.action("org", a, "mfa/confirm", 403, otp="invalid")
        info = await self.call("org", "/security", token=a)
        self.assertFalse(info["mfa_enabled"])
        self.assertEqual(info["backup_codes_remaining"], 0)

    async def test_backup_rotation_disable_and_parallel_single_use(self):
        for portal in PREFIX:
            token = await self.login(portal)
            _, codes = await self.enable(portal, token)
            attempts = await asyncio.gather(*(self.login(portal, otp=codes[1], expected=(200, 403, 409))
                                                for _ in range(2)))
            self.assertEqual(sum(isinstance(r, str) for r in attempts), 1)
            self.assertEqual((await self.call(portal, "/security", token=token))["backup_codes_remaining"], 7)
            rotated = await self.action(portal, token, "mfa/codes", otp=codes[2])
            await self.login(portal, otp=codes[3], expected=403)
            await self.action(portal, token, "mfa/disable", 403)
            await self.action(portal, token, "mfa/disable", otp=rotated["backup_codes"][0])
            self.assertFalse((await self.call(portal, "/security", token=token))["mfa_enabled"])
            self.assertIsInstance(await self.login(portal), str)
            row = await self.dbs[portal].users.find_one({})
            self.assertFalse({"mfa_secret", "mfa_backups", "mfa_last"} & row.keys())

    async def test_recovery_requires_second_factor_and_revokes_all_sessions(self):
        for portal in PREFIX:
            token = await self.login(portal)
            _, backups = await self.enable(portal, token)
            result = await self.action(portal, token, "recovery-codes", otp=backups[0])
            recovery = result["recovery_codes"]
            self.assertEqual(len(set(recovery)), 4)
            self.assertNotIn(recovery[0], repr(await self.dbs[portal].users.find_one({})))
            new = secrets.token_urlsafe(24)
            reset = dict(email=EMAIL, recovery_code=recovery[0], new_password=new)
            await self.call(portal, "/reset-password", reset, expected=403)
            await self.call(portal, "/reset-password", dict(reset, otp=recovery[1]), expected=403)
            await self.call(portal, "/reset-password", dict(reset, otp=backups[1]))
            await self.call(portal, "/me", token=token, expected=401)
            await self.call(portal, "/reset-password", dict(reset, otp=backups[2]), expected=400)
            await self.call(portal, "/reset-password", dict(reset, recovery_code=recovery[1]), expected=400)
            await self.login(portal, expected=401)
            self.assertEqual(await self.login(portal, password=new), {"mfa_required": True})
            await self.login(portal, password=new, otp=backups[1], expected=403)
            self.assertIsInstance(await self.login(portal, password=new, otp=backups[2]), str)

    async def test_password_change_survives_seeding_and_protected_restart(self):
        new = secrets.token_urlsafe(24)
        for portal in PREFIX:
            token, other = await self.login(portal), await self.login(portal)
            await self.action(portal, token, "password", 400, current_password="bad", new_password=new)
            for invalid in ("short", "É" * 37, self.pw[portal], " " * 13):
                await self.action(portal, token, "password", 422, new_password=invalid)
            await self.action(portal, token, "password", new_password=new)
            await self.call(portal, "/me", token=other, expected=401)
            await self.call(portal, "/me", token=token)
        await security.check_primary_accounts(self.dbs["finance"], self.dbs["org"])
        with patch.dict(os.environ, ADMIN_PASSWORD=secrets.token_urlsafe(20)):
            with self.assertRaises(RuntimeError):
                await security.check_primary_accounts(self.dbs["finance"], self.dbs["org"])
        await org.seed()
        await auth.seed_admin()
        for portal in PREFIX:
            await self.login(portal, expected=401)
            self.assertIsInstance(await self.login(portal, password=new), str)

    async def test_secondary_viewer_only_maintains_own_account(self):
        email = "reader@example.org"
        await self.dbs["org"].users.insert_one(dict(id="reader", role="viewer", email=email, name="Reader",
                                                       password_hash=auth.hash_password(self.pw["org"])))
        token = await self.login("org", email=email)
        await self.action("org", token, "recovery-codes")
        result = await self.api.post("/api/org/projects", headers={"Authorization": "Bearer " + token},
                                     json={"name": "Denied"})
        self.assertEqual(result.status_code, 403)
        primary = await self.dbs["org"].users.find_one({"email": EMAIL})
        self.assertNotIn("password_recovery", primary)
        await self.call("finance", "/security", token=token, expected=401)

    async def test_key_optional_for_legacy_accounts_and_recovery_throttled(self):
        with patch.dict(os.environ, SMK_MFA_KEY=""):
            for portal in PREFIX:
                token = await self.login(portal)
                self.assertFalse((await self.call(portal, "/security", token=token))["mfa_available"])
                await self.action(portal, token, "mfa/setup", 503)
                result = await self.action(portal, token, "recovery-codes")
                reset = dict(email=EMAIL, new_password=secrets.token_urlsafe(24),
                             recovery_code=result["recovery_codes"][0])
                attempts = await asyncio.gather(*(self.call(portal, "/reset-password", reset, expected=(200, 400, 409))
                                                  for _ in range(2)))
                self.assertEqual(sum(v.get("ok", False) for v in attempts), 1)
                for n in range(9):
                    await self.call(portal, "/reset-password", reset, expected=429 if n == 8 else 400)
