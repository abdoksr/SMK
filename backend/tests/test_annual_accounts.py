"""Annual accounts and estimates must reconcile with every studio expense."""
import asyncio
from datetime import date
import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin"):
    import analytics
    import routes


class AnnualAccounts(unittest.TestCase):
    def setUp(self):
        self.db = AsyncMongoMockClient().studio
        for module in (analytics, routes):
            ctx = patch.object(module, "db", self.db)
            ctx.start()
            self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(analytics.analytics_router)
        app.dependency_overrides[analytics.get_current_user] = lambda: {"role": "viewer"}
        self.client = TestClient(app, base_url="http://testserver/api/")
        self.addCleanup(self.client.close)
        # Fictional settings for testing the arithmetic, unrelated to actual tax rates.
        asyncio.run(self.db.settings.insert_one(dict(
            _id="global", is_tranche1_taux=10, is_tranche1_max=100,
            is_tranche2_taux=20, is_tranche2_max=200, is_tranche3_taux=30)))

    def read(self, path, **params):
        response = self.client.get(path, params={"annee": 2026, **params})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def invoice(self, amount, day="2026-04-01", tva=0):
        doc = dict(numero="FA-TEST", date_emission=day, montant_ht=amount, tva_pct=tva)
        return str(asyncio.run(self.db.factures.insert_one(doc)).inserted_id)

    def test_studio_and_unknown_categories_reconcile_once(self):
        self.invoice(300)
        self.invoice(1000, "2025-04-01")
        categories = ["Salaires", "Déplacements", "Fournisseurs", "Logiciels", "Marketing",
                      "Charges diverses", "Rokhas", "Cahiers de chantier", "Taxes", "Google Workspace",
                      "ChatGPT", "Autres abonnements", "Photogrammétrie", None, "  ", " Rokhas "]
        rows = [dict(montant_ht=1.25, tva_pct=20, categorie=category, date="2026-04-02",
                     statut_paiement="Payée" if i % 2 else "Impayée") for i, category in enumerate(categories)]
        rows.append(dict(montant_ht=500, tva_pct=0, categorie="Taxes", date="2025-12-31", statut_paiement="Payée"))
        asyncio.run(self.db.depenses.insert_many(rows))

        data = self.read("comptabilite")
        result = data["resultat"]
        self.assertEqual(result["chiffre_affaires"], 300)
        self.assertEqual(result["charges_externes"], 5)
        self.assertEqual(result["charges_personnel"], 1.25)
        self.assertEqual(result["charges_diverses"], 1.25)
        self.assertEqual(result["charges_autres"], 12.5)
        self.assertEqual(result["depenses_ht"], 20)
        self.assertEqual(result["resultat_net"], 280)
        self.assertEqual(data["depenses_journal"][3]["montant"], 24)
        self.assertEqual(data["bilan"]["passif"]["dettes_fournisseurs"], 12)
        detail = {row["categorie"]: row["ht"] for row in result["depenses_par_categorie"]}
        self.assertEqual(detail["Rokhas"], 2.5)
        self.assertEqual(detail["Sans catégorie"], 2.5)
        self.assertEqual(detail["Photogrammétrie"], 1.25)
        report = self.read("rapports", periode="annuel")
        self.assertEqual(detail, {r["categorie"]: r["ht"] for r in report["depenses_par_categorie"]})
        self.assertEqual(result["resultat_net"], report["benefice"])
        estimate = self.read("fiscalite")
        self.assertEqual(estimate["is"]["resultat_net"], 280)
        self.assertEqual(estimate["is"]["montant"], 54)
        self.assertEqual(estimate["tva"]["total_deductible"], 4)

    def test_centime_balance_is_visible_across_pages(self):
        year = date.today().year
        key = self.invoice(5, f"{year}-01-01")
        asyncio.run(self.db.paiements.insert_one(dict(facture_id=key, date=f"{year}-01-02", montant=4.99)))
        self.assertEqual(self.read("dashboard")["kpi"]["a_encaisser"], .01)
        self.assertEqual(self.read("creances-dettes")["total_creances"], .01)
        data = self.read("comptabilite", annee=year)
        self.assertEqual(data["bilan"]["actif"]["creances_clients"], .01)
        self.assertEqual(data["recettes"][0]["montant"], 4.99)

    def test_rounding_at_document_level_and_losses(self):
        self.invoice(.05, tva=10)
        estimate = self.read("fiscalite")
        self.assertEqual(estimate["is"]["montant"], .01)
        self.assertEqual(estimate["tva"]["total_collectee"], .01)
        asyncio.run(self.db.depenses.insert_one(dict(date="2026-03-01", montant_ht=1,
            tva_pct=0, statut_paiement="Impayée", categorie="Rokhas")))
        estimate = self.read("fiscalite")
        self.assertEqual(estimate["is"]["resultat_net"], -.95)
        self.assertEqual(estimate["is"]["montant"], 0)

    def test_more_than_one_page_of_expenses(self):
        asyncio.run(self.db.depenses.insert_many([dict(montant_ht=.01, tva_pct=0, categorie="Rokhas",
            date="2026-03-04", statut_paiement="Payée") for _ in range(5001)]))
        result = self.read("comptabilite")
        self.assertEqual(result["resultat"]["depenses_ht"], 50.01)
        self.assertEqual(result["depenses_journal"][2]["montant"], 50.01)

    def test_bad_historical_amount_reported_instead_of_silent_omission(self):
        asyncio.run(self.db.depenses.insert_one(dict(date="2026-03-01", montant_ht="n/a",
            tva_pct=0, statut_paiement="Impayée", categorie="Rokhas")))
        for route in ("comptabilite", "fiscalite", "rapports"):
            response = self.client.get(route, params={"annee": 2026, "mois": 3})
            self.assertEqual(response.status_code, 422, response.text)
