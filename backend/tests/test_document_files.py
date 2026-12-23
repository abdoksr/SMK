"""Regression coverage for owner isolation, attachment retries and recovery."""
import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient
from pymongo import MongoClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import backup
    import document_files
    import org_routes as org


class DocumentFiles(unittest.TestCase):
    def setUp(self):
        self.user = {"id": "alpha", "email": "fiction@example.org"}
        self.db = AsyncMongoMockClient().studio
        ctx = patch.object(org, "db", self.db)
        ctx.start()
        self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        app.dependency_overrides[org.get_current_user] = lambda: self.user
        self.client = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.client.close)
        self.project = self.client.post("projects", json={"name": "Démo"}).json()["id"]
        self.record = dict(title="Plan", project_id=self.project, category="dwg", awaiting_file=True)
        self.doc = self.client.post("documents", json=self.record).json()
        self.path = "documents/" + self.doc["id"]

    def put_file(self, content=b"AC1032\x00\x01\xff", name="Façade.dwg"):
        return self.client.put(self.path + "/file", content=content,
                               headers={"X-File-Name": quote(name)})

    def test_download_and_retry_do_not_duplicate_or_replace(self):
        self.assertEqual(self.client.get(self.path + "/file").status_code, 404)
        first = self.put_file()
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), self.put_file().json())
        self.assertEqual(self.put_file(b"AC1032-other").status_code, 409)
        doc, = self.client.get("documents").json()
        self.assertFalse(doc["awaiting_file"])
        self.assertEqual(doc["folder"], "aps")
        self.assertNotIn("content", doc)
        self.assertEqual(doc["attachment"]["name"], "Façade.dwg")
        self.assertEqual(asyncio.run(self.db.document_files.count_documents({})), 1)
        file = self.client.get(self.path + "/file")
        self.assertEqual(file.content, b"AC1032\x00\x01\xff")
        self.assertIn("Fa%C3%A7ade.dwg", file.headers["content-disposition"])
        self.assertEqual(file.headers["x-content-type-options"], "nosniff")
        self.assertEqual(self.client.delete(self.path).status_code, 200)
        self.assertEqual(asyncio.run(self.db.document_files.count_documents({})), 0)

    def test_denies_cross_owner_and_rejects_corrupt_file(self):
        self.user["id"] = "other"
        self.assertEqual(self.put_file().status_code, 404)
        self.user["id"] = "alpha"
        self.assertEqual(self.put_file().status_code, 200)
        self.user["id"] = "other"
        self.assertEqual(self.client.get(self.path + "/file").status_code, 404)
        self.assertEqual(self.client.delete(self.path).status_code, 404)
        self.user["id"] = "alpha"
        asyncio.run(self.db.document_files.update_one({}, {"$set": {"content": b"damaged"}}))
        self.assertEqual(self.client.get(self.path + "/file").status_code, 409)

    def test_rejected_upload_does_not_supersede_previous_version(self):
        self.assertEqual(self.put_file().status_code, 200)
        new = self.client.post("documents", json=self.record).json()
        self.path = "documents/" + new["id"]
        for name in ("../x.pdf", "bad\rname.pdf", "x.html", "x.pdf.exe", "x.pdf"):
            self.assertEqual(self.put_file(name=name).status_code, 422)
        with patch.object(document_files, "MAX_BYTES", 4):
            self.assertEqual(self.put_file().status_code, 413)
        def by_id():
            return {d["id"]: d for d in self.client.get("documents").json()}
        self.assertNotEqual(by_id()[self.doc["id"]]["status"], "obsolete")
        self.assertEqual(self.put_file().status_code, 200)
        self.assertEqual(by_id()[self.doc["id"]]["status"], "obsolete")

    def test_category_update_preserves_project_and_refuses_unknown(self):
        url = "projects/" + self.project
        self.assertEqual(self.client.put(url, json={"drive_category": "missing"}).status_code, 422)
        result = self.client.put(url, json={"drive_category": "villa"}).json()
        self.assertEqual((result["name"], result["drive_category"]), ("Démo", "villa"))
        self.assertEqual(self.client.get("documents").json()[0]["project_id"], self.project)


@unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL not set")
class FileRestore(unittest.TestCase):
    def test_restore_attachment_in_new_databases(self):
        client = MongoClient(os.environ["SMK_TEST_MONGO_URL"])
        self.addCleanup(client.close)
        with tempfile.TemporaryDirectory() as tmp:
            prefix = "smk_doc_test_" + uuid4().hex
            src = {key: client[prefix + key] for key in ("finance", "org")}
            dest = {key: client[prefix + "restored_" + key] for key in src}
            for db in [*src.values(), *dest.values()]:
                self.addCleanup(client.drop_database, db.name)
            key = {"id": "document", "owner_id": "owner"}
            payload = b"%PDF-1.7\n% test"
            src["org"].documents.insert_one({**key, "attachment": {"blob_id": "file", "name": "pv.pdf",
                "sha256": document_files.hashlib.sha256(payload).hexdigest()}})
            src["org"].document_files.insert_one({**key, "_id": "file", "content": payload})
            path = Path(tmp) / "test.smkbackup"
            secret = Fernet.generate_key()
            backup.save(src, path, secret)
            self.assertEqual(backup.restore(dest, path, secret), 2)
            self.assertEqual(dest["org"].document_files.find_one(key)["content"], payload)
            with self.assertRaises(ValueError):
                backup.restore(dest, path, secret)
