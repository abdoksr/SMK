"""Two real short-lived sessions, a synthetic encrypted archive, no external destination."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import secrets
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import bcrypt
from cryptography.fernet import Fernet
from fastapi import FastAPI
from gridfs import GridFSBucket
import httpx
from mongomock_motor import AsyncMongoMockClient
from pymongo import MongoClient
import re

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import vault_copy as vault

DAY = "2026-12-24"


class Exports(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        dbs = AsyncMongoMockClient()
        self.db, self.finance = dbs.studio, dbs.finance
        self.password = secrets.token_urlsafe(20)
        self.key = Fernet.generate_key()
        self.blob = Fernet(self.key).encrypt(b"Private")
        self.owner = {"id": "owner", "email": "studio@example.org",
                      "password_hash": bcrypt.hashpw(self.password.encode(), bcrypt.gensalt(rounds=4)).decode()}
        self.admin = {"email": "finance@example.org", "role": "admin"}
        await self.db.users.insert_one(self.owner)
        await self.finance.users.insert_one(self.admin)
        secret = secrets.token_urlsafe(40)
        self.settings = dict(FOUNDER_EMAIL=self.owner["email"], ADMIN_EMAIL=self.admin["email"],
                             JWT_SECRET=secret, SMK_MFA_KEY=Fernet.generate_key().decode(), SMK_MAIL_MODE="preview", SMK_BACKUP_KEY=self.key.decode())
        for ctx in (patch.dict(os.environ, self.settings), patch.object(vault.org, "db", self.db),
                    patch.object(vault.org, "finance_db", self.finance),
                    patch.object(vault.org, "JWT_SECRET_ORG", secrets.token_urlsafe(40))):
            ctx.start()
            self.addCleanup(ctx.stop)
        await self.db[vault.archive_cycle.DAYS].insert_one(dict(
            _id=DAY, verified_at=datetime.now(timezone.utc).isoformat(), bytes=len(self.blob),
            sha256=hashlib.sha256(self.blob).hexdigest(), status="verified", lease="Private"))
        self.token = await vault.studio_security.issue(self.db, self.owner["id"], "org", vault.org.JWT_SECRET_ORG)
        finance = await vault.studio_security.issue(self.finance, str(self.admin["_id"]), "finance", secret)
        self.body = dict(confirmed=True, current_password=self.password, finance_token=finance)
        app = FastAPI()
        app.include_router(vault.router)
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://test/api/org/studio/", headers={"Authorization": "Bearer " + self.token})
        self.addAsyncCleanup(self.api.aclose)

    async def test_inventory_only_verified_dates_without_identifiers(self):
        await self.db[vault.archive_cycle.DAYS].insert_one(dict(_id="2026-12-23", status="failed"))
        await self.db[vault.offsite.JOBS].insert_one(dict(_id=DAY, status="verified", owner="owner",
            verified_at="2026-12-24T03:00:00+00:00", url="Private"))
        res = (await self.api.get("archives")).raise_for_status()
        self.assertIn("no-store", res.headers["cache-control"])
        self.assertNotIn("Private", res.text)
        data = res.json()
        self.assertEqual(data["offsite"], {"enabled": False, "last": "2026-12-24T03:00:00+00:00"})
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(set(data["items"][0]), {"day", "bytes", "verified_at"})
        await self.db.users.update_one({}, {"$set": {"email": "other@example.org"}})
        self.assertEqual((await self.api.get("archives")).status_code, 403)

    async def submit(self, expected, **changes):
        response = await self.api.post("archives/" + DAY, json={**self.body, **changes})
        self.assertEqual(response.status_code, expected)
        for value in (self.password, self.body["finance_token"], self.key.decode(), "Private"):
            self.assertNotIn(value.encode(), response.content)
        return response

    async def test_both_portals_and_fresh_password_required(self):
        with patch.object(vault.archive_cycle, "download") as read:
            await self.submit(422, confirmed=False)
            await self.submit(403, finance_token=self.token)
            await self.submit(403, current_password="wrong")
            await self.finance.users.update_one({}, {"$set": {"role": "viewer"}})
            await self.submit(403)
            await self.finance.users.update_one({}, {"$set": {"role": "admin"}})
            await self.finance.auth_sessions.delete_many({})
            await self.submit(403)
            read.assert_not_called()

    async def test_mfa_uses_one_code_and_removes_private_staging_file(self):
        codes, digests = vault.accounts.codes(self.owner, "org", "mfa")
        sealed = vault.accounts.cipher().encrypt(b"org:owner:" + secrets.token_bytes(20)).decode()
        await self.db.users.update_one({}, {"$set": {"mfa_secret": sealed, "mfa_backups": digests}})
        paths = []
        def read(day, path):
            paths.append(path)
            self.assertEqual(path.parent.stat().st_mode & 0o077, 0)
            path.write_bytes(self.blob)
        with patch.object(vault.archive_cycle, "download", side_effect=read):
            await self.submit(403)
            res = await self.submit(200, otp=codes[0])
            await self.submit(403, otp=codes[0])
        self.assertEqual(len(paths), 1)
        self.assertFalse(paths[0].parent.exists())
        self.assertEqual(res.content, self.blob)
        self.assertIn("no-store", res.headers["cache-control"])
        self.assertIn("SMK-" + DAY + ".smkbackup", res.headers["content-disposition"])

    async def test_revocation_during_read_prevents_download(self):
        original = vault.require_admin
        calls = 0
        async def revalidate(token):
            nonlocal calls
            calls += 1
            if calls == 2:
                await self.finance.auth_sessions.delete_many({})
            await original(token)
        with patch.object(vault, "require_admin", new=AsyncMock(side_effect=revalidate)), \
                patch.object(vault.offsite, "_read", return_value=self.blob):
            response = await self.submit(403)
            self.assertNotIn(self.blob, response.content)
            self.assertEqual(calls, 2)

    async def test_corrupt_archive_and_disclosure_guard(self):
        with patch.object(vault.offsite, "_read", return_value=b"Private"):
            await self.submit(503)
        with patch.object(vault.archive_cycle, "download", side_effect=ValueError("Private")):
            await self.submit(503)
        await self.db[vault.archive_cycle.DAYS].update_one({}, {"$set": {"status": "failed"}})
        await self.submit(404)

    @unittest.skipUnless(re.fullmatch(r"mongodb://127\.0\.0\.1:\d+(?:/\?replicaSet=\w+)?",
                                      os.getenv("SMK_TEST_MONGO_URL", "")), "Requires local MongoDB")
    async def test_verified_gridfs_ciphertext(self):
        from tempfile import TemporaryDirectory
        import backup
        with MongoClient(os.environ["SMK_TEST_MONGO_URL"]) as client, TemporaryDirectory() as private:
            name = "smk_vault_test_" + uuid4().hex
            db = client[name]
            try:
                path = Path(private) / "fake.smkbackup"
                backup.save({"finance": db, "org": db}, path, self.key)
                blob = path.read_bytes()
                file_id = GridFSBucket(db, bucket_name="smk_vault").upload_from_stream("test", blob)
                data = dict(_id=DAY, status="verified", file_id=file_id, bytes=len(blob), count=0,
                            sha256=hashlib.sha256(blob).hexdigest())
                db[vault.archive_cycle.DAYS].insert_one(data)
                await self.db[vault.archive_cycle.DAYS].replace_one({"_id": DAY}, data)
                with patch.dict(os.environ, DB_NAME_ORG=name, MONGO_URL=os.environ["SMK_TEST_MONGO_URL"]):
                    self.assertEqual((await self.submit(200)).content, blob)
            finally:
                client.drop_database(name)
