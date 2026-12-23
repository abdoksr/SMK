"""Finance reports use invoice and payment dates independently and preserve all-time balances."""
import asyncio
import os
import secrets
import shutil
import subprocess
import unittest
from unittest.mock import patch

from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin"):
    import analytics
    import auth
    import studio_security


class FinanceReports(unittest.TestCase):
    def setUp(self):
        self.db = AsyncMongoMockClient().finance
        self.a, self.b = str(ObjectId()), str(ObjectId())
        secret = secrets.token_urlsafe(40)
        for ctx in [patch.object(analytics, "db", self.db), patch.object(auth, "db", self.db),
                    patch.dict(os.environ, JWT_SECRET=secret)]:
            ctx.start()
            self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(analytics.analytics_router)
        self.c = TestClient(app, base_url="http://testserver/api/")
        self.addCleanup(self.c.close)
        user = asyncio.run(self.db.users.insert_one({"role": "viewer"}))
        token = asyncio.run(studio_security.issue(self.db, str(user.inserted_id), "finance", secret))
        self.headers = {"Authorization": "Bearer " + token}
        self.period = {"annee": 2026, "mois": 2}
        asyncio.run(self.populate())

    async def populate(self):
        await self.db.projects.insert_many([{"_id": ObjectId(self.a), "nom": "Villa A & B"},
                                             {"_id": ObjectId(self.b), "nom": "Logements"}])
        for project, day, amount, payment in [
            (self.a, "2026-01-01", 100, 40), (self.a, "2026-02-01", 200, 50),
            (self.b, "2026-02-02", 300, 60), ("", "2026-02-03", 400, 70),
        ]:
            doc = await self.db.factures.insert_one(dict(project_id=project, date_emission=day,
                                                         montant_ht=amount, tva_pct=20))
            await self.db.paiements.insert_one(dict(facture_id=str(doc.inserted_id),
                                                     date="2026-02-05", montant=payment))
            await self.db.paiements.insert_one(dict(facture_id=str(doc.inserted_id),
                                                     date="2026-04-03", montant=5))
        for project, category, amount, status in [
            (self.a, "Rokhas", 10, "Payée"), (self.a, "Rokhas", 20, "Impayée"),
            (self.a, "Cahiers de chantier", 50, "Payée"), (self.b, "Déplacements", 25, "Payée"),
            (None, "Google Workspace", 12.5, "Payée"), ("", "ChatGPT", 20.5, "Impayée"),
        ]:
            await self.db.depenses.insert_one(dict(project_id=project, categorie=category,
                statut_paiement=status, montant_ht=amount, tva_pct=20, date="2026-02-20"))
        await self.db.depenses.insert_one(dict(categorie="Taxes", statut_paiement="Payée",
            montant_ht=3, tva_pct=0, date="2026-02-01"))
        await self.db.depenses.insert_one(dict(categorie="Salaires", statut_paiement="Payée",
            montant_ht=70, tva_pct=0, date="2026-04-01"))

    def get_report(self, **params):
        result = self.c.get("rapports", params={**self.period, **params}, headers=self.headers)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def test_cabinet_totals_and_non_allocated_costs(self):
        report = self.get_report()
        self.assertEqual([report[k] for k in ("nb_factures", "chiffre_affaires", "encaisse", "depenses",
            "depenses_ht", "benefice", "a_encaisser", "depenses_sans_projet")],
            [3, 900, 220, 168.6, 141, 759, 960, 42.6])
        overhead = self.get_report(project_id="unassigned")
        self.assertEqual((overhead["depenses"], overhead["encaisse"], overhead["facture_ttc"]),
                         (42.6, 70, 480))
        self.assertEqual(self.get_report(periode="trimestriel")["facture_ttc"], 1200)
        self.assertEqual(self.get_report(periode="annuel")["depenses"], 238.6)

    def test_project_receipts_from_prior_invoices_and_current_payment_status(self):
        report = self.get_report(project_id=self.a)
        self.assertEqual([report[k] for k in ("nb_factures", "chiffre_affaires", "facture_ttc", "encaisse",
                         "depenses_payees", "depenses_impayees", "solde_periode", "a_encaisser")],
                         [1, 200, 240, 90, 72, 24, 18, 260])
        self.assertEqual(report["depenses_par_categorie"], [
            dict(categorie="Cahiers de chantier", nombre=1, ht=50, payees=60, impayees=0, ttc=60),
            dict(categorie="Rokhas", nombre=2, ht=30, payees=12, impayees=24, ttc=36)])
        self.assertEqual(self.get_report(project_id=self.a, mois=3)["depenses_par_categorie"], [])

    def test_one_centime_outstanding_is_preserved_and_overpayment_not_netted(self):
        pid = str(ObjectId())
        asyncio.run(self.db.projects.insert_one({"_id": ObjectId(pid), "nom": "Dossier démo"}))
        for amount in [99.99, 100.50]:
            invoice = asyncio.run(self.db.factures.insert_one(dict(project_id=pid, montant_ht=100,
                tva_pct=0, date_emission="2026-01-05")))
            asyncio.run(self.db.paiements.insert_one(dict(facture_id=str(invoice.inserted_id),
                montant=amount, date="2026-01-13")))
        self.assertEqual(self.get_report(project_id=pid)["a_encaisser"], 0.01)

    def test_pdf_uses_same_filters_and_escapes_labels(self):
        asyncio.run(self.db.depenses.insert_one(dict(project_id=self.a, date="2026-02-10",
            statut_paiement="Payée", categorie="A & B <pièces>", montant_ht=2, tva_pct=0)))
        response = self.c.get("rapports/pdf", params={**self.period, "project_id": self.a}, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))
        if shutil.which("pdftotext"):
            content = subprocess.check_output(["pdftotext", "-", "-"], input=response.content).decode()
            for piece in ("A & B <pièces>", "Villa A & B", "Rokhas", "98,00 DH", "90,00 DH"):
                self.assertIn(piece, content)
            self.assertNotIn("Google Workspace", content)

    def test_read_permissions_and_validation(self):
        for route in ("rapports", "rapports/pdf"):
            self.assertEqual(self.c.get(route).status_code, 401)
            for key in ("mois=0", "mois=13", "periode=abc", "project_id=bad"):
                self.assertEqual(self.c.get(route + "?" + key, headers=self.headers).status_code, 422)
            response = self.c.get(route, params={"project_id": str(ObjectId())}, headers=self.headers)
            self.assertEqual(response.status_code, 404)
        asyncio.run(self.db.depenses.update_one({"project_id": self.a}, {"$set": {"statut_paiement": "?"}}))
        self.assertEqual(self.c.get("rapports", params=self.period, headers=self.headers).status_code, 422)
        self.assertEqual(self.get_report(project_id=self.b)["depenses"], 30)
