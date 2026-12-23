"""Visual identity, field rendering and safe pagination for financial documents."""
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from billing_pdf import LOGO, render


class BillingPDF(unittest.TestCase):
    def setUp(self):
        self.quote = dict(numero="DEV-2026-003", date="2026-12-01", objet="Étude R+2 & <esquisses>",
                          montant_ht=1000.05, montant_tva=200.01, montant_ttc=1200.06, tva_pct=20)
        self.invoice = dict(self.quote, numero="FA-2026-004", date_emission="2026-12-02",
                            date_echeance="2026-12-18", devis_numero=self.quote["numero"],
                            type_facture="Facture unique", montant_encaisse=200, solde_du=1000.06)
        self.client = dict(raison_sociale="Étude & Fils", adresse="Rue témoin", ville="Marrakech",
                           ice="ICE-FICTIF", notes="jamais imprimé")
        self.project = dict(nom="Villa d’essai", budget_previsionnel=999999)
        self.issuer = patch.dict(os.environ, SMK_STUDIO_ADDRESS="", SMK_STUDIO_ICE="")
        self.issuer.start()
        self.addCleanup(self.issuer.stop)

    def text(self, pdf):
        if not shutil.which("pdftotext"):
            self.skipTest("Poppler requis pour la vérification du texte")
        return subprocess.check_output(["pdftotext", "-layout", "-", "-"], input=pdf).decode()

    def test_logo_is_original_and_embedded(self):
        self.assertEqual(LOGO.read_bytes(), (LOGO.parents[1] / "frontend/public/logo-smk.png").read_bytes())
        for kind, doc in [("devis", self.quote), ("factures", self.invoice)]:
            pdf = render(kind, doc, self.client, self.project)
            self.assertTrue(pdf.startswith(b"%PDF-"))
            self.assertIn(b"/Subtype /Image", pdf)
            self.assertIn(b"/Width 999", pdf)
            self.assertIn(b"/Height 605", pdf)

    def test_quote_and_markup(self):
        text = self.text(render("devis", self.quote, self.client, self.project))
        for value in ("Studio Madaji Khaoula", "Devis", "DEV-2026-003", "01/12/2026",
                      "Coordonnées du studio à compléter", "Étude & Fils", "ICE-FICTIF", "Villa d’essai",
                      "Étude R+2 & <esquisses>", "1 000,05 DH", "TVA (20 %)", "200,01 DH", "1 200,06 DH"):
            self.assertIn(value, text)
        for value in ("Reste à payer", "jamais imprimé", "999999", "ÉCHÉANCE"):
            self.assertNotIn(value, text)

    def test_invoice_and_paid_balance(self):
        with patch.dict(os.environ, SMK_STUDIO_ADDRESS="Siège d’essai", SMK_STUDIO_ICE="ICE-DEMO"):
            text = self.text(render("factures", self.invoice, self.client, self.project))
        for value in ("FA-2026-004", "DEV-2026-003", "02/12/2026", "18/12/2026", "Facture unique",
                      "Siège d’essai", "ICE-DEMO", "Déjà encaissé", "200,00 DH", "Reste à payer", "1 000,06 DH"):
            self.assertIn(value, text)
        self.assertNotIn("à compléter", text)
        text = self.text(render("factures", dict(self.invoice, montant_encaisse=1200.07, solde_du=-0.01), {}, {}))
        self.assertIn("Trop-perçu", text)
        self.assertIn("0,01 DH", text)
        self.assertNotIn("Reste à payer", text)

    def test_long_fields_paginate_and_preserve_footer(self):
        quote = dict(self.quote, objet="Étude de faisabilité et analyse du site. " * 150 + "Fin du texte.")
        text = self.text(render("devis", quote, dict(self.client, adresse="A" * 1500), self.project))
        pages = [page for page in text.split("\f") if page.strip()]
        self.assertGreater(len(pages), 1)
        for i, page in enumerate(pages, 1):
            self.assertIn("DEV-2026-003", page)
            self.assertIn("Page " + str(i), page)
        self.assertIn("Fin du texte.", text)
        self.assertEqual(text.count("Total TTC"), 1)

    def test_invalid_data_is_not_printed(self):
        for change in (dict(montant_ttc=float("nan")), dict(tva_pct="inconnu"), dict(date="2026-02-30"),
                       dict(objet="x" * 20001), dict(numero="")):
            with self.subTest(change=list(change)), self.assertRaises(HTTPException) as error:
                render("devis", dict(self.quote, **change), self.client, self.project)
            self.assertEqual(error.exception.status_code, 422)
