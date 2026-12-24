"""The 800 mm route must work without using a furnished day room."""
from copy import deepcopy
import unittest

from shapely import Polygon, box
from architecture_engine import evaluate
from plan_quality import private_route
from test_architecture_engine import data


class PrivateRoute(unittest.TestCase):
    def test_all_returned_options_have_clear_routes_without_living_or_kitchen(self):
        for balanced in (False, True):
            for name in ("appartement_b", "appartement_76", "verification_b"):
                with self.subTest(balanced=balanced, name=name):
                    report, plans = evaluate(*data(name), balanced=balanced)
                    self.assertEqual(len(plans), 3, report["issues"])
                    self.assertFalse(report.get("via_living"))
                    self.assertNotIn("living_consent", report)
                    for plan in plans:
                        self.assertTrue(private_route(plan))
                        rooms = {c["role"]: c for c in plan["cells"]}
                        entry, hall = rooms["entry"], rooms["corridor"]
                        self.assertGreaterEqual(Polygon(entry["polygon"]).boundary.intersection(
                            Polygon(hall["polygon"]).boundary).length, 800)
                        self.assertFalse(plan.get("via_living"))

    def test_access_is_measured_not_inferred_from_contact(self):
        _, plans = evaluate(*data("appartement_b"))
        for p in plans:
            roles = {c["number"]: c["role"] for c in p["cells"]}
            link = next(o for o in p["openings"] if o["b"]
                        and {roles[o["a"]], roles[o["b"]]} == {"entry", "corridor"})
            old = deepcopy(p)
            link["clear"] = 799
            self.assertFalse(private_route(p))
            x, y, r, t = link["box"]
            obstruction = box(x-10, y-10, r+10, t+10)
            old["objects"].append(dict(polygon=list(obstruction.exterior.coords)))
            self.assertFalse(private_route(old))

    def test_mode_change_invalidates_drawing_approval(self):
        args = data("studio")
        direct = evaluate(*args)[0]
        compared = evaluate(*args, balanced=True)[0]
        self.assertNotEqual(direct["token"], compared["token"])
