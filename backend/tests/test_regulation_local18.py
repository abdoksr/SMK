"""P18. Evidence boundaries, project isolation and limits on synthetic drawings."""

import unittest
from copy import deepcopy
import secrets
from fastapi import HTTPException
from pydantic import ValidationError

import guide_service as gs
import regulation_local as local
from regulation_catalog import prescriptions
from verify_local18 import example, exercise, form, plot
from regulation_checks import assess
from stepped_levels import propose


class Reading(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_hex()
        self.scope = {"project_id": "A", "owner_id": "B"}

    def candidates(self, body, mode="text", registered=False):
        text = "Article 8\n" + body
        page = dict(page=1, source=mode, text=text, prescriptions=prescriptions(text, 1, mode))
        data = dict(pages=[page], fingerprint="b" * 64, matches=[{}] if registered else [])
        local.decorate(data, gs.cipher(self.key, self.scope, "local-excerpt"))
        return [h for h in page["prescriptions"] if h.get("local")]

    def test_no_automatic_numeric_limits(self):
        self.assertFalse(self.candidates("Hauteur maximale 10 m.", "ocr"))
        self.assertFalse(self.candidates("Hauteur maximale 10 m.", registered=True))
        for phrase in [
            "Hauteur maximale 10 m sauf dérogation.",
            "Hauteur minimale 8 m.",
            "Hauteur maximale 12 m.\nHauteur maximale 14 m.",
            "Cour minimale de 3 m.",
            "Emprise maximale 101 %.",
            "Hauteur maximale 12 cm.",
            "Cour maximale de 12 m².",
            "Hauteur 12 m.",
        ]:
            self.assertFalse(self.candidates(phrase), phrase)

    def test_explicit_scope_and_typed_value(self):
        (hint,) = self.candidates("Commune : Marrakech\nZone : Z-test\nHauteur maximale 12,5 m.")
        for change in [
            {"readback": "12.501"},
            {"checked": False},
            {"plot": dict(plot(), zone="B")},
            {"plot": dict(plot(), note="")},
            {"target": "coverage"},
            {"edition": "sans date"},
        ]:
            with self.assertRaises(HTTPException):
                gs.link_clause(form(hint, "height", **change), self.key, self.scope)
        reply = gs.link_clause(form(hint, "height", readback="12.500"), self.key, self.scope)
        self.assertEqual(reply["value"], "12.5")
        for attr in ["owner_id", "project_id"]:
            with self.assertRaises(HTTPException):
                gs.link_clause(form(hint, "height"), self.key, dict(self.scope, **{attr: "other"}))

    def test_arabic_numerals_no_unit_inference(self):
        a, b = self.candidates("الارتفاع الأقصى ١٢٫٥ متر\nمساحة الفناء الدنيا ١٢ متر مربع")
        for hint, key, val in [(a, "height", "12.5"), (b, "court_area", "12")]:
            self.assertEqual(gs.link_clause(form(hint, key), self.key, self.scope)["value"], val)

    def test_keep_explicit_side_and_shortest_dimension(self):
        for label, key in [
            ("sur rue", "front"),
            ("au fond", "back"),
            ("à gauche", "left"),
            ("à droite", "right"),
        ]:
            (h,) = self.candidates(f"Recul minimal {label} 2 m.")
            self.assertEqual(h["local"]["targets"], [key + "_setback"])
        (h,) = self.candidates("Petit côté minimal de la cour 3 m.")
        self.assertEqual(h["local"]["targets"], ["court_span"])
        self.assertFalse(self.candidates("Largeur minimale de la cour 3 m."))

    def test_wrong_municipality(self):
        for city in (
            "Commune de Casablanca",
            "Commune : Casablanca",
            "Commune : Marrakech\nCommune : Casablanca",
        ):
            (h,) = self.candidates(city + "\nCour minimale de 12 m².")
            with self.assertRaises(HTTPException):
                gs.link_clause(form(h, "court_area"), self.key, self.scope)

    def test_no_forged_or_replayed_approval(self):
        (h,) = self.candidates("Hauteur maximale 12 m.")
        r = gs.link_clause(form(h, "height"), self.key, self.scope)
        code = gs.cipher(self.key, self.scope, "local-rule")
        for bad in [h["local"]["proof"], r["receipt"][1:], "invalide"]:
            with self.assertRaises(HTTPException):
                local.resolve([bad], plot(), code)
        for k in local.PLOT:
            with self.assertRaises(HTTPException):
                local.resolve([r["receipt"]], dict(plot(), **{k: "edited"}), code)
        with self.assertRaises(ValidationError):
            gs.Territory(local_rules=[r["receipt"]] * 13)


class LocalDrawings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key, scope, (a, _) = example()
        cls.records = local.resolve(list(a.values()), plot(), gs.cipher(key, scope, "local-rule"))
        cls.homes = [
            v["floors"]
            for v in propose(width=8, depth=10, court_width=3, court_depth=4, side="right", bedrooms=2)[
                "variants"
            ]
        ]

    def test_checked_geometry_and_setbacks(self):
        review = assess(plot(), {}, self.homes, None, None, local_rules=self.records)
        for key, status in (
            ("height", "checked"),
            ("coverage", "checked"),
            ("court_area", "checked"),
            ("front_setback", "warning"),
        ):
            items = [x for x in review["checks"] if x["code"] == "local_" + key]
            self.assertEqual([x["status"] for x in items], [status] * 3)

    def test_manual_conflict_and_changed_floor(self):
        ctx = dict(plot(), confirmed=True, max_coverage_pct=86, measurements={"max_height": 16})
        homes = deepcopy(self.homes)
        homes[0][1]["court_mm"] = None
        result = assess(ctx, {}, homes, None, None, local_rules=self.records)
        failed = {r["code"] for r in result["checks"] if r["blocking"]}
        self.assertTrue({"local_height", "local_coverage", "local_court_area"} <= failed)

    def test_real_pdf_dialogue_in_each_mode(self):
        rows = list(exercise())
        self.assertEqual(len(rows), 6)
        self.assertTrue(all(r["passed"] for r in rows), rows)
