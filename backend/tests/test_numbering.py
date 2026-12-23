"""Needs a disposable MongoDB: SMK_TEST_MONGO_URL=mongodb://localhost:27017 python -m unittest tests.test_numbering
Each test uses a fresh random database and drops it afterwards."""
import asyncio
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import numbering
    import routes as fin

URL = os.getenv("SMK_TEST_MONGO_URL")


@unittest.skipUnless(URL, "SMK_TEST_MONGO_URL not set")
class Numbering(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncIOMotorClient(URL)
        self.name = "smk_numbering_test_" + uuid4().hex[:8]
        self.db = self.client[self.name]
        self.extra = []
        for ctx in (patch.object(fin, "db", self.db), patch.object(numbering, "current_year", lambda: 2026)):
            ctx.start()
            self.addCleanup(ctx.stop)
        await numbering.prepare(self.db)
        await fin.billing.prepare(self.db)

    async def asyncTearDown(self):
        for name in [self.name, *self.extra]:
            await self.client.drop_database(name)
        self.client.close()

    def scratch(self, suffix):
        self.extra.append(self.name + suffix)
        return self.client[self.name + suffix]

    async def client_id(self):
        customer = ObjectId("5" * 24)
        await fin.db.clients.update_one({"_id": customer}, {"$setOnInsert": {"raison_sociale": "Essai"}}, upsert=True)
        return str(customer)

    async def removed_before_upgrade(self, fid, user):
        # A previous release could delete invoices. Reproduce that data shape
        # directly on this disposable database, without reopening the API.
        with self.assertRaises(HTTPException) as blocked:
            await fin.delete_facture(fid, user=user)
        self.assertEqual(blocked.exception.status_code, 409)
        self.assertTrue(await fin.db.factures.find_one({"_id": ObjectId(fid)}))
        await fin.db.factures.delete_one({"_id": ObjectId(fid)})

    async def facture(self):
        return await fin.create_facture(fin.FactureIn(date_emission="2026-12-01", client_id=await self.client_id(), montant_ht=100), user={})

    async def devis(self):
        return await fin.create_devis(fin.DevisIn(date="2026-12-01", client_id=await self.client_id(), montant_ht=100), user={})

    async def test_deleting_middle_and_last_never_reuses(self):
        a, b, c = [await self.facture() for _ in range(3)]
        self.assertEqual([x["numero"] for x in (a, b, c)], ["FA-2026-001", "FA-2026-002", "FA-2026-003"])
        await self.removed_before_upgrade(b["id"], user={})
        self.assertEqual((await self.facture())["numero"], "FA-2026-004")
        last = await self.facture()
        await self.removed_before_upgrade(last["id"], user={})
        self.assertEqual((await self.facture())["numero"], "FA-2026-006")
        d = await self.devis()
        await fin.delete_devis(d["id"], user={})
        self.assertEqual((await self.devis())["numero"], "DEV-2026-002")

    async def test_concurrent_creations_are_unique(self):
        rows = await asyncio.gather(*[self.facture() for _ in range(40)], *[self.devis() for _ in range(20)])
        fa = sorted(r["numero"] for r in rows if r["numero"].startswith("FA"))
        dev = sorted(r["numero"] for r in rows if r["numero"].startswith("DEV"))
        self.assertEqual(fa, [f"FA-2026-{i:03d}" for i in range(1, 41)])
        self.assertEqual(dev, [f"DEV-2026-{i:03d}" for i in range(1, 21)])

    async def test_initialised_from_existing_numbers(self):
        await self.db.factures.insert_many([{"numero": n} for n in
                                            ("FA-2026-007", "FA-2026-012", "FA-2025-099", "test", "FA-2026-x")])
        await self.db.devis.insert_one({"numero": "DEV-2026-1000"})
        self.assertEqual((await self.facture())["numero"], "FA-2026-013")
        self.assertEqual((await self.devis())["numero"], "DEV-2026-1001")
        await self.db[numbering.COUNTERS].update_one({"_id": "FA-2026"}, {"$set": {"seq": 20}})
        self.assertEqual((await self.facture())["numero"], "FA-2026-021")

    async def test_year_change_starts_new_series(self):
        self.assertEqual((await self.facture())["numero"], "FA-2026-001")
        with patch.object(numbering, "current_year", lambda: 2027):
            self.assertEqual((await self.facture())["numero"], "FA-2027-001")
            self.assertEqual((await self.devis())["numero"], "DEV-2027-001")
        self.assertEqual((await self.facture())["numero"], "FA-2026-002")

    async def upgrade_then_delete_last(self, prefix, name, create, delete):
        db = self.scratch("_" + prefix.lower())
        await db[name].insert_many([{"numero": f"{prefix}-2026-004"}, {"numero": f"{prefix}-2026-005"}])
        await numbering.prepare(db)
        last = await db[name].find_one({"numero": f"{prefix}-2026-005"})
        with patch.object(fin, "db", db):
            await delete(str(last["_id"]), user={})
            self.assertEqual((await create())["numero"], f"{prefix}-2026-006")

    async def test_upgrade_then_delete_last_facture(self):
        await self.upgrade_then_delete_last("FA", "factures", self.facture, self.removed_before_upgrade)

    async def test_upgrade_then_delete_last_devis(self):
        await self.upgrade_then_delete_last("DEV", "devis", self.devis, fin.delete_devis)

    async def test_seed_keeps_higher_counters(self):
        await self.db.factures.insert_one({"numero": "FA-2026-005"})
        await self.db.devis.insert_one({"numero": "DEV-2025-009"})
        await self.db[numbering.COUNTERS].insert_one({"_id": "FA-2026-x", "seq": 0})
        await self.db[numbering.COUNTERS].update_one({"_id": "FA-2026"}, {"$set": {"seq": 20}}, upsert=True)
        await numbering.prepare(self.db)
        await fin.billing.prepare(self.db)
        counters = {r["_id"]: r["seq"] async for r in self.db[numbering.COUNTERS].find()}
        self.assertEqual(counters["FA-2026"], 20)
        self.assertEqual(counters["DEV-2025"], 9)
        self.assertEqual((await self.facture())["numero"], "FA-2026-021")

    async def test_unique_index_on_clean_data(self):
        await self.facture()
        with self.assertRaises(DuplicateKeyError):
            await self.db.factures.insert_one({"numero": "FA-2026-001"})
        await self.db.factures.insert_many([{"montant_ht": 1}, {"montant_ht": 2}])

    async def test_existing_duplicates_are_reported_not_renumbered(self):
        db = self.scratch("_dup")
        await db.factures.insert_many([{"numero": "FA-2026-003"}, {"numero": "FA-2026-003"}])
        await db.devis.insert_one({"numero": "DEV-2026-001"})
        found = await numbering.prepare(db)
        self.assertEqual(found, {"factures": [("FA-2026-003", 2)]})
        indexes = {i["name"] async for i in db.factures.list_indexes()}
        self.assertNotIn(numbering.INDEX, indexes)
        self.assertIn(numbering.INDEX, {i["name"] async for i in db.devis.list_indexes()})
        self.assertEqual(await db.factures.count_documents({"numero": "FA-2026-003"}), 2)
        with patch.object(fin, "db", db):
            self.assertEqual((await self.facture())["numero"], "FA-2026-004")
        with patch.dict(os.environ, SMK_REQUIRE_UNIQUE_NUMBERS="true"), self.assertRaises(RuntimeError):
            await numbering.prepare(db)


if __name__ == "__main__":
    unittest.main()
