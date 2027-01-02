"""Integration boundaries of the opt-in studio profile, using synthetic briefs only."""
from copy import deepcopy
import json
from pathlib import Path
from unittest import TestCase

from fastapi import HTTPException
from shapely import Polygon

import audit_openings
import level_edits
import level_review
import levels
import site_review
import studio86
from architecture_engine import digest


def brief(stem="levels2"):
    return Path(__file__).with_name(stem + ".txt").read_text(encoding="utf-8")


def status(report):
    return {row["code"]: row["status"] for row in report["checks"]}


def measure_halls(floors):
    result = []
    for p in floors:
        corridor, = [c for c in p["cells"] if c["role"] == "corridor"]
        _, y, _, t = Polygon(corridor["polygon"]).bounds
        result.append(t-y)
    return result


class StudioProfile(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = brief()
        cls.request = ("studio-fixture", cls.src, "fr")
        cls.preview = level_review.review(*cls.request, studio=True)
        cls.approved = level_review.review(*cls.request, studio=True,
                                           token=cls.preview["token"], confirmed=True)
        cls.floors = cls.approved["floors"]

    def test_preview_keeps_geometry_private_and_rebuilds_after_confirmation(self):
        self.assertTrue(self.preview["feasible"])
        self.assertNotIn("studio", self.preview)
        self.assertNotIn("scene", self.preview)
        for floor in self.preview["floors"]:
            self.assertNotIn("geometry", floor)
            self.assertNotIn("openings", floor)
            self.assertTrue(all("polygon" not in c for c in floor["cells"]))
        self.assertEqual(self.approved["token"], self.preview["token"])
        self.assertTrue(all(p["level"]["studio"] == 95 for p in self.floors))
        self.assertTrue(levels.aligned(self.floors))
        self.assertTrue(audit_openings.review(self.floors)["ok"])
        self.assertEqual(site_review.services(self.floors)["unresolved"], 0)
        self.assertEqual(measure_halls(self.floors), [1200, 1200, 1200])
        for plan in self.floors:
            self.assertEqual(plan["id"], digest({k:v for k,v in plan.items() if k != "id"})[:16])

    def test_existing_mode_and_review_token_are_unchanged(self):
        plain = level_review.review(*self.request)
        original = levels.generate(self.src)["floors"]
        self.assertNotIn("studio", original[0]["level"])
        expected = digest(["levels-2.12", *self.request, False, original])
        self.assertEqual(plain["token"], expected)
        self.assertNotEqual(plain["token"], self.preview["token"])
        with self.assertRaises(HTTPException) as rejection:
            level_review.review(*self.request, token=self.preview["token"], confirmed=True)
        self.assertEqual(rejection.exception.status_code, 409)
        with self.assertRaises(HTTPException) as rejection:
            level_review.review(*self.request, studio=True, token=plain["token"], confirmed=True)
        self.assertEqual(rejection.exception.status_code, 409)
        with self.assertRaises(HTTPException) as rejection:
            level_review.review(*self.request, studio=True, token=self.preview["token"])
        self.assertEqual(rejection.exception.status_code, 422)

    def test_legacy_and_studio_distributions_are_mutually_exclusive(self):
        for other in ("compact", "optimize"):
            with self.subTest(other=other), self.assertRaises(ValueError):
                level_review.review(*self.request, studio=True, **{other: True})
        comparison = level_review.compare_modes(self.src, "fr")
        self.assertEqual(comparison["studio"], level_edits.metrics(self.floors))
        self.assertEqual(comparison["balanced"]["landing_mm"], 1030)
        self.assertEqual(comparison["balanced"]["rooms_m2"], 194.90)
        self.assertTrue(all("floors" not in metrics for metrics in comparison.values()))

    def test_explicit_hall_area_takes_precedence_even_on_the_mirrored_plan(self):
        src = brief("levels1").replace("R+1 :", "- Dégagement 11 m²\n- Escalier 7 m²\nR+1 :")
        mirror = src.replace("Entrée au nord. Séjour au sud.", "Entrée au sud. Séjour au nord.")
        for text in (src, mirror):
            with self.subTest(mirror=text == mirror):
                proposal = studio86.generate(text)
                self.assertTrue(proposal["feasible"], proposal["issues"])
                floors = proposal["floors"]
                self.assertEqual(measure_halls(floors), [1130, 1130])
                hall = next(c for c in floors[0]["cells"] if c["role"] == "corridor")
                self.assertEqual(hall["requested"], 11)
                self.assertLessEqual(abs(Polygon(hall["polygon"]).area / 11e6 - 1), .05)
                self.assertEqual(status(proposal["studio"])["hall"], "attention")
                self.assertTrue(any("1,20" in s for s in proposal["checks"]))

    def test_hall_and_furniture_checks_come_from_geometry_after_a_manual_edit(self):
        moves = [dict(index=0, id="hall", offset_mm=20)]
        reviewed = level_review.review(*self.request, studio=True, moves=moves)
        self.assertTrue(reviewed["feasible"])
        self.assertNotEqual(reviewed["token"], self.preview["token"])
        with self.assertRaises(HTTPException) as rejection:
            level_review.review(*self.request, studio=True, moves=moves,
                                token=self.preview["token"], confirmed=True)
        self.assertEqual(rejection.exception.status_code, 409)
        edited = level_review.review(*self.request, studio=True, moves=moves,
                                     token=reviewed["token"], confirmed=True)
        self.assertEqual(measure_halls(edited["floors"]), [1180]*3)
        self.assertEqual(status(edited["studio"])["hall"], "attention")
        saved = json.loads(json.dumps(edited["floors"], allow_nan=False))
        self.assertEqual(edited["studio"], studio86.assess(saved))
        self.assertEqual(measure_halls(self.floors), [1200]*3)

    def test_invalid_moves_never_return_partial_studies(self):
        bad = level_review.review(*self.request, studio=True,
                                  moves=[dict(index=0, id="hall", offset_mm=990)])
        self.assertFalse(bad["feasible"])
        self.assertIsNone(bad["token"])
        self.assertEqual(bad["floors"], [])
        self.assertTrue(bad["issues"])

    def test_rescan_keeps_review_items_open_and_detects_a_dimension_mismatch(self):
        checks = status(self.approved["studio"])
        self.assertEqual(len(checks), 9)
        for code in ("light", "privacy", "style", "areas"):
            self.assertEqual(checks[code], "review")
        for code in ("swing", "bath", "fit", "dims", "hall"):
            self.assertEqual(checks[code], "checked")
        damaged = deepcopy(self.floors)
        dim = list(damaged[0]["dimensions"][0])
        dim[2] += 10
        damaged[0]["dimensions"][0] = dim
        self.assertEqual(status(studio86.assess(damaged))["dims"], "attention")
        self.assertEqual(status(studio86.assess(self.floors))["dims"], "checked")
