import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org


class Visits(unittest.TestCase):
    def setUp(self):
        mock = patch.object(org, "db", AsyncMongoMockClient().org)
        mock.start()
        self.addCleanup(mock.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        self.owner = "one"
        app.dependency_overrides[org.get_current_user] = lambda: {"id": self.owner, "name": "Studio"}
        self.c = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.c.close)
        self.pid = self.c.post("projects", json={"name": "Villa <Atlas> & jardins"}).json()["id"]
        self.path = self.visit("2026-01-10")

    def visit(self, day):
        row = self.c.post("meetings", json=dict(type="visite_chantier", title="Visite", date=day, project_id=self.pid))
        return "meetings/" + row.json()["id"] + "/site"

    def form(self, path):
        data = self.c.get(path).json()
        for check in data["checks"].values():
            check["result"] = "ok"
        return dict(revision=data["revision"], checks=data["checks"], follow=data["follow"],
                    participants="Architecte, entreprise", phase="Finitions", finalize=True)

    def test_reserve_and_closure(self):
        body = self.form(self.path)
        body["checks"]["finish"].update(result="issue", note="Reprise A3", assignee="Entreprise", due="2026-01-21")
        self.assertEqual(self.c.put(self.path, json=body).status_code, 200)
        second = self.visit("2026-01-20")
        review = self.form(second)
        follow, = review["follow"].values()
        follow["closed"] = True
        self.assertEqual(self.c.put(second, json=review).status_code, 422)
        follow["note"] = "Correction vérifiée"
        self.assertEqual(self.c.put(second, json=review).status_code, 200)
        self.assertFalse(self.form(self.visit("2026-02-10"))["follow"])
        self.assertEqual(self.c.get(self.path).json()["checks"]["finish"]["result"], "issue")

    def test_draft_pdf_and_lock(self):
        body = self.form(self.path)
        body["checks"]["plans"]["result"] = ""
        self.assertEqual(self.c.put(self.path, json=body).status_code, 422)
        body["finalize"] = False
        self.assertEqual(self.c.put(self.path, json=body).status_code, 200)
        self.assertEqual(self.c.put(self.path, json=body).status_code, 409)
        self.assertTrue(self.c.get(self.path + "/pdf").content.startswith(b"%PDF"))
        body = self.form(self.path)
        self.assertEqual(self.c.put(self.path, json=body).status_code, 200)
        self.assertEqual(self.c.put(self.path, json=self.form(self.path)).status_code, 409)
        self.assertEqual(self.c.put(self.path[:-5], json={"notes":"change"}).status_code, 409)
        self.assertEqual(self.c.delete(self.path[:-5]).status_code, 409)
        self.assertTrue(self.c.get("meetings").json()[0]["site"]["final"])

    def test_ownership(self):
        self.owner = "other"
        self.assertEqual(self.c.get(self.path).status_code, 404)
        self.assertEqual(self.c.get(self.path + "/pdf").status_code, 404)

    def test_issue_needs_details(self):
        body = self.form(self.path)
        check = body["checks"]["plans"]
        check["result"] = "issue"
        self.assertEqual(self.c.put(self.path, json=body).status_code, 422)
        check.update(note="Plan manquant", assignee="Bureau", due="2025-12-31")
        self.assertEqual(self.c.put(self.path, json=body).status_code, 422)
