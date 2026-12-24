"""P9. Verify the measured envelope, openings and actual reachability."""

from itertools import combinations
import unittest

from shapely import Polygon, box, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from comfort import review
from plan_circulation import walkable
from plan_diversity import Allocation
from plan_quality import audit, private_route
from preview_check import _verify_wc_square
from test_area_budget import BRIEF


def study(text, **options):
    parsed = interpret(text)
    return evaluate(text, parsed["rooms"], parsed["envelope"], **options)


class ServiceGallery(unittest.TestCase):
    def check_layout(self, plan):
        self.assertEqual(plan["distribution"], "service_gallery")
        self.assertTrue(private_route(plan))
        self.assertEqual(audit(plan), [])
        self.assertTrue(plan["coordination"]["checked"])
        self.assertFalse(plan.get("via_living"))
        _verify_wc_square(plan)
        self.assertEqual(len(plan["cells"]), 9)
        self.assertEqual(sum(c["role"] == "bath" for c in plan["cells"]), 2)
        for kind in ("shower", "basin", "bed"):
            self.assertEqual(sum(o["kind"] == kind for o in plan["objects"]), 2)
        for c in plan["cells"]:
            area = Polygon(c["polygon"]).area
            self.assertEqual(c["area_mm2"], area)
            demand = round(c["requested"] * 1e6)
            self.assertLessEqual(abs(area - demand) * 20, demand)
        solid = union_all([Polygon(p) for p in plan["geometry"]["partitions"]])
        for op in plan["openings"]:
            if op["kind"] == "door":
                self.assertGreaterEqual(op["clear"], 800)
            if op.get("sliding"):
                x, y, r, t = op["box"]
                self.assertIn(op["pocket"], ("left", "right"))
                start = x - op["clear"] if op["pocket"] == "left" else r
                self.assertTrue(solid.covers(box(start, y, start + op["clear"], t)))

    def test_two_facades_and_three_access_graphs(self):
        for balanced in (False, True):
            report, variants = study(BRIEF, balanced=balanced)
            self.assertEqual(len(variants), 3)
            self.assertEqual(len(set(map(walkable, variants))), 3)
            self.assertFalse(report.get("requires_living_consent"))
            self.assertGreaterEqual(
                min(a.distance(b) for a, b in combinations(map(Allocation, variants), 2)), 0.10
            )
            for p in variants:
                self.check_layout(p)
                self.assertEqual(p["requested_area"], 85)
                self.assertEqual((p["width"], p["depth"]), (13, 8))
                self.assertEqual({i["id"] for i in review(p)}, {"FOLDING_DETAIL"})
                self.assertLessEqual(sum(c["area_mm2"] for c in p["cells"]), 89_250_000)
                self.assertTrue(all(c["status"] == "applied" for c in p["requirements"]))

    def test_recomputed_for_new_size_and_different_requested_area(self):
        for text in (BRIEF.replace("13 m x 8 m", "12,98 m x 8 m"), BRIEF.replace("26 m²", "27 m²")):
            _, plans = study(text)
            self.assertEqual(len(plans), 3)
            for p in plans:
                self.assertEqual(p["width"], 12.98 if "12,98" in text else 13)
                self.assertEqual(p["requested_area"], 86 if "27 m²" in text else 85)
                self.check_layout(p)

    def test_entry_south_is_not_a_consent_to_cross_the_living_room(self):
        text = BRIEF.replace("Entrée au nord", "Entrée au sud").replace("Séjour au sud", "Séjour au nord")
        report, plans = study(text)
        self.assertEqual(len(plans), 3)
        self.assertFalse(report["via_living"])
        for p in plans:
            self.check_layout(p)
            (front,) = [op for op in p["openings"] if op["kind"] == "door" and not op["b"]]
            self.assertEqual(front["box"][1], 0)

    def test_no_implied_permission_to_enclose_a_kitchen(self):
        for text in (
            BRIEF.replace("Cuisine", "Cuisine ouverte"),
            BRIEF + "- Cuisine ouverte sur le séjour.\n",
        ):
            report, plans = study(text)
            self.assertFalse(plans)
            self.assertFalse(report.get("token"))
            self.assertFalse(report.get("requires_living_consent"))
            self.assertFalse(report["feasible"])
