"""Exercise SMK expenses against a new disposable database via real Finance sessions."""
import asyncio
import os
import secrets
import shutil
import subprocess
import unittest
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import httpx
from bson import ObjectId
from fastapi import FastAPI
from motor.motor_asyncio import AsyncIOMotorClient
from PIL import Image
from cryptography.fernet import Fernet
from pymongo import MongoClient

import backup

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin"):
    import analytics
    import auth
    import billing
    import expenses
    import routes
    import studio_finance
    import studio_security


@unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL required")
class ExpenseAPI(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        mongo = AsyncIOMotorClient(os.environ["SMK_TEST_MONGO_URL"])
        self.addCleanup(mongo.close)
        self.db = mongo["smk_expense_test_" + uuid4().hex]
        self.addAsyncCleanup(mongo.drop_database, self.db.name)
        secret = secrets.token_urlsafe(40)
        self.owner = {"email": "test@example.org", "id": "test"}
        for ctx in (patch.dict(os.environ, JWT_SECRET=secret, ADMIN_EMAIL=self.owner["email"],
                               FOUNDER_EMAIL=self.owner["email"], DB_NAME="fin", DB_NAME_ORG="org"),
                    patch.object(routes, "db", self.db), patch.object(analytics, "db", self.db),
                    patch.object(auth, "db", self.db)):
            ctx.start()
            self.addCleanup(ctx.stop)
        await billing.prepare(self.db)
        app = FastAPI()
        app.include_router(routes.router)
        app.include_router(analytics.analytics_router)
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://example.org/api/")
        self.addAsyncCleanup(self.http.aclose)
        for role in ("admin", "viewer"):
            uid = (await self.db.users.insert_one({"role": role})).inserted_id
            token = await studio_security.issue(self.db, str(uid), "finance", secret)
            setattr(self, role, {"Authorization": "Bearer " + token})
        self.pid = str((await self.db.projects.insert_one({"nom": "Villa Test", "org_project_key": "test:v"})).inserted_id)
        self.charge = dict(date="2026-12-31", categorie="Rokhas", project_id=self.pid,
                           statut_paiement="Payée", montant_ht=100.05, tva_pct=20, date_reglement="2027-01-02")

    async def api(self, method, path, body=None, status=200, headers=None, upload=None):
        kwargs = {"content": upload} if upload is not None else {"json": body}
        response = await self.http.request(method, path, headers=self.admin if headers is None else headers, **kwargs)
        self.assertEqual(response.status_code, status, response.content[:200])
        if response.headers["content-type"].startswith("application/"):
            if "json" not in response.headers["content-type"]:
                return response
        return response.json()

    async def test_cash_and_accrual_cross_year_and_pdf(self):
        await self.api("POST", "depenses", self.charge)
        for period in ("mensuel", "trimestriel", "annuel"):
            jan = await self.api("GET", f"rapports?annee=2027&mois=1&periode={period}&project_id={self.pid}")
            dec = await self.api("GET", f"rapports?annee=2026&mois=12&periode={period}")
            self.assertEqual((dec["depenses_ht"], dec["depenses"], dec["depenses_payees"], dec["solde_periode"]),
                             (100.05, 120.06, 0, 0))
            self.assertEqual((jan["depenses_ht"], jan["depenses"], jan["depenses_payees"], jan["solde_periode"]),
                             (0, 0, 120.06, -120.06))
            self.assertEqual(jan["depenses_par_categorie"][0], dict(categorie="Rokhas", nombre=0, ht=0,
                                                                      ttc=0, payees=120.06, impayees=0))
        cash = await self.api("GET", "tresorerie?annee=2027&mois=1")
        self.assertEqual(cash["mensuel"][0]["sorties"], 120.06)
        self.assertEqual(cash["quotidien"][1]["sorties"], 120.06)
        self.assertEqual((await self.api("GET", "tresorerie?annee=2026"))["mensuel"][11]["sorties"], 0)
        self.assertEqual((await self.api("GET", "comptabilite?annee=2026"))["resultat"]["depenses_ht"], 100.05)
        self.assertEqual((await self.api("GET", "comptabilite?annee=2027"))["resultat"]["depenses_ht"], 0)
        self.assertEqual((await studio_finance.ledger(self.db, self.owner, month="2026-12"))["paid"], 0)
        org = await studio_finance.ledger(self.db, self.owner, "v", "2027-01")
        self.assertEqual(org["lines"], [("2027-01-02", "paid", "Rokhas", Decimal("120.06"), None)])
        self.assertEqual(org["net"], Decimal("-120.06"))
        pdf = await self.api("GET", "rapports/pdf?annee=2027&mois=1")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        if shutil.which("pdftotext"):
            text = subprocess.check_output(["pdftotext", "-", "-"], input=pdf.content).decode()
            for value in ("Rokhas", "120,06 DH", "-120,06 DH", "Décaissé TTC", "Engagé TTC"):
                self.assertIn(value, text)

    async def test_cash_dashboard_and_months(self):
        year = date.today().year
        await self.api("POST", "depenses", dict(self.charge, date=f"{year}-01-30", date_reglement=f"{year}-02-10"))
        dash = await self.api("GET", "dashboard")
        self.assertEqual([row["tresorerie"] for row in dash["tresorerie_evolution"][:2]], [0, -120.06])
        self.assertEqual(dash["ca_depenses"][0]["depenses"], 100.05)
        self.assertEqual(dash["ca_depenses"][1]["depenses"], 0)

    async def test_history_and_partial_client_compatibility(self):
        old = dict(self.charge)
        del old["date_reglement"]
        result = await self.db.depenses.insert_one(dict(old))
        path = f"depenses/{result.inserted_id}"
        report = await self.api("GET", "rapports?annee=2026&mois=12")
        self.assertEqual((report["depenses_payees"], report["reglements_sans_date"]), (120.06, 1))
        self.assertNotIn("date_reglement", await self.db.depenses.find_one({}))
        await self.api("PUT", path, self.charge)
        edited = await self.api("PUT", path, dict(old, description="Ajout après coup"))
        self.assertEqual(edited["date_reglement"], "2027-01-02")
        await self.api("PUT", path, dict(old, date_reglement=""), 422)
        paid = await self.api("POST", "depenses", old)
        self.assertEqual(paid["date_reglement"], paid["date"])
        await self.api("POST", "depenses", dict(self.charge, date_reglement="2027-02-29"), 422)
        await self.api("POST", "depenses", dict(self.charge, statut_paiement="Impayée"), 422)
        await self.api("POST", "depenses", dict(self.charge, project_id=str(ObjectId())), 422)
        await self.api("PUT", path, dict(old, statut_paiement="Impayée"))
        self.assertEqual((await self.api("GET", "rapports?annee=2027&mois=1"))["depenses_payees"], 0)
        self.assertEqual((await self.api("GET", "rapports?annee=2026&mois=12"))["depenses_impayees"], 120.06)

    async def test_receipts_binary_metadata_auth_races_and_integrity(self):
        did = (await self.api("POST", "depenses", self.charge))["id"]
        path = "depenses/" + did + "/justificatif"
        img = BytesIO()
        Image.new("RGB", (8, 8), "white").save(img, "PNG")
        png = img.getvalue()
        h = {**self.admin, "X-File-Name": "Re%C3%A7u.png"}
        for role, code in [({}, 401), (self.viewer, 403)]:
            await self.api("GET", path, status=code, headers=role)
            await self.api("POST", path, status=code, headers=role, upload=png)
        for name, content, code in [("a.pdf", png, 422), ("a.png", b"", 422), ("a.jpg", b"x", 422),
                                    ("..%2Fevil.png", png, 422), ("a.dwg", b"AC10", 422),
                                    ("a.png", png + bytes(expenses.MAX_RECEIPT), 413)]:
            await self.api("POST", path, status=code, headers={**self.admin, "X-File-Name": name}, upload=content)
        meta, retry = await asyncio.gather(*(self.api("POST", path, headers=h, upload=png) for _ in range(2)))
        self.assertEqual(meta, retry)
        self.assertNotIn("content", meta)
        self.assertEqual(meta["name"], "Reçu.png")
        await self.api("POST", path, status=409, headers={**self.admin, "X-File-Name": "b.png"}, upload=png)
        await self.api("DELETE", "depenses/" + did, status=409)
        self.assertNotIn("justificatif", (await self.api("GET", "depenses", headers=self.viewer))[0])
        self.assertEqual((await self.api("GET", "depenses"))[0]["justificatif"], meta)
        self.assertEqual((await self.api("PUT", "depenses/" + did, self.charge))["justificatif"], meta)
        result = await self.api("GET", path)
        self.assertIn("attachment", result.headers["Content-Disposition"])
        self.assertIn("no-store", result.headers["Cache-Control"])
        self.assertEqual(result.content, png)
        self.assertEqual((await self.api("GET", "rapports?annee=2026&mois=12"))["depenses"], 120.06)
        await self.db.depenses.update_one({}, {"$set": {"justificatif.content": b"corrompu"}})
        await self.api("GET", path, status=409)

    async def test_series_no_implicit_charge_or_double_entry(self):
        did = (await self.api("POST", "depenses", self.charge))["id"]
        days = ["2027-01-31", "2027-02-28", "2027-03-31"]
        schedule = dict(depense_id=did, request_id=str(uuid4()), echeances=days)
        for values in ([], days + days, ["2027-02-29"], ["2026-12-31"]):
            await self.api("POST", "depense-series", dict(schedule, echeances=values), 422)
        await self.api("POST", "depense-series", schedule, 403, self.viewer)
        await self.api("GET", "depense-series", status=403, headers=self.viewer)
        results = await asyncio.gather(*(self.api("POST", "depense-series", schedule) for _ in range(2)))
        self.assertEqual(len(await self.api("GET", "depense-series")), 1)
        self.assertEqual(len(await self.api("GET", "depenses")), 1)
        self.assertEqual((await self.api("GET", "rapports?annee=2027&mois=1"))["depenses"], 0)
        path = "depense-series/" + results[0]["id"]
        body = dict(echeance=days[0], depense=dict(self.charge, date=days[0], montant_ht=18, date_reglement=None,
                                                 statut_paiement="Impayée"))
        await self.api("POST", path + "/confirmer", body, 403, self.viewer)
        confirmed = await asyncio.gather(*(self.api("POST", path + "/confirmer", body) for _ in range(4)))
        self.assertEqual(len({row["id"] for row in confirmed}), 1)
        self.assertEqual(len(await self.api("GET", "depenses")), 2)
        self.assertEqual((await self.api("GET", "rapports?annee=2027&mois=1"))["depenses_impayees"], 21.6)
        await self.api("POST", path + "/confirmer", dict(body, depense=dict(body["depense"], montant_ht=33)), 409)
        await self.api("POST", path + "/ignorer", {"echeance": days[0]}, 409)
        await self.api("POST", path + "/ignorer", {"echeance": days[1]})
        await self.api("POST", path + "/confirmer", dict(body, echeance=days[1]), 409)
        self.assertEqual((await self.api("GET", "depense-series"))[0]["echeances"], [days[2]])

    async def test_budget_twelve_categories_preserve_legacy_months(self):
        grid = await self.api("GET", "budget/2027", headers=self.viewer)
        self.assertEqual(len(grid["depenses"]), 12)
        self.assertEqual(await self.db.budget.count_documents({}), 0)
        await self.db.budget.insert_one({"_id": "budget-2027", "depenses": {"Salaires": [3] * 12, "Divers": [5] * 12}})
        actual = await self.api("GET", "budget/2027")
        self.assertEqual(actual["depenses"]["Salaires"], [3] * 12)
        self.assertEqual(actual["depenses"]["Rokhas"], [0] * 12)
        await self.api("PUT", "budget/2027", {"depenses": {"Rokhas": [5] * 11}}, 422)
        await self.api("PUT", "budget/2027", {"depenses": {"Rokhas": [5] * 12}}, 403, self.viewer)
        edited = await self.api("PUT", "budget/2027", {"depenses": {"Rokhas": [5] * 12}})
        self.assertEqual(edited["depenses"]["Divers"], [5] * 12)
        self.assertEqual(edited["depenses"]["Rokhas"], [5] * 12)
        await self.api("POST", "depenses", self.charge)
        comp = await self.api("GET", "budget-comparaison/2026")
        self.assertEqual((comp["depenses"]["reel"], comp["depenses_ht"], comp["benefice"]["reel"]),
                         (120.06, 100.05, -100.05))

    async def test_encrypted_restore_preserves_dates_receipt_and_pending_series(self):
        did = (await self.api("POST", "depenses", self.charge))["id"]
        img = BytesIO()
        Image.new("RGB", (8, 8), "white").save(img, "JPEG")
        h = {**self.admin, "X-File-Name": "preuve.jpg"}
        receipt = await self.api("POST", f"depenses/{did}/justificatif", headers=h, upload=img.getvalue())
        schedule = dict(depense_id=did, request_id=str(uuid4()), echeances=["2027-02-01"])
        await self.api("POST", "depense-series", schedule)

        def round_trip():
            with MongoClient(os.environ["SMK_TEST_MONGO_URL"]) as client, TemporaryDirectory() as tmp:
                finance = client[self.db.name]
                sources = {"finance": finance, "org": client[self.db.name + "_org"]}
                targets = {name: client[self.db.name + "_r_" + name] for name in sources}
                try:
                    path = Path(tmp) / "test.smkbackup"
                    key = Fernet.generate_key()
                    backup.save(sources, path, key)
                    backup.restore(targets, path, key)
                    restored = targets["finance"]
                    row = restored.depenses.find_one({"_id": ObjectId(did)})
                    self.assertEqual(row["date_reglement"], self.charge["date_reglement"])
                    self.assertEqual(row["justificatif"], {**receipt, "content": img.getvalue()})
                    self.assertEqual(restored.depense_series.find_one(), finance.depense_series.find_one())
                finally:
                    for db in targets.values():
                        client.drop_database(db.name)

        await asyncio.to_thread(round_trip)
