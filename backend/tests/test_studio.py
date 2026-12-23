import os
import unittest
from io import BytesIO
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient
from docx import Document

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org


class Studio(unittest.TestCase):
    def setUp(self):
        self.user = dict(id="owner", email="studio@example.org")
        self.mongo = AsyncMongoMockClient()
        for ctx in (patch.object(org, "db", self.mongo.studio), patch.object(org, "finance_db", self.mongo.finance),
                    patch.dict(os.environ, FOUNDER_EMAIL=self.user["email"], ADMIN_EMAIL=self.user["email"],
                               DB_NAME="finance", DB_NAME_ORG="studio")):
            ctx.start()
            self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        app.dependency_overrides[org.get_current_user] = lambda: self.user
        self.c = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.c.close)
        self.pid = self.c.post("projects", json=dict(name="Test", client_name="A & B", fees_mad="45.50")).json()["id"]
        self.p = "projects/" + self.pid

    def test_contracts(self):
        path = self.p + "/contracts"
        self.assertEqual(self.c.post(path, content=b"not docx").status_code, 422)
        doc = Document()
        para = doc.add_paragraph("{{cli")
        para.add_run("ent}}").bold = True
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "{{honoraires}}"
        raw = BytesIO()
        doc.save(raw)
        result = self.c.post(path, content=raw.getvalue())
        self.assertEqual(result.status_code, 200, result.text[:200])
        self.assertTrue(self.c.get(path+"/1/pdf").content.startswith(b"%PDF"))
        self.c.put(self.p, json={"client_name": "C"})
        self.assertEqual(self.c.post(path).json()["version"], 2)
        word = Document(BytesIO(self.c.get(path+"/1/docx").content))
        self.assertEqual(word.paragraphs[0].text, "A & B")
        self.assertEqual(word.tables[0].cell(0, 0).text, "45.50")
        for state in ("signed", "legalized", "endorsed"):
            self.assertEqual(self.c.post(path+"/1/"+state).status_code, 200)
            self.assertEqual(self.c.post(path+"/1/"+state).status_code, 409)
        self.assertFalse(self.c.get(path).json()["versions"][0]["events"])
        self.user["email"] = "other@example.org"
        self.assertEqual(self.c.get(path+"/1/pdf").status_code, 403)
