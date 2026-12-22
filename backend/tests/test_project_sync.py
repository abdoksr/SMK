"""From backend: python -m unittest discover -s tests -p test_project_sync.py
Requires mongomock-motor in the test environment only.
"""
import os
import unittest
from unittest.mock import patch, AsyncMock, Mock

from fastapi import HTTPException
from mongomock_motor import AsyncMongoMockClient
from pymongo.errors import ConnectionFailure

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org
    import routes as fin


class ProjectSync(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncMongoMockClient()
        self.user = {"id": "owner", "email": "owner@example.org"}
        for ctx in (
            patch.dict(os.environ, DB_NAME="finance", DB_NAME_ORG="org", FOUNDER_EMAIL=self.user["email"],
                       ADMIN_EMAIL=self.user["email"], SMK_LINK_STUDIO_ACCOUNTS="false"),
            patch.object(org, "db", client.org), patch.object(org, "finance_db", client.finance),
            patch.object(fin, "db", client.finance),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        await fin.db.projects.create_index("org_project_key", unique=True, sparse=True)

    async def create(self, user=None):
        return await org.create_project(org.ProjectBody(name="Villa", client_name="Client A"), user or self.user)

    async def test_create_update_retry_archive(self):
        p = await self.create()
        self.assertFalse(p["finance_pending"])
        row, = await fin.list_projects(self.user)
        self.assertEqual(row["org_client_name"], "Client A")
        cid = str((await fin.db.clients.insert_one({"raison_sociale": "Client A"})).inserted_id)
        await fin.update_project(row["id"], fin.ProjectIn(nom="Wrong", type_projet="Wrong",
                                 client_id=cid, budget_previsionnel=32000), self.user)
        await fin.create_facture(fin.FactureIn(date_emission="2026-12-01", client_id=cid,
                                 project_id=row["id"], montant_ht=5000), self.user)
        await org.update_project(p["id"], org.ProjectUpdate(name="Villa 2", status="en_cours",
                                 target_date="2027-02-01"), self.user)
        await org.retry_project_sync(p["id"], self.user)
        await org.project_sync.publish(org.db, fin.db, p, self.user)  # stale event
        updated, = await fin.list_projects(self.user)
        self.assertEqual((updated["nom"], updated["statut"], updated["date_fin_prevue"]),
                         ("Villa 2", "En cours", "2027-02-01"))
        self.assertEqual((updated["id"], updated["budget_previsionnel"], updated["ca_facture"],
                          updated["client_id"]), (row["id"], 32000, 5000, cid))
        with self.assertRaises(HTTPException):
            await fin.delete_project(row["id"], self.user)
        await org.delete_project(p["id"], self.user)
        archived, = await fin.list_projects(self.user)
        self.assertEqual(archived["statut"], "Archivé")
        self.assertEqual(archived["ca_facture"], 5000)

    async def test_unlinked_clients_and_duplicate_names(self):
        await self.create()
        await self.create()
        rows = await fin.list_projects(self.user)
        self.assertEqual(len(rows), 2)
        with self.assertRaises(HTTPException):
            await fin.create_devis(fin.DevisIn(date="2026-12-01", client_id="other",
                                   project_id=rows[0]["id"]), self.user)
        self.assertEqual(await fin.db.devis.count_documents({}), 0)

    async def test_isolation(self):
        await self.create({"id": "other", "email": "other@example.org"})
        with patch.dict(os.environ, ADMIN_EMAIL="other@example.org"):
            await self.create()
        self.assertEqual(await fin.db.projects.count_documents({}), 0)
        p = await self.create()
        with self.assertRaises(HTTPException):
            await org.retry_project_sync(p["id"], {"id": "other", "email": "other@example.org"})

    async def test_recover_from_outage(self):
        offline = Mock()
        offline.projects.update_one = AsyncMock(side_effect=ConnectionFailure())
        with patch.object(org, "finance_db", offline):
            p = await self.create()
        self.assertTrue(p["finance_pending"])
        await org.retry_project_sync(p["id"], self.user)
        self.assertFalse((await org.get_project(p["id"], self.user))["finance_pending"])
        self.assertEqual(await fin.db.projects.count_documents({}), 1)

    async def test_explicit_client_creation(self):
        await self.create()
        row, = await fin.list_projects(self.user)
        self.assertEqual(await fin.db.clients.count_documents({}), 0)
        choice = fin.ProjectIn(nom="Villa", type_projet="Architecture", client_id="new_from_org")
        saved = await fin.update_project(row["id"], choice, self.user)
        client = await fin.db.clients.find_one({})
        self.assertEqual(client["raison_sociale"], "Client A")
        self.assertEqual(saved["client_id"], str(client["_id"]))
        with self.assertRaises(HTTPException):
            await fin.update_project(row["id"], choice.model_copy(update={"client_id": "new_from_org"}), self.user)
        self.assertEqual(await fin.db.clients.count_documents({}), 1)

    async def test_existing_projects_untouched(self):
        await org.db.projects.insert_one({"id": "old", "name": "Villa", "owner_id": "owner"})
        await org.update_project("old", org.ProjectUpdate(name="Villa 2"), self.user)
        self.assertEqual(await fin.db.projects.count_documents({}), 0)
