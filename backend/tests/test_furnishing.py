"""Measure the generated design and its recorded export, not its labels."""
from copy import deepcopy
from io import StringIO
from itertools import combinations
import unittest

import ezdxf
from shapely import LineString, Polygon, box, union_all

from architecture_cad import _strokes
from architecture_engine import evaluate
from test_architecture_engine import data
from architecture_files import dxf
from comfort import review
from furnishing import improve
from plan_quality import audit
from spatial_ifc import export
from test_redistribution import studies, role, edit, CHAIN


def objects(p, name):
    return [Polygon(o["polygon"]) for o in p["objects"] if o["kind"] == name]


class Furnishing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.options = studies("appartement_b")

    def measured(self, plan):
        self.assertFalse(audit(plan))
        report = review(plan)
        self.assertFalse([i for i in report if i["id"] in
                          ("APPROACH_SWING", "SWING_COLLISION", "DINING_MISSING", "FRIDGE_MISSING",
                           "FITTING_ACCESS", "COMFORT_UNAVAILABLE")])
        door, = [o for o in plan["openings"] if o.get("folding")]
        x, y, r, t = door["box"]
        stack = 12 + 2*16 + 6
        self.assertEqual(max(r-x, t-y)-2*stack, door["clear"])
        self.assertGreaterEqual(door["clear"], 800)
        wc, = objects(plan, "toilet")
        self.assertGreaterEqual(Polygon(door["swing"]).distance(wc), 850)
        self.assertTrue(any(i["id"] == "AIR_LIGHT" and "extraction mécanique" in i["message"] for i in report))
        fridge, = objects(plan, "fridge")
        self.assertEqual(fridge.area, 600*600)
        self.assertTrue(Polygon(role(plan, "kitchen")["polygon"]).covers(fridge))
        table, = objects(plan, "dining_table")
        self.assertEqual(table.area, 1200*750)
        chairs = objects(plan, "dining_chair")
        self.assertEqual(len(chairs), 4)
        self.assertTrue(all(c.area == 430*430 for c in chairs))
        group = union_all(chairs+[table])
        self.assertTrue(Polygon(role(plan, "living")["polygon"]).covers(group.envelope))
        for a, b in combinations([table, *chairs, fridge], 2):
            self.assertTrue(a.disjoint(b))
        return door

    def test_furniture_and_wc_clearances_on_three_briefs_and_mirrors(self):
        for plans in (self.options, studies("appartement_76")[1], evaluate(*data("verification_b"), balanced=True)[1]):
            self.assertTrue(plans)
            for plan in plans:
                self.measured(plan)
                # A second pass must not stack duplicate equipment.
                second = deepcopy(plan)
                improve(second)
                self.assertEqual(second, plan)

    def test_wc_assembly_in_ifc_and_actual_dxf_strokes(self):
        p = self.options[0]
        op = self.measured(p)
        self.assertEqual(Polygon(op["swing"]).distance(objects(p, "toilet")[0]), 864)
        data = export([p])
        self.assertEqual(data.count(b".DOUBLE_DOOR_FOLDING."), 1)
        doc = ezdxf.read(StringIO(dxf(p).decode("utf-8")))
        self.assertFalse(doc.audit().has_errors)
        layers = doc.modelspace().groupby("layer")
        check = box(*op["box"]).union(Polygon(op["swing"])).envelope
        paths = [line for line in _strokes(layers["SMK-PORTES"]) if check.covers(LineString(line))]
        self.assertEqual(sorted(map(len, paths)), [3, 3, 5, 5])
        self.assertFalse(any(len(line) > 5 and LineString(line).intersects(check)
                             for line in _strokes(layers["SMK-PORTES"])))
        fixtures = union_all([LineString(p) for p in _strokes(layers["SMK-MOBILIER"])])
        for kind in ("dining_table", "dining_chair", "fridge"):
            for item in objects(p, kind):
                self.assertTrue(fixtures.covers(item.boundary))

    def test_recompute_after_garden_move_and_area_change(self):
        source = self.options[0]
        before = deepcopy(source)
        report, changed = edit(self.text, source, CHAIN, protect_initial=False)
        self.assertTrue(changed, report)
        self.assertEqual(source, before)
        self.measured(changed[0])
        self.assertTrue(objects(source, "fridge")[0].disjoint(objects(changed[0], "fridge")[0]))

    def test_missing_group_marked_explicitly(self):
        p = deepcopy(self.options[0])
        p["objects"] = [o for o in p["objects"] if o["kind"] not in {"fridge", "dining_chair", "dining_table"}]
        self.assertTrue({"DINING_MISSING", "FRIDGE_MISSING"}.issubset({i["id"] for i in review(p)}))
