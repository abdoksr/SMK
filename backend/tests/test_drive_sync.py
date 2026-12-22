"""Offline integration tests. Run from backend with mongomock-motor installed."""
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
from cryptography.fernet import Fernet
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient
import drive_sync as drive

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org


class DriveTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.user = dict(id="owner", email="studio@example.org")
        self.project = dict(id="project-1", owner_id="owner", name="Villa", drive_category="villa")
        self.db = AsyncMongoMockClient().studio
        self.files = {}
        self.counter = 0
        self.fail_at = None
        self.email = self.user["email"]
        client = httpx.AsyncClient
        def fake_client(**kwargs):
            return client(transport=httpx.MockTransport(self.respond), **kwargs)
        for ctx in (
            patch.dict(os.environ, FOUNDER_EMAIL=self.email, SMK_DRIVE_EMAIL=self.email,
                       ADMIN_EMAIL="", SMK_DRIVE_CLIENT_ID="test", SMK_DRIVE_CLIENT_SECRET="dummy",
                       SMK_DRIVE_REDIRECT_URI="https://api.example.org/api/org/drive/callback",
                       SMK_DRIVE_APP_URL="https://example.org", SMK_DRIVE_KEY=Fernet.generate_key().decode()),
            patch.object(org, "db", self.db),
            patch.object(httpx, "AsyncClient", fake_client),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        await self.db.drive_tokens.insert_one({"_id": "owner", "email": self.email, "token": drive.cipher().encrypt(b"refresh").decode()})

    def respond(self, request):
        path = request.url.path
        if path == "/token":
            return httpx.Response(200, json={"access_token": "access", "refresh_token": "refresh"})
        self.assertEqual(request.headers["Authorization"], "Bearer access")
        if path.endswith("/about"):
            return httpx.Response(200, json={"user": {"emailAddress": self.email}})
        if path.endswith("/generateIds"):
            count = int(request.url.params["count"])
            self.counter += count
            return httpx.Response(200, json={"ids": [str(self.counter-i) for i in range(count)]})
        if request.method == "POST" and path.endswith("/files"):
            self.assertEqual(request.url.params["ignoreDefaultVisibility"], "true")
            body = json.loads(request.content)
            if body["id"] in self.files:
                return httpx.Response(409)
            self.files[body["id"]] = body
            if len(self.files) == self.fail_at:
                raise httpx.ReadTimeout("response lost")
            return httpx.Response(200, json=body)
        if request.method == "GET" and "/files/" in path:
            return httpx.Response(200, json=self.files[path.split("/")[-1]])
        raise AssertionError(path)

    async def provision(self, project):
        tasks = BackgroundTasks()
        self.assertTrue(await drive.enqueue(self.db, self.user, project, tasks))
        self.assertFalse(await drive.enqueue(self.db, self.user, project, tasks))
        await tasks()
        return (await drive.status(self.db, self.user, project))["state"]

    async def test_recovery_and_unique_tree(self):
        self.fail_at = 7
        self.assertEqual(await self.provision(self.project), "retry")
        self.assertEqual(await self.provision(self.project), "ready")
        self.assertEqual(len(self.files), len(drive.TREE) + 3)
        self.assertFalse(await drive.enqueue(self.db, self.user, self.project, BackgroundTasks()))
        self.assertEqual(await self.provision(dict(self.project, id="project-2")), "ready")
        self.assertEqual(len(self.files), 2 + 2 * (len(drive.TREE) + 1))
        self.assertEqual(sum(x["name"] == "Villa" for x in self.files.values()), 1)

    async def test_do_not_reuse_shared_root(self):
        self.assertEqual(await self.provision(self.project), "ready")
        list(self.files.values())[0]["shared"] = True
        self.assertEqual(await self.provision(dict(self.project, id="second")), "retry")
        self.assertEqual(len(self.files), len(drive.TREE) + 3)

    async def test_consent_and_one_use_state(self):
        for email, outcome in [("wrong@example.org", "account"), (self.user["email"], "connected")]:
            self.email = email
            url = (await drive.authorize(self.db, self.user, "p"))["url"]
            params = parse_qs(urlsplit(url).query)
            self.assertEqual(params["scope"], [drive.SCOPE])
            state = params["state"][0]
            response = await drive.callback(self.db, state, "code")
            self.assertTrue(response.headers["location"].endswith("?drive=" + outcome))
            with self.assertRaises(HTTPException):
                await drive.callback(self.db, state, "code")
        token = await self.db.drive_tokens.find_one({"_id": "owner"})
        self.assertNotEqual(token["token"], "refresh")

    async def test_access_and_no_configuration(self):
        other = dict(id="other", email="other@example.org")
        self.assertFalse(await drive.enqueue(self.db, other, self.project, BackgroundTasks()))
        with patch.dict(os.environ, SMK_DRIVE_KEY=""):
            self.assertFalse(await drive.enqueue(self.db, self.user, self.project, BackgroundTasks()))
        self.assertEqual(self.files, {})

    async def test_real_routes(self):
        app = FastAPI()
        app.include_router(org.org_router)
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/org/projects/abc/drive").status_code, 401)
            app.dependency_overrides[org.get_current_user] = lambda: self.user
            result = client.post("/api/org/projects", json={"name": "Maison", "drive_category": "villa"})
            self.assertEqual(result.status_code, 200)
            path = "/api/org/projects/" + result.json()["id"] + "/drive"
            self.assertEqual(client.get(path).json()["state"], "ready")
            self.assertEqual(client.post(path).json()["state"], "ready")
            self.assertEqual(len(self.files), len(drive.TREE) + 3)
            app.dependency_overrides[org.get_current_user] = lambda: {"id": "other"}
            self.assertEqual(client.get(path).status_code, 404)
