"""Needs a disposable MongoDB: SMK_TEST_MONGO_URL=mongodb://localhost:27017 python -m unittest tests.test_numbering
Each test uses a fresh random database and drops it afterwards."""
import asyncio
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from motor.motor_asyncio import AsyncIOMotorClient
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
        for ctx in (patch.object(fin, "db", self.db), patch.object(numbering, "current_year", lambda: 2026)):
            ctx.start()
            self.addCleanup(ctx.stop)
        await numbering.prepare(self.db)

    async def asyncTearDown(self):
        await self.client.drop_database(self.name)
        self.client.close()

    async def facture(self):
        return await fin.create_facture(fin.FactureIn(date_emission="2026-12-01", client_id="c", montant_ht=100), user={})

    async def devis(self):
        return await fin.create_devis(fin.DevisIn(date="2026-12-01", client_id="c", montant_ht=100), user={})

    async def test_deleting_middle_and_last_never_reuses(self):
        a, b, c = [await self.facture() for _ in range(3)]
        self.assertEqual([x["numero"] for x in (a, b, c)], ["FA-2026-001", "FA-2026-002", "FA-2026-003"])
        await fin.delete_facture(b["id"], user={})
        self.assertEqual((await self.facture())["numero"], "FA-2026-004")
        last = await self.facture()
        await fin.delete_facture(last["id"], user={})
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

    async def test_unique_index_on_clean_data(self):
        await self.facture()
        with self.assertRaises(DuplicateKeyError):
            await self.db.factures.insert_one({"numero": "FA-2026-001"})
        await self.db.factures.insert_many([{"montant_ht": 1}, {"montant_ht": 2}])

    async def test_existing_duplicates_are_reported_not_renumbered(self):
        db = self.client[self.name + "_dup"]
        self.addAsyncCleanup(self.client.drop_database, self.name + "_dup")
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
