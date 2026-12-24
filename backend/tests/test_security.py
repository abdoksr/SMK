import asyncio
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet, InvalidToken
import mongomock
from mongomock_motor import AsyncMongoMockClient
import backup
import studio_security as security

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import auth
    import org_routes as org


class Security(unittest.TestCase):
    def test_backup(self):
        client = mongomock.MongoClient()
        dbs = {"org": client.studio, "finance": client.finance}
        dest = {"org": client.fresh_org, "finance": client.fresh_fin}
        client.studio.contracts.create_index("version", unique=True)
        client.studio.contracts.insert_one(dict(version=1, pdf=b"private-bytes"))
        client.studio.drive_transfers.insert_one(dict(id="file", fid="remote", offset=1024,
                                                      session="sealed", lease="active", until=200))
        client.studio.contract_writers.insert_one(dict(ticket="locked"))
        client.studio.auth_sessions.insert_one(dict(uid="user"))
        client.studio.meetings.insert_one(dict(site={"final": True, "photos": [{"image": "private"}]}))
        client.finance.depenses.insert_one(dict(montant_ht=12.34))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"archive"
            key = Fernet.generate_key()
            backup.save(dbs, path, key)
            self.assertNotIn(b"private-bytes", path.read_bytes())
            with self.assertRaises(FileExistsError):
                backup.save(dbs, path, key)
            partial = Path(d)/"partial"
            partial.write_bytes(path.read_bytes().splitlines(keepends=True)[0])
            with self.assertRaises(ValueError):
                backup.restore(dest, partial, key)
            with self.assertRaises(InvalidToken):
                backup.restore(dest, path, Fernet.generate_key())
            self.assertFalse(client.fresh_fin.list_collection_names())
            self.assertEqual(backup.restore(dest, path, key), 4)
            self.assertIsNone(client.fresh_org.contract_writers.find_one())
            self.assertEqual(client.fresh_org.drive_transfers.find_one({}, {"_id": 0}),
                             {"id": "file", "fid": "remote", "offset": 1024})
            self.assertEqual(client.fresh_org.meetings.find_one(), client.studio.meetings.find_one())
            self.assertEqual(client.fresh_org.contracts.find_one(), client.studio.contracts.find_one())
            self.assertEqual(client.fresh_fin.depenses.find_one(), client.finance.depenses.find_one())
            self.assertTrue(client.fresh_org.contracts.index_information()["version_1"]["unique"])
            self.assertIsNone(client.fresh_org.auth_sessions.find_one())
            with self.assertRaises(ValueError):
                backup.restore(dest, path, key)

    def test_portals_and_revocation(self):
        client = AsyncMongoMockClient()
        app = FastAPI()
        app.include_router(auth.auth_router)
        app.include_router(org.org_router)
        email = "studio@example.org"
        password = secrets.token_urlsafe(20)
        secret = secrets.token_urlsafe(32)
        with patch.dict(os.environ, FOUNDER_EMAIL=email, JWT_SECRET=secret), patch.object(org, "JWT_SECRET_ORG", secret), \
                patch.object(org, "db", client.org), patch.object(auth, "db", client.fin), TestClient(app) as c:
            row = dict(email=email, name="Test", password_hash=auth.hash_password(password))
            asyncio.run(client.org.users.insert_one(dict(row, id="owner")))
            asyncio.run(client.fin.users.insert_one(dict(row, role="viewer")))
            def login(prefix):
                data = c.post(prefix+"/login", json=dict(email=email, password=password)).json()
                return {"Authorization": "Bearer " + (data.get("token") or data["access_token"])}
            a, b = "/api/org/auth", "/api/auth"
            owner, viewer = login(a), login(b)
            self.assertEqual(c.get(a+"/me", headers=owner).json()["role"], "direction")
            self.assertEqual(c.get(b+"/me", headers=viewer).json()["role"], "viewer")
            self.assertEqual(c.get(a+"/me", headers=viewer).status_code, 401)
            self.assertEqual(c.get(b+"/me", headers=owner).status_code, 401)
            with self.assertRaisesRegex(Exception, "403"):
                security.role(dict(role="viewer"), "finance", "POST")
            for prefix, headers in [(a, owner), (b, viewer)]:
                self.assertEqual(c.post(prefix+"/logout", headers=headers).status_code, 200)
                self.assertEqual(c.get(prefix+"/me", headers=headers).status_code, 401)
            # Keep all requests within the same five-minute window, including
            # on slow CI hosts crossing a wall-clock bucket boundary.
            instant = security.datetime.now(security.timezone.utc)
            with patch.object(security, "datetime", wraps=security.datetime) as clock:
                clock.now.return_value = instant
                for _ in range(10):
                    result = c.post(a+"/login", json=dict(email="missing@example.org", password=password))
                    self.assertEqual(result.status_code, 401)
                self.assertEqual(c.post(a+"/login", json=dict(email="missing@example.org", password=password)).status_code, 429)

    def test_config(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                security.validate_config()

    def test_viewer_api_and_local_roles(self):
        import routes
        app = FastAPI()
        app.include_router(auth.auth_router)
        app.include_router(routes.router)
        db = AsyncMongoMockClient().finance
        password = secrets.token_urlsafe(16)
        email = "readonly@example.org"
        with patch.dict(os.environ, JWT_SECRET=secrets.token_urlsafe(32)), patch.object(auth, "db", db), \
                patch.object(routes, "db", db), TestClient(app) as client:
            asyncio.run(db.users.insert_one(dict(email=email, role="viewer", password_hash=auth.hash_password(password))))
            token = client.post("/api/auth/login", json=dict(email=email, password=password)).json()["access_token"]
            headers = {"Authorization": "Bearer " + token}
            self.assertEqual(client.get("/api/depenses", headers=headers).status_code, 200)
            payload = {"date": "2026-01-01", "categorie": "Test"}
            self.assertEqual(client.post("/api/depenses", headers=headers, json=payload).status_code, 403)
            asyncio.run(db.users.update_one({"email": email}, {"$set": {"disabled": True}}))
            self.assertEqual(client.get("/api/depenses", headers=headers).status_code, 401)

    def test_secondary_accounts(self):
        from accounts import apply
        db = mongomock.MongoClient().org
        email = "member@example.org"
        with patch.dict(os.environ, FOUNDER_EMAIL="owner@example.org", ADMIN_EMAIL="owner@example.org"):
            apply(db, "org", email, "collaborator", "Test", secrets.token_urlsafe(16))
            account = db.users.find_one({"email": email})
            db.auth_sessions.insert_one({"uid": account["id"]})
            apply(db, "org", email, "disable")
            self.assertTrue(db.users.find_one({"email": email})["disabled"])
            self.assertIsNone(db.auth_sessions.find_one())
            for portal, address, action in (("org", "owner@example.org", "disable"), ("finance", email, "admin")):
                with self.assertRaises(ValueError):
                    apply(db, portal, address, action, "Test", secrets.token_urlsafe(16))

    def test_protect_existing_accounts(self):
        client = AsyncMongoMockClient()
        primary = "owner@example.org"
        password = secrets.token_urlsafe(20)
        with patch.dict(os.environ, SMK_PROTECT_EXISTING_ACCOUNTS="true", FOUNDER_EMAIL=primary,
                        ADMIN_EMAIL=primary, ADMIN_PASSWORD=secrets.token_urlsafe(20), FOUNDER_PASSWORD=password):
            def check():
                asyncio.run(security.check_primary_accounts(client.finance, client.org))
            check()
            digest = auth.hash_password(password)
            asyncio.run(client.org.users.insert_one({"email": primary, "password_hash": digest}))
            check()
            for change in (dict(FOUNDER_EMAIL="unrelated@example.org"), dict(FOUNDER_PASSWORD=secrets.token_urlsafe(20))):
                with patch.dict(os.environ, **change), self.assertRaises(RuntimeError):
                    check()
            self.assertEqual(asyncio.run(client.org.users.find_one({}))["password_hash"], digest)
