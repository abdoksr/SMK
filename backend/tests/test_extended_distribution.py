"""P10 · actual distributions, private access and exterior faces, synthetic only."""
from copy import deepcopy
from io import StringIO
from itertools import combinations
import json
from pathlib import Path
import unittest

import ezdxf
from shapely import Polygon, box, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from architecture_files import dxf
from coordination_checks import inspect_plan
from dining import dining_valid
from extended_geometry import blind_side, envelope_shapes
from plan_circulation import walkable
from plan_diversity import Allocation
from plan_quality import private_route
from test_extended_layout import COURT, STEPPED


BLIND = "\n- Façades est et ouest mitoyennes sans ouverture."
TWO = (COURT.replace("- Chambre 3 : 12 m²\n", "")
       .replace("parentale : 16 m²", "parentale : 22 m²")
       .replace("Chambre 2 : 13 m²", "Chambre 2 : 19 m²"))


def run(text, balanced=True):
    data = interpret(text)
    return evaluate(text, data["rooms"], data["envelope"], balanced=balanced)


class ExtendedDistribution(unittest.TestCase):
    def checked(self, text, balanced):
        rules = interpret(text)["program"]["requirements"]
        report, plans = run(text, balanced)
        self.assertTrue(report["feasible"], report["issues"])
        self.assertEqual(len(plans), 3)
        self.assertEqual(len({Allocation(p).key for p in plans}), 3)
        for plan, summary in zip(plans, report["variants"], strict=True):
            self.assertEqual(summary["comfort_study"], plan["comfort_study"])
            self.assertTrue(private_route(plan))
            self.assertTrue(dining_valid(plan))
            self.assertEqual(sum(o["kind"] == "fridge" for o in plan["objects"]), 1)
            self.assertEqual(plan["wc_clearance_mm"], 800)
            findings, _ = inspect_plan(plan, rules, "fr")
            self.assertFalse([e for e in findings if e["severity"] == "critical"])
            for cell in plan["cells"]:
                target = round(cell["requested"] * 1e6)
                self.assertLessEqual(20 * abs(Polygon(cell["polygon"]).area-target), target)
        return plans

    def test_distinct_access_to_the_patio_without_using_it_as_a_private_hall(self):
        for balanced in (False, True):
            with self.subTest(balanced=balanced):
                plans = self.checked(COURT, balanced)
                self.assertEqual(len({walkable(p) for p in plans}), 3)
                for a, b in combinations(plans, 2):
                    self.assertGreaterEqual(Allocation(a).distance(Allocation(b)), .10)
                contacts = {tuple(sorted(a for a, b in walkable(p) if b == "patio")) for p in plans}
                self.assertEqual(contacts, {("corridor",), ("living",), ("corridor", "living")})

    def test_two_closed_sides_use_gables_and_courtyard(self):
        for balanced in (False, True):
            plans = self.checked(TWO + BLIND, balanced)
            self.assertEqual(len({walkable(p) for p in plans}), 3)
            for p in plans:
                self.assertTrue(all(0 < o["box"][0] <= o["box"][2] < 12000 for o in p["openings"]))
                kitchen = next(c["number"] for c in p["cells"] if c["role"] == "kitchen")
                self.assertTrue(any(o["a"] == kitchen and o["b"] == p["courtyard"]
                                    and o["kind"] == "window" for o in p["openings"]))

    def test_blind_side_requires_actual_daylight_for_middle_bedroom(self):
        # The middle bedroom of this wing does not touch the north or south
        # gable. A window cannot be hidden or omitted to satisfy both sides.
        report, plans = run(COURT + BLIND)
        self.assertFalse(plans or report["feasible"] or report["token"])
        self.assertTrue(any("mitoyennes" in e["location"] for e in report["issues"]))

    def test_south_notches_and_party_walls_are_measured_again_on_the_export(self):
        for kind, side, x, balanced in (("L", "sud-est", 8000, False),
                                        ("L", "sud-ouest", 0, True),
                                        ("U", "central sud", 4000, False)):
            with self.subTest(kind=kind, side=side):
                text = STEPPED.replace("en L", "en " + kind).replace("de 3 x 2", side+" de 3 x 2")
                if kind == "U":
                    text = text.replace(": 18 m²", ": 19 m²")
                plans = self.checked(text + BLIND, balanced)
                cut = box(x, 0, x+3000, 2000)
                for p in plans:
                    outer, inner = envelope_shapes(p)
                    self.assertTrue(outer.equals(box(0, 0, 11000, 9000).difference(cut)))
                    self.assertTrue(all(inner.covers(Polygon(c["polygon"])) for c in p["cells"]))
                    self.assertEqual(p["footprint"]["edge"], "south")
                doc = ezdxf.read(StringIO(dxf(plans[0]).decode("utf-8")))
                self.assertFalse(doc.audit().errors)
                layers = doc.modelspace().groupby("layer")
                walls = union_all([Polygon(s.get_points("xy")) for s in layers["SMK-MURS"]])
                self.assertTrue(walls.touches(cut))
                self.assertTrue({11000, 9000, 2000, 3000} <=
                                {round(obj.get_measurement()) for obj in layers["SMK-COTES"]})

    def test_southern_entrance_reflects_drawing_without_moving_cutout(self):
        text = STEPPED.replace("de 3 x 2", "sud-est de 3 x 2")
        text = text.replace("entrée au nord, séjour au sud", "entrée au sud, séjour au nord")
        for plan in self.checked(text, True):
            outer, _ = envelope_shapes(plan)
            self.assertTrue(outer.equals(box(0, 0, 11000, 9000).difference(box(8000, 0, 11000, 2000))))
            entry, = [o for o in plan["openings"] if o["kind"] == "door" and not o["b"]]
            self.assertEqual(entry["box"][1], 0)

    def test_party_wall_includes_recess_returns(self):
        plan = dict(width=11, depth=9, envelope={"wall": .25},
                    footprint=dict(shape="U", side="center", notch_width_mm=3000, notch_depth_mm=2000),
                    openings=[])
        self.assertTrue(blind_side(plan, "west"))
        broken = deepcopy(plan)
        broken["openings"].append(dict(kind="window", a=1, b=0, box=[7000, 7300, 7250, 8100]))
        self.assertFalse(blind_side(broken, "west"))
        self.assertTrue(blind_side(broken, "east"))
        self.assertFalse(blind_side({"footprint": {"shape": "U"}}, "west"))

    def test_rectangular_villas_keep_the_full_dining_and_wc_checks(self):
        text = json.loads(Path(__file__).with_name("design29.json").read_text())["villa"]
        self.checked(text, False)
