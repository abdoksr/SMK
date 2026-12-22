import os
import unittest
from datetime import timedelta
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org


class Assignments(unittest.TestCase):
    def setUp(self):
        mock = patch.object(org, "db", AsyncMongoMockClient().org)
        mock.start()
        self.addCleanup(mock.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        self.owner = "one"
        app.dependency_overrides[org.get_current_user] = lambda: {"id": self.owner, "name": "Studio"}
        self.client = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.client.close)
        self.contact = self.client.post("contacts", json={"name": "Architecte"}).json()["id"]

    def test_assign_reassign_clear(self):
        t = self.client.post("tasks", json={"title": "APS"}).json()
        self.assertEqual(t["responsible_name"], "Studio")
        path = "tasks/" + t["id"]
        updated = self.client.put(path, json={"responsible_id": self.contact}).json()
        self.assertEqual(updated["responsible_name"], "Architecte")
        self.assertEqual(self.client.get("tasks?responsible_id=one").json(), [])
        self.assertEqual(len(self.client.get("tasks?responsible_id=" + self.contact).json()), 1)
        self.client.put(path, json={"responsible_id": None})
        self.assertEqual(len(self.client.get("tasks?responsible_id=unassigned").json()), 1)

    def test_forbidden_cross_owner(self):
        t = self.client.post("tasks", json={"title": "PV", "responsible_id": self.contact}).json()
        self.owner = "two"
        self.assertEqual(self.client.post("tasks", json={"title": "X", "responsible_id": self.contact}).status_code, 422)
        self.assertEqual(self.client.put("tasks/" + t["id"], json={"status": "terminee"}).status_code, 404)
        self.assertEqual(self.client.get("tasks").json(), [])

    def test_due_dates(self):
        yesterday = (org.studio_today() - timedelta(days=1)).isoformat()
        t = self.client.post("tasks", json={"title": "Plan", "due_date": yesterday,
                            "priority": "urgente", "responsible_id": self.contact}).json()
        self.assertTrue(t["overdue"])
        path = "tasks/" + t["id"]
        query = "tasks?view=overdue&priority=urgente&responsible_id=" + self.contact
        self.assertEqual(len(self.client.get(query).json()), 1)
        for change in ({"start_date": org.studio_today().isoformat()}, {"due_date": "2027-02-30"},
                       {"status": "bad"}, {"priority": "bad"}, {"project_id": "missing"}):
            self.assertEqual(self.client.put(path, json=change).status_code, 422)
        self.assertFalse(self.client.put(path, json={"status": "terminee"}).json()["overdue"])
        self.assertEqual(self.client.get(query).json(), [])
        self.assertIsNone(self.client.put(path, json={"due_date": None}).json()["due_date"])

    def test_removed_contact_preserves_work(self):
        t = self.client.post("tasks", json={"title": "Plan", "responsible_id": self.contact}).json()
        self.client.delete("contacts/" + self.contact)
        self.assertIsNone(self.client.get("tasks/" + t["id"]).json()["responsible_id"])
