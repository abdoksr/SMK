import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from pydantic import ValidationError
from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org


class Details(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.user = {"id": "a", "email": "studio@example.org"}
        db = AsyncMongoMockClient()
        for ctx in (patch.object(org, "db", db.org), patch.object(org, "finance_db", db.finance),
                    patch.dict(os.environ, FOUNDER_EMAIL=self.user["email"], ADMIN_EMAIL=self.user["email"])):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.p = await org.create_project(org.ProjectBody(name="Villa", start_date="2026-12-01",
                   land_title="123/A", target_date="2027-02-01"), self.user)

    async def test_update_and_clear(self):
        p = await org.update_project(self.p["id"], org.ProjectUpdate(mission_lead="Architecte",
            land_area="128,5", fees_mad="14500,50", client_address="B", address="A",
            target_date="2027-03-01"), self.user)
        self.assertEqual((p["fees_mad"], p["land_area"], p["land_title"]), ("14500.50", "128.50", "123/A"))
        self.assertEqual((p["mission_lead"], p["client_address"], p["address"]), ("Architecte", "B", "A"))
        fin = await org.finance_db.projects.find_one({})
        self.assertEqual(fin["date_fin_prevue"], "2027-03-01")
        self.assertFalse({"land_title", "fees_mad", "client_address"} & fin.keys())
        p = await org.update_project(p["id"], org.ProjectUpdate(fees_mad=""), self.user)
        self.assertEqual(p["fees_mad"], "")

    async def test_validation(self):
        for bad in ({"name":" "}, {"land_area":"0,00"}, {"fees_mad":"-2"}, {"fees_mad":"0.001"}):
            with self.assertRaises(ValidationError):
                org.ProjectUpdate(**bad)
        for bad in ({"target_date":"2026-11-30"}, {"start_date":"2027-02-30"}):
            with self.assertRaises(HTTPException) as err:
                await org.update_project(self.p["id"], org.ProjectUpdate(**bad), self.user)
            self.assertEqual(err.exception.status_code, 422)

    async def test_other_user_cannot_edit(self):
        with self.assertRaises(HTTPException) as err:
            await org.update_project(self.p["id"], org.ProjectUpdate(mission_lead="X"), {"id":"b"})
        self.assertEqual(err.exception.status_code, 404)
