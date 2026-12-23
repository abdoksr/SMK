"""Test Drive uploads without external calls or Google accounts."""
import hashlib
import json
import logging
import os
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
from fastapi import HTTPException
import httpx
from mongomock_motor import AsyncMongoMockClient

import drive_files as files
import drive_sync as drive


class DriveFiles(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncMongoMockClient()
        self.addCleanup(client.close)
        self.db = client.studio
        self.user = {"id": "u", "email": "studio@example.org", "role": "direction"}
        self.project = {"id": "p", "owner_id": "u", "drive_category": "villa"}
        self.content = b"x" * files.UNIT + b"end"
        self.job = {"id": "job-1", "folder": "aps", "category": "dwg", "name": "Plan.dwg",
                    "size": len(self.content), "sha256": hashlib.sha256(self.content).hexdigest()}
        self.location = files.UPLOAD + "?uploadType=resumable&upload_id=secret-location"
        self.calls, self.posts, self.issued = [], 0, 0
        self.payload, self.remote = b"", None
        self.lost, self.expired = False, False
        self.email = "drive@example.org"
        self.url = "https://drive.google.com/file/d/document/view?usp=drive_link"
        self.auth = patch.dict(os.environ, FOUNDER_EMAIL=self.user["email"], SMK_DRIVE_EMAIL=self.email,
                               SMK_DRIVE_CLIENT_ID="cid", SMK_DRIVE_CLIENT_SECRET="placeholder",
                               SMK_DRIVE_KEY=Fernet.generate_key().decode(),
                               SMK_DRIVE_REDIRECT_URI="https://studio.example.org/callback",
                               SMK_DRIVE_APP_URL="https://studio.example.org")
        self.auth.start()
        self.addCleanup(self.auth.stop)
        await self.db.drive_tokens.insert_one({"_id": "u", "email": self.email,
                                               "token": drive.cipher().encrypt(b"fake-refresh").decode()})
        await self.db.drive_jobs.insert_one({"_id": "p", "owner": "u", "state": "ready", "fid": "project"})
        self.folders = {}
        parent = None
        for key in ["u:root", "u:cat:villa", "u:p:project", "u:p:aps", "u:p:dwg"]:
            fid = key.split(":")[-1]
            await self.db.drive_folders.insert_one(dict(_id=key, fid=fid, parent=parent, created=True))
            self.folders[fid] = dict(id=fid, appProperties={"smk": key}, mimeType=drive.FOLDER, shared=False,
                                     trashed=False, ownedByMe=True, parents=[parent or "my-drive"])
            parent = fid
        original = httpx.AsyncClient
        mock = patch.object(httpx, "AsyncClient", lambda **kw: original(transport=httpx.MockTransport(self.reply), **kw))
        mock.start()
        self.addCleanup(mock.stop)

    def reply(self, req):
        path = req.url.path
        self.calls.append((req.method, path))
        if str(req.url) == drive.TOKEN:
            self.assertNotIn("Authorization", req.headers)
            self.issued += 1
            return httpx.Response(200, json={"access_token": "secret-token", "scope": drive.SCOPE})
        self.assertEqual(req.headers["Authorization"], "Bearer secret-token")
        self.assertEqual(req.url.host, "www.googleapis.com")
        if path.endswith("/about"):
            return httpx.Response(200, json={"user": {"emailAddress": self.email}})
        if path.endswith("/generateIds"):
            return httpx.Response(200, json={"ids": ["document"]})
        if req.method == "GET":
            file_id = path.split("/")[-1]
            if file_id == "document":
                return httpx.Response(200, json=self.remote) if self.remote else httpx.Response(404)
            return httpx.Response(200, json=self.folders[file_id])
        self.assertEqual(path, "/upload/drive/v3/files")
        if req.method == "POST":
            self.assertEqual(req.url.params["ignoreDefaultVisibility"], "true")
            self.assertEqual(req.url.params["uploadType"], "resumable")
            self.assertEqual(req.headers["x-upload-content-length"], str(len(self.content)))
            self.metadata = json.loads(req.content)
            self.assertEqual(self.job["fid"], self.metadata["id"])
            self.assertEqual(self.metadata["parents"], ["dwg"])
            self.posts += 1
            self.payload = b""
            return httpx.Response(200, headers={"Location": self.location})
        self.assertEqual(req.method, "PUT")
        self.assertEqual(str(req.url), self.location)
        if self.expired:
            self.expired = False
            return httpx.Response(404)
        if req.content:
            start = len(self.payload)
            self.payload += req.content
            self.assertEqual(req.headers["content-range"],
                             f"bytes {start}-{len(self.payload)-1}/{len(self.content)}")
            if self.payload == self.content:
                self.remote = dict(**self.metadata, size=str(len(self.payload)), shared=False, ownedByMe=True,
                                   trashed=False, webViewLink=self.url, mimeType="application/octet-stream",
                                   sha256Checksum=hashlib.sha256(self.payload).hexdigest())
            if self.lost:
                self.lost = False
                raise httpx.ReadTimeout("lost secret-location")
        else:
            self.assertEqual(req.headers["content-range"], f"bytes */{len(self.content)}")
        if self.remote:
            return httpx.Response(201, json={"id": "document"})
        return httpx.Response(308, headers={"Range": f"bytes=0-{len(self.payload)-1}"} if self.payload else {})

    async def save(self, fields):
        self.job.update(fields)

    async def send(self, chunk=None, offset=0):
        return await files.transfer(self.db, self.user, self.project, self.job,
                                    chunk=chunk, offset=offset, checkpoint=self.save)

    async def test_resume_lost_chunk_and_lost_completion(self):
        with self.assertLogs(level=logging.INFO) as logs:
            logging.info("Unrelated log remains visible")
            initial = await self.send()
            self.assertFalse(initial["complete"])
            self.assertEqual((await self.send())["offset"], 0)
            self.assertNotIn("secret-", json.dumps([initial, self.job]))
            self.lost = True
            with self.assertRaises(HTTPException) as raised:
                await self.send(self.content[:files.UNIT])
            self.assertNotIn("secret-", raised.exception.detail)
            self.assertEqual((await self.send())["offset"], files.UNIT)
            self.lost = True
            with self.assertRaises(HTTPException):
                await self.send(b"end", files.UNIT)
            result = await self.send()
            self.assertTrue(result["complete"])
            self.assertEqual(result["url"], self.url.split("?")[0])
            self.assertIsNone(self.job["session"])
            self.assertEqual(await self.send(), result)
            self.assertEqual(self.posts, 1)
        self.assertNotIn("secret-", str(logs.output))

    async def test_expired_session_uses_same_preallocated_id(self):
        await self.send(self.content[:files.UNIT])
        self.expired = True
        self.assertEqual((await self.send())["offset"], 0)
        self.assertTrue((await self.send(self.content))["complete"])
        self.assertEqual(self.posts, 2)
        self.assertEqual(self.calls.count(("GET", "/drive/v3/files/generateIds")), 1)
        self.assertEqual(self.issued, 1)

    async def test_memory_upload_is_idempotent_and_verified(self):
        async def send_bytes(data):
            return await files.upload_bytes(self.db, self.user, self.project, self.job, data, checkpoint=self.save)

        with self.assertRaises(HTTPException):
            await send_bytes(b"corrupt")
        self.assertFalse(self.calls)
        first = await send_bytes(self.content)
        self.assertEqual(first, await send_bytes(self.content))
        self.assertEqual(self.posts, 1)
        for change in ({"size": 3}, {"parents": ["other"]}, {"shared": True}, {"trashed": True},
                       {"sha256Checksum": ""}, {"appProperties": {}}, {"ownedByMe": False},
                       {"webViewLink": "https://drive.google.com.evil.example/file/d/document/view"},
                       {"webViewLink": "https://drive.google.com/file/d/other/view"}):
            with self.subTest(change=change), patch.dict(self.remote, change), self.assertRaises(HTTPException):
                await send_bytes(self.content)
        self.assertEqual(self.posts, 1)

    async def test_private_path_and_reassignment(self):
        for where, change in (("root", {"shared": True}), ("villa", {"ownedByMe": False}),
                              ("project", {"trashed": True}), ("aps", {"appProperties": {}}),
                              ("dwg", {"parents": ["outside"]}), ("dwg", {"capabilities": {"canAddChildren": False}})):
            with self.subTest(change=change), patch.dict(self.folders[where], change), self.assertRaises(HTTPException):
                await self.send()
        self.assertEqual(self.posts, 0)
        await self.send()
        self.folders["dwg"]["shared"] = True
        with self.assertRaises(HTTPException):
            await self.send(self.content[:files.UNIT])
        self.assertEqual(self.payload, b"")

    async def test_account_scope_and_job_binding(self):
        for change in ({"id": "other"}, {"role": "viewer"}, {"disabled": True}):
            with patch.dict(self.user, change), self.assertRaises(HTTPException):
                await self.send()
        with self.assertRaises(HTTPException):
            await self.send(b"short")
        self.assertFalse(self.calls)
        self.email = "other@example.org"
        with self.assertRaises(HTTPException):
            await self.send()
        self.email = "drive@example.org"
        await self.send()
        for change in ({"session": self.location}, {"id": "other"}, {"fid": "other"}, {"sha256": "0"*64}):
            with patch.dict(self.job, change), self.assertRaises(HTTPException):
                await self.send()
        self.assertNotIn(("PUT", "/upload/drive/v3/files"), self.calls)

    async def test_reject_foreign_location(self):
        self.location = "https://www.googleapis.com@external.example/upload/drive/v3/files?upload_id=foo"
        with self.assertRaises(HTTPException):
            await self.send(self.content)
        self.assertNotIn("session", self.job)

    def test_folder_resolution(self):
        for folder, category, expected in (("admin", "titre_foncier", "land"), ("aps", "dwg", "dwg"),
                ("execution", "dwg", "execution"), ("site", "pv_chantier", "reports"),
                ("contracts", "contrat_legalise", "signed"), ("authorization", None, "permit"),
                ("other", None, "project"), (None, "contrat_initial", "original"), ("3d", None, "3d")):
            self.assertEqual(files.folder_key(dict(folder=folder, category=category)), expected)
        with self.assertRaises(HTTPException):
            files.folder_key(dict(folder="finance"))
