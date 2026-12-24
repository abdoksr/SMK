"""Check side landings on the actual unscaled floor, with no external service."""
import unittest
from unittest.mock import patch

from shapely import Polygon, box
from test_architecture_engine import data

from architecture_engine import evaluate
from plan_solver import expand, living_possible


class SideEntrance(unittest.TestCase):
    def test_the_hall_meets_both_side_entrances_and_every_bedroom(self):
        text, rooms, env = data("appartement_76")
        for side, x in (("est", 11000), ("ouest", 0)):
            with self.subTest(side=side):
                brief = text.replace("au nord", "à l’" + side)
                report, plans = evaluate(brief, rooms, env, balanced=True)
                self.assertEqual(len(plans), 3, report["issues"])
                lengths = set()
                for plan in plans:
                    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
                    roles = {c["role"]: c["number"] for c in plan["cells"]}
                    entry = floors[roles["entry"]]
                    hall = floors[roles["corridor"]]
                    lengths.add(hall.bounds[2] - hall.bounds[0])
                    joint = entry.boundary.intersection(hall.boundary)
                    self.assertGreaterEqual(joint.length, 800)
                    self.assertEqual(joint.bounds[0], joint.bounds[2])
                    daylight = floors[roles["living"]].boundary.intersection(floors[roles["kitchen"]].boundary)
                    self.assertGreaterEqual(daylight.length, 800)
                    doors = [o for o in plan["openings"] if o["kind"] == "door"]
                    front, = [o for o in doors if not o["b"]]
                    self.assertIn(x, front["box"][::2])
                    self.assertEqual(front["a"], roles["entry"])
                    self.assertGreaterEqual(entry.intersection(box(*front["box"])).length, 800)
                    for room in plan["cells"]:
                        if room["role"] != "bedroom":
                            continue
                        door, = [o for o in doors if {o["a"], o["b"]} == {roles["corridor"], room["number"]}]
                        threshold = box(*door["box"])
                        self.assertGreaterEqual(door["clear"], 800)
                        for floor in (hall, floors[room["number"]]):
                            self.assertGreaterEqual(threshold.intersection(floor).length, door["clear"])
                self.assertEqual(len(lengths), 3)

    def test_narrow_frontage_keeps_the_side_when_mirrored(self):
        import json
        from plan_trials import SOURCE, interpret

        text, _, _ = json.loads(SOURCE.read_text(encoding="utf-8"))["programs"]["B03"]
        for east in (False, True):
            brief = text.replace("ouest", "est") if east else text
            parsed = interpret(brief)
            for balanced in (False, True):
                with self.subTest(east=east, balanced=balanced):
                    report, plans = evaluate(brief, parsed["rooms"], parsed["envelope"], balanced=balanced)
                    self.assertEqual(len({p["id"] for p in plans}), 3, report)
                    for plan in plans:
                        self.assertFalse(plan.get("via_living"))
                        entry, = [o for o in plan["openings"] if o["kind"] == "door" and not o["b"]]
                        self.assertEqual(entry["box"][2 if east else 0],
                                         round(plan["width"] * 1000) if east else 0)
                        self.assertTrue(all(c["status"] == "applied" for c in plan["requirements"]))

    def test_permission_preflight_never_solves_or_draws(self):
        _, rooms, _ = data("appartement_76")
        rows = expand(rooms)
        with patch("plan_solver._solve", side_effect=AssertionError), \
                patch("plan_geometry.apartment", side_effect=AssertionError):
            self.assertTrue(living_possible(rows, (11000, 8000, 250, 100, 800)))
            self.assertFalse(living_possible(rows, (4000, 3000, 250, 100, 800)))
