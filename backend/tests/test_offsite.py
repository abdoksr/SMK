"""Verified encrypted backup uploads using a private, in-process Drive test transport."""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi import HTTPException
from gridfs import GridFSBucket
import httpx
import mongomock
from mongomock_motor import AsyncMongoMockClient
from pymongo import MongoClient

import archive_cycle
import backup
import drive_files
import drive_sync as drive
import offsite


DAY = "2026-12-24"


class Offsite(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.key = Fernet.generate_key()
        self.name = "smk_test_vault_" + uuid4().hex
        self.client = AsyncMongoMockClient()
        self.addCleanup(self.client.close)
        self.db = self.client[self.name]
        env = patch.dict(os.environ, SMK_OFFSITE="drive", DB_NAME_ORG=self.name, DB_NAME="finance",
                         FOUNDER_EMAIL="studio@example.org", SMK_DRIVE_EMAIL="office@example.org",
                         SMK_DRIVE_KEY=Fernet.generate_key().decode(), SMK_BACKUP_KEY=self.key.decode(),
                         SMK_DRIVE_CLIENT_ID="local", SMK_DRIVE_CLIENT_SECRET="local",
                         SMK_DRIVE_REDIRECT_URI="https://example.org/callback", SMK_DRIVE_APP_URL="https://example.org")
        env.start()
        self.addCleanup(env.stop)
        await self.db.users.insert_one(dict(id="d", email="studio@example.org"))
        await self.db.drive_tokens.insert_one(dict(_id="d", email="office@example.org",
                                                   token=drive.cipher().encrypt(b"fixture").decode()))
        source = mongomock.MongoClient()
        source.studio.users.insert_one({"private": "private fixture"})
        source.studio[offsite.JOBS].insert_one({"session": "excluded"})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "file"
            backup.save({"finance": source.fin, "org": source.studio}, path, self.key)
            with path.open("rb") as stream:
                self.assertNotIn("excluded", str(list(backup.read(stream, Fernet(self.key)))))
            self.content = path.read_bytes()
        row = dict(_id=DAY, status="verified", bytes=len(self.content), sha256=sha256(self.content).hexdigest(),
                   count=1, file_id="local")
        await self.db[archive_cycle.DAYS].insert_one(row)
        server = os.getenv("SMK_TEST_MONGO_URL")
        if server and server.startswith(("mongodb://localhost:", "mongodb://127.0.0.1:")):
            local = MongoClient(server)
            self.addCleanup(local.close)
            self.assertNotIn(self.name, local.list_database_names())
            self.addCleanup(local.drop_database, self.name)
            local[self.name][archive_cycle.DAYS].insert_one(row)
            GridFSBucket(local[self.name], bucket_name=archive_cycle.BUCKET).upload_from_stream_with_id(
                "local", "test", self.content)
            target = patch.dict(os.environ, MONGO_URL=server)
        else:
            target = patch.object(archive_cycle, "download", side_effect=lambda d, p: p.write_bytes(self.content))
        target.start()
        self.addCleanup(target.stop)
        self.folder, self.remote = None, None
        self.calls, self.uploads = 0, 0
        self.lost = False
        original = httpx.AsyncClient
        http = patch.object(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(self.reply), **kw))
        http.start()
        self.addCleanup(http.stop)

    def reply(self, req):
        self.calls += 1
        if str(req.url) == drive.TOKEN:
            return httpx.Response(200, json={"access_token": "temporary", "scope": drive.SCOPE})
        self.assertEqual(req.headers["Authorization"], "Bearer temporary")
        path = req.url.path
        if path.endswith("/about"):
            return httpx.Response(200, json={"user": {"emailAddress": "office@example.org"}})
        if path.endswith("/generateIds"):
            return httpx.Response(200, json={"ids": ["archive" if self.folder else "vault"]})
        if path.endswith("/root"):
            return httpx.Response(200, json={"id": "private-root"})
        if path.endswith("/vault"):
            return httpx.Response(200, json=self.folder)
        if path.endswith("/archive"):
            return httpx.Response(200, json=self.remote) if self.remote else httpx.Response(404)
        private = dict(shared=False, trashed=False, ownedByMe=True)
        if req.method == "POST":
            data = json.loads(req.content)
            self.assertEqual(req.url.params["ignoreDefaultVisibility"], "true")
            if data["id"] == "vault":
                self.folder = dict(**private, **data, parents=["private-root"])
                return httpx.Response(200, json=self.folder)
            self.assertEqual(data["parents"], ["vault"])
            self.assertEqual(data["name"], f"SMK-{DAY}.smkbackup")
            self.metadata = data
            self.uploads += 1
            return httpx.Response(200, headers={"Location": drive_files.UPLOAD + "?upload_id=private-session"})
        self.assertEqual(req.method, "PUT")
        if req.content:
            self.assertEqual(req.content, self.content)
            self.assertNotIn(b"private fixture", req.content)
            self.assertNotIn(self.key, req.content)
            self.remote = dict(**private, **self.metadata, size=str(len(self.content)),
                               mimeType="application/octet-stream", sha256Checksum=sha256(req.content).hexdigest(),
                               webViewLink="https://drive.google.com/file/d/archive/view")
            if self.lost:
                raise httpx.ReadTimeout("interrupted")
        return httpx.Response(201 if self.remote else 308)

    async def test_upload_retry_verify_and_avoid_duplicate(self):
        self.lost = True
        with self.assertRaises(HTTPException):
            await offsite.copy(self.db, DAY)
        job = await self.db[offsite.JOBS].find_one()
        self.assertEqual(job["status"], "failed")
        self.assertNotIn("private-session", str(job))
        self.assertNotIn("temporary", str(job))
        self.lost = False
        for _ in range(2):
            self.assertEqual((await offsite.copy(self.db, DAY))["status"], "verified")
        self.assertEqual(self.uploads, 1)
        job = await self.db[offsite.JOBS].find_one()
        self.assertIsNone(job["session"])
        self.assertTrue(job["verified_at"])
        self.assertNotIn("lease", job)
        self.remote["sha256Checksum"] = "bad"
        with self.assertRaises(HTTPException):
            await offsite.copy(self.db, DAY)
        self.assertEqual(self.uploads, 1)

    async def test_permission_and_root_rechecked(self):
        await offsite.copy(self.db, DAY)
        with patch.dict(self.folder, parents=["moved"]):
            with self.assertRaises(HTTPException):
                await offsite.copy(self.db, DAY)
        with patch.dict(self.folder, shared=True):
            with self.assertRaises(ValueError):
                await offsite.copy(self.db, DAY)
        self.assertEqual(self.uploads, 1)

    async def test_forbidden_in_preview_or_without_opt_in(self):
        for settings in (dict(SMK_OFFSITE=""), dict(SMK_MAIL_MODE="preview"), dict(SMK_AUTOMATION="preview"),
                         dict(SMK_DRIVE_CLIENT_ID=""), dict(RENDER_EXTERNAL_HOSTNAME="smk-preprod-backend.onrender.com"),
                         dict(DB_NAME="smk_preprod_finance"), dict(SMK_BACKUP_KEY="")):
            with patch.dict(os.environ, settings), self.assertRaises(PermissionError):
                await offsite.copy(self.db, DAY)
        self.assertEqual(self.calls, 0)

    async def test_no_unverified_source_or_parallel_upload(self):
        with self.assertRaises(ValueError):
            await offsite.copy(self.db, "2026-12-25")
        await self.db[offsite.JOBS].insert_one(dict(_id=DAY, until=time.time() + 600))
        with self.assertRaises(RuntimeError):
            await offsite.copy(self.db, DAY)
        self.assertEqual(self.calls, 0)

    async def test_no_input_field_can_select_vault(self):
        job = {"owner_id": "d", "id": "missing", "target": "ARCHIVE_TARGET", "category": "dwg"}
        with self.assertRaises(HTTPException):
            await drive_files._path(self.db, job, job)
