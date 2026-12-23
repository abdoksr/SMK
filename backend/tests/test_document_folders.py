"""Project filing, including legacy documents and interrupted uploads."""
import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from mongomock_motor import AsyncMongoMockClient
from pydantic import ValidationError

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org


class DocumentFolders(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.user = {"id": "owner"}
        self.db = AsyncMongoMockClient()["test_folders"]
        context = patch.object(org, "db", self.db)
        context.start()
        self.addCleanup(context.stop)
        await self.db.projects.insert_many([
            {"id": "test", "owner_id": "owner"},
            {"id": "private", "owner_id": "other"},
        ])

    async def create(self, **kwargs):
        body = org.DocumentBody(**{"title": "Test", "project_id": "test", **kwargs})
        return await org.create_document(body, self.user)

    async def test_classification_is_read_only_for_legacy_rows(self):
        expected = {
            "plan_cadastral": "admin", "cin": "admin", "titre_foncier": "admin",
            "contrat_signe": "contracts", "contrat_legalise": "contracts", "contrat_vise": "contracts",
            "plan": "aps", "dwg": "aps", "esquisse": "aps", "maquette_3d": "3d",
            "permis": "authorization", "planche_autorisation": "authorization",
            "plan_execution": "execution", "pv_chantier": "site", "legacy": "other",
        }
        await self.db.documents.insert_many([
            {"owner_id": "owner", "project_id": "test", "category": key} for key in expected
        ])
        rows = await org.list_documents(project_id="test", user=self.user)
        self.assertEqual({r["category"]: r["folder"] for r in rows}, expected)
        self.assertEqual(await self.db.documents.count_documents({"folder": {"$exists": True}}), 0)

    async def test_move_is_scoped_and_preserves_category_status_and_file(self):
        item = await self.create(category="dwg", version="V2", status="valide")
        key = {"id": item["id"]}
        await self.db.documents.update_one(key, {"$set": {"attachment": {"name": "plan.dwg"}}})
        change = org.DocumentUpdate(folder="execution")
        with self.assertRaises(HTTPException) as err:
            await org.update_document(item["id"], change, {"id": "other"})
        self.assertEqual(err.exception.status_code, 404)
        doc = await org.update_document(item["id"], change, self.user)
        self.assertEqual((doc["category"], doc["status"], doc["version"], doc["folder"],
                          doc["attachment"]["name"]), ("dwg", "valide", "V2", "execution", "plan.dwg"))
        updated = await org.update_document(item["id"], org.DocumentUpdate(comment="Ok"), self.user)
        self.assertEqual(updated["folder"], "execution")

    async def test_invalid_project_and_folder_refused(self):
        with self.assertRaises(ValidationError):
            org.DocumentBody(title="A", folder="../sites")
        for values in ({"project_id": "private"}, {"project_id": None, "category": "contrat_signe"},
                       {"project_id": None, "folder": "3d"}):
            with self.assertRaises(HTTPException):
                await self.create(**values)
        item = await self.create(category="plan")
        with self.assertRaises(HTTPException):
            await org.update_document(item["id"], org.DocumentUpdate(project_id="private"), self.user)

    async def test_pending_attachment_preserves_previous_and_other_folders(self):
        first = await self.create(status="valide")
        other = await self.create(folder="execution")
        pending = await self.create(folder="aps", awaiting_file=True)
        await org.complete_document_upload(pending["id"], self.user)
        self.assertEqual((await self.db.documents.find_one({"id": first["id"]}))["status"], "valide")
        await self.db.documents.update_one({"id": pending["id"]}, {"$set": {"attachment": {"name": "v2.dwg"}}})
        await org.complete_document_upload(pending["id"], self.user)
        self.assertEqual((await self.db.documents.find_one({"id": first["id"]}))["status"], "obsolete")
        self.assertEqual((await self.db.documents.find_one({"id": other["id"]}))["status"], "brouillon")
        self.assertFalse((await self.db.documents.find_one({"id": pending["id"]}))["awaiting_file"])

    async def test_late_retry_cannot_supersede_newer_document(self):
        pending = await self.create(awaiting_file=True)
        newer = await self.create()
        await self.db.documents.update_one({"id": pending["id"]}, {"$set": {"attachment": {"name": "v1.dwg"}}})
        await org.complete_document_upload(pending["id"], self.user)
        self.assertEqual((await self.db.documents.find_one({"id": pending["id"]}))["status"], "obsolete")
        self.assertEqual((await self.db.documents.find_one({"id": newer["id"]}))["status"], "brouillon")
