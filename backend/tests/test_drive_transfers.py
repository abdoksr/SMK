"""Local ASGI + disposable MongoDB acceptance. Only Google is replaced by MockTransport."""
import asyncio
import hashlib
import os
import re
import secrets
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
import httpx
from motor.motor_asyncio import AsyncIOMotorClient

if __package__:
    from . import test_drive_files as drive_fixture
else:
    import test_drive_files as drive_fixture

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org
    import drive_transfers as service
    import studio_security


MONGO = os.getenv("SMK_TEST_MONGO_URL", "")
LOCAL = re.fullmatch(r"mongodb://(?:127\.0\.0\.1|localhost)(?::[0-9]+)?/?(?:[?]replicaSet=[a-zA-Z0-9_-]+)?", MONGO)
PATH = "/api/org/projects/p/drive/uploads"


@unittest.skipUnless(LOCAL, "Set SMK_TEST_MONGO_URL to a disposable loopback MongoDB")
class DriveTransfers(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncIOMotorClient(MONGO, directConnection=True, serverSelectionTimeoutMS=4000)
        self.addCleanup(client.close)
        self.db = client["smk_drive_test_" + uuid4().hex]
        # Motor drop_database returns a Future rather than a coroutine function.
        async def cleanup():
            await client.drop_database(self.db.name)

        self.addAsyncCleanup(cleanup)
        app = FastAPI()
        app.include_router(org.org_router)
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
        self.addAsyncCleanup(self.api.aclose)
        # Reuse the exact offline transport, including account, tokens and the private folder chain.
        self.google = drive_fixture.DriveFiles()
        self.google.addCleanup = self.addCleanup
        await self.google.asyncSetUp()
        for name in ("drive_tokens", "drive_folders", "drive_jobs"):
            await self.db[name].insert_many(await self.google.db[name].find().to_list(None))
        self.google.job["fid"] = "document"
        self.google.content = b"AC1027 test"
        secret = secrets.token_urlsafe(48)
        for ctx in (patch.object(org, "db", self.db), patch.object(org, "JWT_SECRET_ORG", secret)):
            ctx.start()
            self.addCleanup(ctx.stop)
        await service.indexes(self.db)
        await self.db.projects.insert_one(dict(self.google.project, name="Maison fictive"))
        await self.db.projects.insert_one(dict(id="other", owner_id="team", name="Projet secondaire"))
        self.auth = {}
        for user in (self.google.user, dict(id="team", email="team@example.org", role="collaborator"),
                     dict(id="reader", email="reader@example.org", role="viewer")):
            await self.db.users.insert_one(dict(user))
            token = await studio_security.issue(self.db, user["id"], "org", secret)
            self.auth[user["id"]] = {"Authorization": "Bearer " + token}
        self.uid = str(uuid4())

    def spec(self, **changes):
        data = dict(id=self.uid, name="Plan.dwg", title="Plan APS", size=len(self.google.content),
                    folder="aps", category="dwg", sha256=hashlib.sha256(self.google.content).hexdigest())
        return {**data, **changes}

    async def request(self, method, *, path=PATH, who="u", status=200, **kwargs):
        headers = {**self.auth.get(who, {}), **kwargs.pop("headers", {})}
        response = await self.api.request(method, path, headers=headers, **kwargs)
        self.assertEqual(response.status_code, status, response.text[:160])
        for forbidden in ('"fid"', '"lease"', '"session"', "secret-token", "fake-refresh", "secret-location",
                          "upload_id=", "googleapis.com", "Bearer ", "gAAAAA"):
            self.assertNotIn(forbidden, response.text)
        return response.json()

    async def start(self, status=200, **changes):
        return await self.request("POST", json=self.spec(**changes), status=status)

    async def put(self, offset, status=200, *, body=None, who="u", mime="application/octet-stream"):
        if body is None:
            body = self.google.content[offset:offset+service.CHUNK]
        return await self.request("PUT", path=f"{PATH}/{self.uid}?offset={offset}",
                                  headers={"Content-Type": mime}, content=body, who=who, status=status)

    async def no_document(self):
        self.assertEqual(await self.db.documents.count_documents({}), 0)
        self.assertEqual(await self.db.document_files.count_documents({}), 0)

    async def test_large_resume_both_lost_replies_and_deduplication(self):
        self.google.content = b"AC1027" + b"x" * (3 * service.CHUNK) + b"end"
        self.assertGreater(len(self.google.content), 12 * 1024**2)
        first = await self.start()
        self.assertFalse(first["complete"])
        self.assertEqual((await self.request("GET"))["pending"], [first])
        stored = await self.db.drive_transfers.find_one({"id": self.uid})
        self.assertTrue(stored["session"])
        self.assertNotIn("secret-", stored["session"])
        self.assertNotIn("lease", stored)
        await self.no_document()

        self.google.lost = True
        await self.put(0, 502)
        await self.no_document()
        self.assertEqual((await self.start())["offset"], service.CHUNK)
        await self.put(0, 409)
        for n in (1, 2):
            progress = await self.put(service.CHUNK * n)
            self.assertEqual(progress["offset"], service.CHUNK * (n+1))
            self.assertFalse(progress["complete"])
            await self.no_document()
        self.google.lost = True
        await self.put(3 * service.CHUNK, 502)
        await self.no_document()
        final = await self.start()
        self.assertTrue(final["complete"])
        self.assertEqual(final["offset"], len(self.google.content))
        self.assertEqual((await self.request("GET"))["pending"], [])
        self.assertEqual(final, await self.start())
        self.assertEqual(final, await self.start(id=str(uuid4())))
        self.assertEqual(self.google.posts, 1)
        self.assertEqual(await self.db.drive_transfers.count_documents({}), 1)
        self.assertEqual(await self.db.documents.count_documents({}), 1)
        self.assertEqual(await self.db.document_files.count_documents({}), 0)
        doc = await self.db.documents.find_one({"id": final["document_id"]})
        self.assertEqual(doc["drive_file"]["sha256"], self.spec()["sha256"])
        self.assertEqual(doc["external_link"], self.google.url.split("?")[0])
        self.assertNotIn("session", await self.db.drive_transfers.find_one({"id": self.uid}))

    async def test_owner_session_and_privacy_checked_on_every_call(self):
        await self.request("GET", who="anonymous", status=401)
        await self.request("GET", who="team", path=PATH.replace("/p/", "/other/"), status=403)
        await self.request("POST", who="reader", json=self.spec(), status=403)
        self.assertEqual(self.google.calls, [])
        await self.start()
        await self.request("GET", who="team", status=404)
        await self.put(0, 404, who="team")
        self.google.folders["villa"]["shared"] = True
        await self.put(0, 409)
        self.assertEqual(self.google.payload, b"")
        await self.no_document()

    async def test_invalid_signature_size_type_and_locked_job(self):
        await self.start()
        await self.put(0, 422, body=b"x" * len(self.google.content))
        await self.put(0, 422, body=b"AC10")
        await self.put(0, 413, body=b"x" * (service.CHUNK + 1))
        await self.put(0, 415, mime="text/plain")
        await self.start(409, title="Autre dossier")
        row = await self.db.drive_transfers.find_one({"id": self.uid})
        async with service.lease(self.db, row):
            await self.put(0, 409)
            await self.start(409)
        await self.no_document()
        self.assertTrue((await self.put(0))["complete"])

    async def test_new_submission_rechecks_privacy_before_reattaching_missing_link(self):
        await self.start()
        done = await self.put(0)
        await self.db.documents.delete_one({"id": done["document_id"]})
        self.google.remote["shared"] = True
        await self.start(409, id=str(uuid4()))
        await self.no_document()
        self.google.remote["shared"] = False
        self.assertEqual(done, await self.start(id=str(uuid4())))
        self.assertEqual(self.google.posts, 1)
        self.assertEqual(await self.db.documents.count_documents({"id": done["document_id"]}), 1)

    async def test_wrong_digest_never_registers_document(self):
        await self.start(sha256="0"*64)
        await self.put(0, 409)
        await self.no_document()
        await self.start(409, sha256="0"*64)
        await self.no_document()
        self.assertEqual(self.google.posts, 1)
        self.assertFalse((await self.db.drive_transfers.find_one({}))["complete"])

    async def test_unique_index_serializes_duplicate_content(self):
        reservations = await asyncio.gather(*(
            service.reserve(self.db, {"owner_id": "u", "project_id": "p"}, "upload", self.spec(id=str(uuid4())))
            for _ in range(8)
        ))
        self.assertEqual(len({item["id"] for item in reservations}), 1)
        self.assertEqual(await self.db.drive_transfers.count_documents({}), 1)
        self.assertFalse(self.google.calls)
