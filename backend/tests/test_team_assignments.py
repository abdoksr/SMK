"""End-to-end Organisation authorization on synthetic, disposable data."""
import os
import secrets
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from fastapi import FastAPI
from mongomock_motor import AsyncMongoMockClient
from motor.motor_asyncio import AsyncIOMotorClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org
    import studio_security
    import task_assignments


class TeamAssignments(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        uri = os.environ.get("SMK_TEST_MONGO_URL")
        if uri and urlsplit(uri).hostname in ("localhost", "127.0.0.1"):
            mongo = AsyncIOMotorClient(uri)
        else:
            mongo = AsyncMongoMockClient()
        self.addCleanup(mongo.close)
        self.db = mongo["smk_team_test_" + uuid4().hex]

        async def cleanup():
            await mongo.drop_database(self.db.name)

        self.addAsyncCleanup(cleanup)
        secret = secrets.token_urlsafe(42)
        for ctx in (patch.object(org, "db", self.db), patch.object(org, "JWT_SECRET_ORG", secret),
                    patch.dict(os.environ, FOUNDER_EMAIL="direction@example.org", ADMIN_EMAIL="",
                               SMK_LINK_STUDIO_ACCOUNTS="false")):
            ctx.start()
            self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver/api/org/")
        self.addAsyncCleanup(self.http.aclose)
        self.headers = {}
        for uid, role in (("direction", None), ("team", "collaborator"), ("other", "collaborator"),
                          ("readonly", "viewer"), ("old", "architecte"), ("off", "collaborator")):
            row = dict(id=uid, name=uid.title(), email=uid+"@example.org", private="confidentiel")
            if role:
                row["role"] = role
            if uid == "off":
                row["disabled"] = True
            await self.db.users.insert_one(row)
            token = await studio_security.issue(self.db, uid, "org", secret)
            self.headers[uid] = {"Authorization": "Bearer " + token}
        self.pid = (await self.api("direction", "POST", "projects",
                                   {"name": "Villa fictive", "fees_mad": "1120.25", "client_name": "Privé",
                                    "target_date": "2027-05-02", "address": "Confidentiel"}))["id"]
        self.data = {"title": "Plans fictifs", "assigned_user_id": "team", "description": "Vérifier le plan",
                     "project_id": self.pid, "notes": "Privé", "subtasks": [{"confidentiel": True}],
                     "due_date": "2027-01-05", "reminder_at": "2027-01-03T08:30"}

    async def api(self, who, method, path, body=None, status=200):
        r = await self.http.request(method, path, json=body, headers=self.headers.get(who, {}))
        self.assertEqual(r.status_code, status, r.content[:150])
        return r.json()

    async def test_directory_and_grants_reserved_to_direction(self):
        rows = await self.api("direction", "GET", "task-assignees")
        self.assertEqual({r["id"] for r in rows}, {"team", "other", "readonly"})
        for row in rows:
            self.assertEqual(set(row), {"id", "name", "role"})
        for who in ("team", "readonly"):
            await self.api(who, "GET", "task-assignees", status=403)
            await self.api(who, "POST", "tasks", {"title": "Test", "assigned_user_id": "other"}, 403)
            await self.api(who, "POST", "projects", {"name": "Test", "mission_user_id": "team"}, 403)
        for denied in ("direction", "missing", "off", "old"):
            await self.api("direction", "POST", "tasks", dict(self.data, assigned_user_id=denied), 422)
            await self.api("direction", "PUT", "projects/" + self.pid, {"mission_user_id": denied}, 422)
        await self.api("direction", "POST", "tasks", dict(self.data, responsible_id="direction"), 422)
        await self.api("unknown", "GET", "assigned-tasks", status=401)

    async def test_task_scope_and_status_only(self):
        task = await self.api("direction", "POST", "tasks", self.data)
        self.assertEqual(task["responsible_name"], "Team")
        tid = task["id"]
        self.assertEqual(len(await self.api("direction", "GET", "tasks?assigned_user_id=team")), 1)
        self.assertEqual(await self.api("other", "GET", "assigned-tasks"), [])
        self.assertEqual(await self.api("team", "GET", "tasks"), [])
        self.assertEqual(await self.api("team", "GET", "assigned-missions"), [])
        row, = await self.api("team", "GET", "assigned-tasks")
        self.assertTrue(row["can_update_status"])
        self.assertEqual(set(row), {"id", "title", "description", "due_date", "start_date", "status",
                                    "priority", "reminder_at", "assigned_at", "can_update_status"})
        for path in ("projects/" + self.pid, "projects/" + self.pid + "/ledger", "tasks/" + tid):
            await self.api("team", "GET", path, status=404)
        await self.api("team", "GET", "direction?month=2027-01", status=403)
        await self.api("team", "PUT", "tasks/" + tid, {"title": "X"}, 404)
        await self.api("team", "DELETE", "tasks/" + tid, status=404)
        path = "assigned-tasks/" + tid + "/status"
        await self.api("other", "PUT", path, {"status": "terminee"}, 404)
        await self.api("team", "PUT", path, {"status": "terminee", "title": "X"}, 422)
        await self.api("team", "PUT", path, {"status": "unknown"}, 422)
        updated = await self.api("team", "PUT", path, {"status": "en_cours"})
        self.assertEqual(updated, dict(row, status="en_cours"))
        saved = await self.api("direction", "GET", "tasks/" + tid)
        self.assertEqual(saved["status"], "en_cours")
        self.assertEqual(saved["notes"], "Privé")

    async def test_reassign_revokes_access_and_refreshes_alert(self):
        task = await self.api("direction", "POST", "tasks", self.data)
        tid = task["id"]
        path = "tasks/" + tid
        first = await self.api("team", "GET", "agenda")
        self.assertEqual({a["kind"] for a in first}, {"assignment", "reminder", "assigned_due"})
        self.assertTrue(all(a["delegated"] and not a["project_id"] for a in first))
        key = next(a["key"] for a in first if a["kind"] == "assignment" and a["pending"])
        await self.api("team", "POST", "agenda/" + key + "/read")
        saved = await self.api("direction", "PUT", path, {"assigned_user_id": "team", "priority": "urgente"})
        self.assertEqual(saved["assigned_at"], task["assigned_at"])
        self.assertFalse(next(a["pending"] for a in await self.api("team", "GET", "agenda") if a["key"] == key))
        await self.api("direction", "PUT", path, {"assigned_user_id": "other"})
        self.assertEqual(await self.api("team", "GET", "assigned-tasks"), [])
        self.assertEqual(await self.api("team", "GET", "agenda"), [])
        await self.api("team", "PUT", "assigned-tasks/" + tid + "/status", {"status": "terminee"}, 404)
        self.assertEqual(len(await self.api("other", "GET", "assigned-tasks")), 1)
        await self.api("direction", "PUT", path, {"assigned_user_id": "team"})
        self.assertTrue(any(a["kind"] == "assignment" and a["pending"] and a["key"] != key
                            for a in await self.api("team", "GET", "agenda")))
        await self.api("direction", "PUT", path, {"assigned_user_id": None})
        self.assertEqual(await self.api("team", "GET", "assigned-tasks"), [])

    async def test_contact_with_same_id_is_not_a_grant(self):
        await self.db.contacts.insert_one({"owner_id": "direction", "id": "team", "name": "Contact"})
        contact = await self.api("direction", "POST", "tasks", {"title": "Plan", "responsible_id": "team"})
        self.assertEqual(contact["responsible_name"], "Contact")
        self.assertEqual(await self.api("team", "GET", "assigned-tasks"), [])
        task = await self.api("direction", "POST", "tasks", self.data)
        for field, row in (("responsible_id", contact), ("assigned_user_id", task)):
            result = await self.api("direction", "GET", f"tasks?{field}=team")
            self.assertEqual([t["id"] for t in result], [row["id"]])
        await self.api("direction", "DELETE", "contacts/team")
        self.assertEqual(len(await self.api("team", "GET", "assigned-tasks")), 1)
        await self.api("direction", "PUT", "tasks/" + task["id"], {"responsible_id": "direction"})
        self.assertEqual(await self.api("team", "GET", "assigned-tasks"), [])

    async def test_role_and_disablement_rechecked_for_active_sessions(self):
        task = await self.api("direction", "POST", "tasks", self.data)
        await self.db.users.update_one({"id": "team"}, {"$set": {"role": "viewer"}})
        row, = await self.api("team", "GET", "assigned-tasks")
        self.assertFalse(row["can_update_status"])
        await self.api("team", "PUT", "assigned-tasks/" + task["id"] + "/status", {"status": "terminee"}, 403)
        await self.db.users.update_one({"id": "team"}, {"$set": {"disabled": True}})
        await self.api("team", "GET", "assigned-tasks", status=401)
        self.assertEqual(await task_assignments.received(self.db, "team"), [])
        saved = await self.api("direction", "GET", "tasks/" + task["id"])
        self.assertIsNone(saved["responsible_name"])
        await self.api("direction", "PUT", "tasks/" + task["id"], {"assigned_user_id": "other"})

    async def test_mission_only_and_switch_to_free_text(self):
        path = "projects/" + self.pid
        await self.api("direction", "POST", "tasks", self.data)
        saved = await self.api("direction", "PUT", path, {"mission_user_id": "readonly"})
        self.assertEqual(saved["mission_lead"], "Readonly")
        self.assertEqual(await self.api("readonly", "GET", "assigned-tasks"), [])
        self.assertEqual(await self.api("readonly", "GET", "projects"), [])
        await self.api("readonly", "GET", path, status=404)
        mission, = await self.api("readonly", "GET", "assigned-missions")
        self.assertEqual(mission, {"id": self.pid, "name": "Villa fictive", "target_date": "2027-05-02",
                                   "assigned_at": saved["mission_assigned_at"]})
        self.assertEqual({e["kind"] for e in await self.api("readonly", "GET", "agenda")}, {"mission", "delivery"})
        await self.api("direction", "PUT", path, {"mission_user_id": "other"})
        self.assertEqual(await self.api("readonly", "GET", "assigned-missions"), [])
        await self.api("direction", "PUT", path, {"mission_lead": "Intervenant"})
        self.assertEqual(await self.api("other", "GET", "assigned-missions"), [])
        await self.api("direction", "PUT", path, {"mission_user_id": "team"})
        await self.api("direction", "DELETE", path)
        self.assertEqual(await self.api("team", "GET", "assigned-missions"), [])
