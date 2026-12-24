"""P9. Coupled repairs on real solver drawings under the P8 safety gates."""
from copy import deepcopy
import unittest

from shapely import Polygon

from architectural_coordinator import Budget, coordinate
from architecture_files import dxf, pdf
from coordination_checks import contract, inspect_plan
from furnishing import improve
from plan_quality import audit, private_route
from preview_check import joint_obstacle
from repair_agents import proposals, repositioned, translated_fixture
from symbol_coverage import verify_symbols
from test_architectural_coordinator import run_apartment
from test_partition_bounds import TWO_BATHS
from test_repair_agents import apartment


def block_wet_rooms(plan):
    """Move each tray in front of its window. A basin blocks its former corner."""
    draft = deepcopy(plan)
    draft.pop("coordination", None)
    for room in (c for c in plan["cells"] if c["role"] == "bath"):
        floor = Polygon(room["polygon"])
        for kind in ("basin", "shower"):
            i, obj = next((i, obj) for i, obj in enumerate(plan["objects"], 1)
                          if obj["cell"] == room["number"] and obj["kind"] == kind)
            old = Polygon(obj["polygon"])
            if kind == "basin":
                dx, dy = floor.bounds[2]-old.bounds[2], floor.centroid.y-old.centroid.y
            else:
                dx, dy = floor.bounds[0]-old.bounds[0], 0
            draft = translated_fixture(draft, i, round(dx), round(dy))
    return draft


class CoupledRepairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = improve(apartment("T2"))
        cls.bath = joint_obstacle(cls.original, "bath")
        cls.bedroom = joint_obstacle(cls.original, "bedroom")
        cls.both = joint_obstacle(cls.bath, "bedroom")

    def checked(self, source, **options):
        snapshot = deepcopy(source)
        result = coordinate(source, **options)
        self.assertEqual(snapshot, source)
        self.assertEqual(result.analysis["outcome"], "REPAIRED")
        self.assertTrue(result.analysis["checked"])
        self.assertEqual(contract(result.plan), contract(source))
        self.assertEqual(source["openings"], result.plan["openings"])
        self.assertTrue(private_route(result.plan))
        self.assertFalse(audit(result.plan))
        self.assertFalse(verify_symbols(result.plan))
        self.assertFalse([x for x in inspect_plan(result.plan, (), "fr")[0] if x["severity"] == "critical"])
        self.assertFalse([t for t in result.analysis["tickets"]
                          if t["severity"] == "CRITICAL" and t["status"] != "RESOLVED"])
        return result

    def test_door_landing_survives_rejected_shower_move_then_joint_rotation(self):
        # All single-fixture proposals for the shower either fail physically
        # or introduce a critical access issue. The basin is initially legal.
        single = coordinate(self.bath, propose=lambda p, t: proposals(p, t))
        self.assertIsNone(single.plan)
        self.assertEqual(single.analysis["outcome"], "SEARCH_EXHAUSTED")
        self.assertTrue(any(i["category"] == "UNREACHABLE" for e in single.analysis["events"]
                            for i in e.get("conflicts", [])))
        result = self.checked(self.bath)
        events = result.analysis["events"]
        self.assertEqual(events[0]["reason"], "REGRESSION")
        selected, = [e for e in events if e["action"] == "COMMIT"]
        self.assertEqual(selected["method"], "JOINT")
        self.assertIn("Déplacement simultané", selected["detail"])
        self.assertEqual(len(selected["object_indices"]), 2)
        before, after = self.bath["objects"], result.plan["objects"]
        kinds = {before[i-1]["kind"] for i in selected["object_indices"]}
        self.assertEqual(kinds, {"shower", "basin"})
        basin = next(i for i, obj in enumerate(before) if obj["kind"] == "basin")
        def dimensions(item):
            x, y, r, t = Polygon(item["polygon"]).bounds
            return r-x, t-y
        self.assertEqual(dimensions(before[basin])[::-1], dimensions(after[basin]))
        self.assertTrue(dxf(result.plan))
        self.assertTrue(pdf(result.plan).startswith(b"%PDF"))

    def test_wardrobe_cannot_return_to_wall_occupied_by_bed(self):
        single = coordinate(self.bedroom, propose=lambda p, t: proposals(p, t))
        self.assertIsNone(single.plan)
        result = self.checked(self.bedroom, lang="en")
        change, = [e for e in result.analysis["events"] if e["action"] == "COMMIT"]
        self.assertIn("Joint relocation", change["detail"])
        indices = {self.bedroom["objects"][i-1]["kind"]: i-1 for i in change["object_indices"]}
        self.assertEqual(set(indices), {"wardrobe", "bed"})
        bed = Polygon(self.bedroom["objects"][indices["bed"]]["polygon"])
        wardrobe = Polygon(result.plan["objects"][indices["wardrobe"]]["polygon"])
        self.assertGreater(wardrobe.intersection(bed).area, 0)
        self.assertEqual(result.analysis, coordinate(self.bedroom, lang="en").analysis)

    def test_repair_both_wet_rooms_with_fixed_screens(self):
        text = ("Enveloppe extérieure : 13 m x 8 m. Murs extérieurs : 25 cm. Cloisons : 10 cm.\n"
                + TWO_BATHS + "Contraintes :\n- Entrée au nord.\n- Séjour au sud.\n")
        _, plans = run_apartment(text)
        source = plans[0]
        self.assertEqual(source["distribution"], "service_gallery")
        draft = block_wet_rooms(source)
        self.assertEqual([i["id"] for i in audit(draft)], ["SHOWER_WINDOW"]*2)
        result = self.checked(draft)
        actions = [e for e in result.analysis["events"] if e["action"] == "COMMIT"]
        self.assertEqual([e.get("method") for e in actions], ["JOINT", "JOINT"])
        self.assertEqual(source["geometry"]["partitions"], result.plan["geometry"]["partitions"])
        self.assertEqual(len({i for e in actions for i in e["object_indices"]}), 4)
        self.assertEqual(result.analysis["selection"]["components"], 4)
        self.assertLessEqual(result.analysis["attempts"], Budget().attempts)

    def test_two_conflicts_one_global_attempt_and_depth_budget(self):
        # Two rooms need two atomic decisions. Neither the second pass nor
        # the next room gets a fresh clock, trial count or depth allowance.
        for budget in (Budget(attempts=1), Budget(attempts=3), Budget(depth=1), Budget(seconds=0)):
            with self.subTest(budget=budget):
                failed = coordinate(self.both, budget=budget)
                log = failed.analysis
                self.assertIsNone(failed.plan)
                self.assertEqual(log["model_revision"], log["source_revision"])
                self.assertEqual(log["outcome"], "BUDGET_EXHAUSTED")
                self.assertLessEqual(log["attempts"], budget.attempts)
                self.assertTrue(all(e.get("depth", 0) <= budget.depth for e in log["events"]))
                self.assertFalse(any(e["action"] == "COMMIT" for e in log["events"]))
        log = self.checked(self.both, budget=Budget(attempts=4, depth=2)).analysis
        self.assertEqual(log["attempts"], 4)
        self.assertTrue(log["budget_exhausted"])
        chosen = [e for e in log["events"] if e["action"] == "COMMIT"]
        self.assertEqual([e["method"] for e in chosen], ["JOINT", "JOINT"])
        self.assertEqual(log["selection"]["components"], 4)
        self.assertEqual(chosen[-1]["revision"], log["model_revision"])

    def test_protected_or_check_only_input_never_moves(self):
        snapshot = deepcopy(self.bath)
        room = next(c["number"] for c in self.bath["cells"] if c["role"] == "bath")
        protected = coordinate(self.bath, locked_rooms=[room])
        self.assertIsNone(protected.plan)
        self.assertTrue(any(e.get("method") == "JOINT" and e.get("reason") == "LOCKED"
                            for e in protected.analysis["events"]))
        readonly = coordinate(self.bath, check_only=True)
        self.assertFalse(readonly.analysis["events"])
        self.assertIsNone(readonly.plan)
        self.assertEqual(snapshot, self.bath)

    def test_original_single_repair_wins_when_sufficient(self):
        shower = next(i for i, o in enumerate(self.original["objects"], 1) if o["kind"] == "shower")
        blocked = translated_fixture(self.original, shower, -1050, 0)
        result = self.checked(blocked)
        self.assertFalse(any(e.get("method") == "JOINT" for e in result.analysis["events"]))
        self.assertEqual(result.analysis["selection"]["components"], 1)

    def test_rigid_transform_rejects_ambiguous_or_duplicate_indices(self):
        source = deepcopy(self.bath)
        shower = next(i for i, o in enumerate(source["objects"], 1) if o["kind"] == "shower")
        shift = (shower, 0, 10, 0)
        with self.assertRaises(ValueError):
            repositioned(source, [shift, shift])
        with self.assertRaises(ValueError):
            repositioned(source, [(shower, 0.5, 0, 0)])
        self.assertEqual(source, self.bath)
        source["geometry"]["sanitary"].clear()
        with self.assertRaises(ValueError):
            repositioned(source, [shift])
