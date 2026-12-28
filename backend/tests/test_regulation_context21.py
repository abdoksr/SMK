"""Only invented zoning clauses. No legal interpretation or outside services."""
import json
from io import BytesIO
from secrets import token_hex
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from reportlab.pdfgen.canvas import Canvas

import guide_service as gs
import regulation_catalog as catalog
import regulation_context as context
import regulation_local as local
import regulation_reader as reader
import verify_rules21 as v


class Context(unittest.TestCase):
    def setUp(self):
        self.secret = token_hex()
        self.scope = {"owner_id": "test", "project_id": "isolated"}

    def read(self, *pages, start=1, count=1):
        return gs.read_regulation(v.document(pages), start, count, "fra", self.secret, self.scope)

    def test_frozen_16(self):
        self.assertEqual(v.DIGEST, "f0b0e000ec0ce158395cbddd3a85d2f9a88dd08bc8e0e0f7cd32baec88b4fbdf")
        results = v.rules()
        self.assertEqual(results["failures"], [])
        self.assertEqual((results["allowed"], results["withheld"]), (6, 10))

    def test_pdf_source_context_not_exported_or_bypassed_by_short_window(self):
        for n in (1, 2, 3):
            batch = self.read(v.GRID, v.SAFE, v.SAFE, v.EXCEPTION+" Document témoin A.", count=n)
            self.assertEqual(batch["next"], n+1)
            self.assertNotIn("Document témoin A", json.dumps(batch, ensure_ascii=False))
            p = batch["pages"][0]
            self.assertFalse(v.rows(p))
            self.assertTrue(v.rows(p, "B1"))
            self.assertTrue(any("p. 1" in s and "p. 4" in s for s in p["link_cautions"]))

    def test_explicit_b20_does_not_cover_b2_but_mixed_zone_is_reviewed(self):
        for hazard in (v.OTHER+" Voir également la zone B2.",
                       "Zone B20\nException commune à B20 et B2.", "Voir au verso."):
            with self.subTest(hazard=hazard):
                self.assertFalse(v.rows(self.read(v.GRID, hazard)["pages"][0]))
        # Helvetica in the synthetic PDF cannot encode a full-width colon.
        # Exercise that heading directly, plus the two actual Latin-1 PDFs.
        self.assertEqual(context._other_zone("Zone　： B20\nVoir article 9."), "b20")
        for language in ("Zone B20", "Zone : B20"):
            self.assertTrue(v.rows(self.read(v.GRID, language+"\nVoir article 9.")["pages"][0]))

    def test_arabic_notices_and_unscoped_text(self):
        for hazard in ("استثناء خاص", "راجع الملحق رقم 2", "تعديل المادة 7",
                       "Voir les dispositions en annexe.", "Dérogation générale."):
            with self.subTest(hazard=hazard):
                self.assertIsNotNone(context._scan(hazard, 3)[1])

    def test_mixed_native_and_annotations_never_issue_a_proof(self):
        out = BytesIO()
        doc = Canvas(out)
        for i, line in enumerate(v.GRID.splitlines()):
            doc.drawString(30, 700-i*20, line)
        doc.showPage()
        doc.drawString(30, 700, "Annuaire")
        doc.textAnnotation("Réserve", Rect=(40, 640, 160, 690))
        doc.save()
        result = gs.read_regulation(out.getvalue(), 1, 1, "fra", self.secret, self.scope)
        page = result["pages"][0]
        self.assertFalse(v.rows(page))
        self.assertIn("annotation", str(page["link_cautions"]))

    def test_worker_failure_or_truncation_suspends_instead_of_silently_linking(self):
        for fail in (dict(side_effect=ValueError), dict(return_value=[v.GRID]),
                     dict(return_value=[v.SAFE, v.SAFE])):
            with patch.object(reader, "native_context", **fail):
                page = self.read(v.GRID, v.SAFE)["pages"][0]
                self.assertFalse(v.rows(page))
                self.assertTrue(page["link_cautions"])

    def test_reopen_for_pre_p21_receipts_and_project_mismatch(self):
        clean = self.read(v.GRID, v.SAFE)
        row, = v.rows(clean["pages"][0])
        form = v.form(row, "height", zoning=v.review(), plot=v.parcel())
        verified = gs.link_clause(form, self.secret, self.scope)
        self.assertEqual(verified["document_pages"], 2)
        self.assertEqual(verified["fingerprint"], clean["fingerprint"])
        with self.assertRaises(HTTPException):
            gs.link_clause(form, self.secret, dict(self.scope, project_id="elsewhere"))
        # A valid signature under an earlier reading policy is insufficient.
        with patch.object(local, "BINDING_VERSION", catalog.REVISION):
            old = self.read(v.GRID)
            old_row, = v.rows(old["pages"][0])
            old_form = v.form(old_row, "height", zoning=v.review(), plot=v.parcel())
            old_record = gs.link_clause(old_form, self.secret, self.scope)
        with self.assertRaises(HTTPException):
            gs.link_clause(old_form, self.secret, self.scope)
        with self.assertRaises(HTTPException):
            local.resolve([old_record["receipt"]], dict(v.parcel(), zoning=v.review()),
                          gs.cipher(self.secret, self.scope, "local-rule"))

    def test_p19_combined_demo_and_the_three_independent_documents(self):
        table = ("Commune : Marrakech\nZone : B2\nArticle 7\n"
                 "Zone | Hauteur maximale (m) | Emprise maximale (%) | Surface minimale de cour (m²)\n"
                 "B1 | 10 | 60 | 20\nB2 | 15 | 85 | 12")
        samples = [table, table+",001", table+"\nSous réserve des dispositions de voirie "
                  "prévues à l’article 14."]
        grouped = self.read(*samples, count=3)
        self.assertTrue(all(not v.rows(p) for p in grouped["pages"]))
        reasons = str(grouped["pages"][0]["link_cautions"])
        self.assertIn("p. 2", reasons)
        self.assertIn("p. 3", reasons)
        standalone = [self.read(s)["pages"][0] for s in samples]
        self.assertEqual([len(v.rows(p)) for p in standalone], [3, 3, 0])

    def test_i01_diagnosis_is_separate_from_original_result(self):
        for balanced in (False, True):
            stats = v.i01(balanced)
            self.assertFalse(stats["historical_passed"])
            self.assertEqual(stats["checked_floors"], 12)
            self.assertAlmostEqual(stats["old_inside_m2"], 5+1/3, places=4)
            self.assertEqual((stats["court_m2"], stats["other_open_m2"], stats["drawn_m2"]),
                             (12, 5.88, 102.12))

    def test_authorized_l_checks_and_exact_fraction_in_both_modes(self):
        for b, strict in ((False, False), (True, True)):
            with self.subTest(balanced=b, strict=strict):
                result = v.details(b, strict=strict)
                self.assertTrue(result["passed"], result)
                self.assertIn("166,666667", result["example"][2])
                self.assertIn("Vitrage et ventilation", result["example"][3])

    def test_riser_and_width_calculations_require_all_levels_and_all_openings(self):
        from fractions import Fraction
        from stepped_levels import propose
        stack = propose(width=8, depth=10, court_width=3, court_depth=4,
                        stair_kind="l")["variants"][0]["floors"]
        self.assertEqual(local._detail(stack, "stair_rise"), (Fraction(500, 3), "RDC"))
        s = stack[2]["level"]["stairs"]
        s["going_mm"] = 271
        self.assertEqual(local._detail(stack, "stair_going"), (271, "R+2"))
        s["flight_width_mm"] = 900
        self.assertEqual(local._detail(stack, "stair_width"), (900, "R+2"))
        s["up"] = False
        self.assertIsNone(local._detail(stack, "stair_width"))
        s["up"] = True
        s["risers"] = 0
        self.assertIsNone(local._detail(stack, "stair_rise"))
        window = next(o for o in stack[0]["openings"] if o["kind"] == "window")
        window["box"] = [0, 0, 0, 200]
        self.assertIsNone(local._detail(stack, "window_width"))

    def test_ambiguous_definitions_other_articles_and_exceptions(self):
        page = self.read("Article 3\nLargeur minimale : 1 m.\nHauteur de baie : 2 m.\n"
                         "Giron minimal de 15 à 32 cm.\nHauteur maximale de marche : 16,667 cm².")["pages"][0]
        self.assertFalse(v.rows(page))
        stair = "Article 2\nGiron minimal : 28 cm."
        other = "Article 3\nGiron minimal : 285 mm."
        for pages in ((stair, other), (stair+"\n"+other,), (stair, "Sous réserve de dérogation.")):
            with self.subTest(pages=pages):
                self.assertFalse(v.rows(self.read(*pages)["pages"][0]))
