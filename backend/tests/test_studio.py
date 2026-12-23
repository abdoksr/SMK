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

    def test_ledger(self):
        import asyncio
        async def data():
            db = org.finance_db
            pid = str((await db.projects.find_one({}))["_id"])
            inv = await db.factures.insert_one(dict(project_id=pid, montant_ht=100, tva_pct=5,
                                                  date_emission="2026-01-01", numero="test"))
            await db.paiements.insert_one(dict(date="2026-02-02", facture_id=str(inv.inserted_id), montant=34.55))
            for status, project in [("Payée", pid), ("Impayée", pid), ("Payée", "unrelated")]:
                await db.depenses.insert_one(dict(date="2026-02-01", project_id=project, montant_ht=10,
                    tva_pct=10, categorie="Test", statut_paiement=status))
        asyncio.run(data())
        path = self.p + "/ledger"
        result = self.c.get(path+"?month=2026-02").json()
        self.assertEqual([result[k] for k in ("billed", "received", "paid", "unpaid", "net", "outstanding")],
                         [0, 34.55, 11, 11, 23.55, 70.45])
        self.assertEqual(self.c.get(path).json()["billed"], 105)
        self.assertEqual(self.c.get(path+"?month=2026-13").status_code, 422)
        self.user["email"] = "other@example.org"
        self.assertEqual(self.c.get(path).status_code, 403)

    def test_agenda(self):
        body = dict(title="Plan", due_date="2020-01-02", reminder_at="2020-01-01T10:00", project_id=self.pid)
        self.assertEqual(self.c.post("tasks", json=dict(body, reminder_at="bad")).status_code, 422)
        task = self.c.post("tasks", json=body).json()
        self.c.post("meetings", json=dict(title="Visite", date="2020-01-04", type="visite_chantier", project_id=self.pid))
        rows = self.c.get("agenda").json()
        self.assertEqual([x["kind"] for x in rows], ["reminder", "task", "visit"])
        self.assertTrue(rows[0]["pending"])
        path = "agenda/" + rows[0]["key"] + "/read"
        self.user["id"] = "another"
        self.assertEqual(self.c.post(path).status_code, 404)
        self.user["id"] = "owner"
        self.assertEqual(self.c.post(path).status_code, 200)
        self.assertFalse(self.c.get("agenda").json()[0]["pending"])
        self.c.put("tasks/" + task["id"], json={"status": "terminee"})
        self.assertEqual(len(self.c.get("agenda").json()), 1)

    def test_direction(self):
        path = "direction?month=2026-02"
        for status in ["terminee", "annulee", "a_faire"]:
            self.c.post("tasks", json=dict(title="Plan", status=status, project_id=self.pid, due_date="2020-01-01"))
        data = self.c.get(path).json()
        p, = data["projects"]
        self.assertEqual((p["tasks"], p["done"], p["late"]), (2, 1, 1))
        self.assertEqual(data["finance"]["net"], 0)
        with patch.dict(os.environ, ADMIN_EMAIL=""):
            self.assertIsNone(self.c.get(path).json()["finance"])
        self.user["email"] = "other@example.org"
        self.assertEqual(self.c.get(path).status_code, 403)
