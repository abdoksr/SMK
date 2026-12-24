"""Mutation tests for the separate WC gate, independent of quality ranking."""

import json
import unittest
from copy import deepcopy

from architecture_brief import interpret
from architecture_engine import evaluate
from comfort import review
from plan_geometry import reflect
from plan_quality import audit
from shapely import LineString, Polygon, box
from test_wc_clearance import BRIEFS, brief
from wc_clearance import COMPACT, minimum_depth


class WCGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = brief(*BRIEFS["T2"])
        parsed = interpret(text)
        _, plans = evaluate(text, parsed["rooms"], parsed["envelope"])
        cls.original = plans[0]

    def setUp(self):
        self.plan = deepcopy(self.original)
        (self.door,) = [o for o in self.plan["openings"] if o.get("compact_fold")]
        (self.wc,) = [c for c in self.plan["cells"] if c["role"] == "wc"]
        self.room = Polygon(self.wc["polygon"])

    def findings(self):
        return {i["id"] for i in audit(self.plan) if i["severity"] == "critical"}

    def test_previous_inward_swing_is_blocking_on_new_designs(self):
        self.door.pop("compact_fold")
        self.door.pop("folding")
        x, y, r, _ = self.door["box"]
        self.door["swing"] = [(x + 50, y), (r - 50, y), (x + 50, y - 800)]
        self.assertIn("WC_CLEARANCE", self.findings())
        # Replay uses the original validation policy, without silently
        # refurnishing previously approved geometry.
        self.plan.pop("wc_clearance_mm")
        stored = deepcopy(self.plan)
        self.assertFalse(self.findings())
        self.assertIn("APPROACH_SWING", {issue["id"] for issue in review(self.plan)})
        self.assertEqual(self.plan, stored)

    def test_one_mm_intrusion_by_another_fixture(self):
        (obj,) = [o for o in self.plan["objects"] if o["kind"] == "toilet"]
        x, _, r, t = Polygon(obj["polygon"]).bounds
        edge = (x + r) / 2 + 400
        obstruction = box(edge - 1, t + 100, edge + 10, t + 130)
        self.assertTrue(self.room.covers(obstruction))
        self.plan["objects"].append(
            {"cell": self.wc["number"], "kind": "basin", "polygon": list(obstruction.exterior.coords)[:-1]}
        )
        self.assertIn("WC_CLEARANCE", self.findings())

    def test_truncated_sweep_or_one_mm_missing_in_frame_is_rejected(self):
        self.door["swing"] = list(Polygon(self.door["swing"]).intersection(self.room).exterior.coords)[:-1]
        self.assertIn("DOOR_SWING", self.findings())
        self.door["clear"] = 799
        self.assertIn("DOOR_WIDTH", self.findings())

    def test_compact_track_remains_inside_reveal_and_room(self):
        for thickness in (60, 77, 100, 160, 250):
            for clear in (800, 825, 900, 1100, 1200):
                with self.subTest(thickness=thickness, clear=clear):
                    floor = box(0, thickness, 1700, thickness + minimum_depth(clear, thickness))
                    span = clear + 100
                    shape, paths = COMPACT.layout((0, 0, span, thickness), floor)
                    swept = Polygon(shape)
                    self.assertTrue(floor.union(box(0, 0, span, thickness)).covers(swept))
                    self.assertGreaterEqual(swept.bounds[1], 10)
                    self.assertLessEqual(swept.bounds[3] + 50 + 800 + 655, floor.bounds[3])
                    self.assertEqual(span - 2 * COMPACT.stack, clear)
                    self.assertTrue(all(swept.covers(LineString(path)) for path in paths[1::2]))

    def test_archive_and_reflection_are_stable(self):
        reloaded = json.loads(json.dumps(self.plan))
        for east, south in ((False, False), (True, False), (False, True), (True, True)):
            transformed = reflect(deepcopy(reloaded), east=east, south=south)
            self.assertFalse(audit(transformed))
            self.assertFalse(
                [i for i in review(transformed) if i["id"] in ("APPROACH_SWING", "FITTING_ACCESS")]
            )
