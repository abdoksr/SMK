"""Real apartment geometries before coordinator arbitration. No fixed solution IDs."""
from copy import deepcopy
from io import StringIO
import unittest

import ezdxf
from shapely import LineString, Polygon, box, union_all

from architecture_cad import _strokes
from architecture_engine import _candidates, evaluate
from architectural_coordinator import coordinate
from architecture_files import dxf
from brief_interpreter import analyse
from furnishing import improve
from plan_circulation import links, walkable
from plan_quality import audit, private_route
from plan_solver import expand
from repair_agents import proposals, translated_fixture
import test_wc_clearance


def apartment(name):
    width, depth, areas = test_wc_clearance.BRIEFS[name]
    parsed = analyse(test_wc_clearance.brief(width, depth, areas), "fr")
    size = round(width*1000), round(depth*1000), 250, 100, 800
    p = next(_candidates(expand(parsed["rooms"]), parsed["rooms"], parsed["envelope"], size, False, "fr"))
    p["wc_clearance_mm"] = 800
    return p


def locate(plan, role, kind):
    n, = (c["number"] for c in plan["cells"] if c["role"] == role)
    return next(i for i, o in enumerate(plan["objects"], 1) if o["cell"] == n and o["kind"] == kind)


def obstacle(plan, role, kind, offset):
    index = locate(plan, role, kind)
    return translated_fixture(plan, index, *offset), index


class RepairAgents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = apartment("T2")
        cls.t2 = improve(deepcopy(cls.raw))
        cls.t3 = improve(apartment("T3"))

    def test_p8_01_door_or_fixture_independent_alternatives(self):
        q, index = obstacle(self.t2, "bedroom", "wardrobe", (-1850, 0))
        initial = deepcopy(q)
        problem = next(e for e in audit(q) if e["id"] == "SWING_COLLISION")
        ticket = dict(problem, category=problem["id"], owner="openings_agent")
        alternatives = list(proposals(q, ticket))
        self.assertGreaterEqual(len(alternatives), 2)
        self.assertLessEqual(len(alternatives), 6)
        self.assertEqual(initial, q)
        shifted = next(p for _, p in alternatives if p["openings"] != q["openings"])
        self.assertNotEqual(shifted["geometry"]["partitions"], q["geometry"]["partitions"])
        self.assertNotEqual(shifted["geometry"]["doors"], q["geometry"]["doors"])
        self.assertEqual(shifted["objects"], q["objects"])
        moved = next(p for _, p in alternatives if p["objects"] != q["objects"])
        self.assertEqual(moved["openings"], q["openings"])
        self.assertEqual(moved["geometry"]["partitions"], q["geometry"]["partitions"])
        for plan in (moved, shifted):
            self.assertFalse(audit(plan))
            self.assertTrue(private_route(plan))
            self.assertEqual(links(plan), walkable(plan))
            model = ezdxf.read(StringIO(dxf(plan, "fr").decode())).modelspace()
            paths = union_all([LineString(path) for path in _strokes(model.groupby("layer")["SMK-MOBILIER"])])
            self.assertTrue(paths.covers(Polygon(plan["objects"][index-1]["polygon"]).boundary))
        moved["objects"].clear()
        self.assertEqual(shifted["objects"], q["objects"])
        self.assertEqual(initial, q)

    def test_p8_02_fold_before_rechecking_clearance(self):
        self.assertIn("WC_CLEARANCE", {e["id"] for e in audit(self.raw)})
        before = deepcopy(self.raw)
        (action, repaired), = proposals(self.raw, dict(category="WC_CLEARANCE", lang="en"))
        self.assertIn("folding door", action)
        self.assertEqual(self.raw, before)
        self.assertEqual(self.raw["objects"], repaired["objects"])
        self.assertFalse(audit(repaired))
        test_wc_clearance.WCClearance().measure(repaired)
        self.assertFalse(list(proposals(repaired, dict(category="WC_CLEARANCE"))))

    def test_p8_03_restore_route_through_entrance(self):
        q, _ = obstacle(self.t3, "entry", "wardrobe", (0, -1500))
        self.assertFalse(private_route(q))
        self.assertIn(("corridor", "entry"), links(q)-walkable(q))
        opening = next(i for i, o in enumerate(q["openings"], 1) if o["kind"] == "open"
                       and {o["a"], o["b"]} == {1, 8})
        changes = proposals(q, dict(category="PASSAGE_BLOCKED", opening_index=opening,
                                    location="Entrée / Dégagement", owner="circulation_agent"))
        self.assertTrue(any(private_route(p) and links(p) == walkable(p) and not audit(p) for _, p in changes))

    def test_p8_06_clear_window_without_moving_facade(self):
        q, index = obstacle(self.t2, "bedroom", "wardrobe", (-1900, 3135))
        item = q["objects"][index-1]
        window = next(box(*o["box"]) for o in q["openings"] if o["kind"] == "window" and o["a"] == item["cell"])
        self.assertGreater(Polygon(item["polygon"]).intersection(window).length, 0)
        _, fixed = next(proposals(q, dict(category="WINDOW_BLOCKED", object_index=index, lang="en")))
        self.assertGreater(Polygon(fixed["objects"][index-1]["polygon"]).distance(window), 0)
        self.assertEqual(q["geometry"]["windows"], fixed["geometry"]["windows"])
        self.assertEqual(q["geometry"]["walls"], fixed["geometry"]["walls"])
        self.assertFalse(audit(fixed))

    def test_p8_07_some_real_local_repairs_block_another_passage(self):
        q, index = obstacle(self.t2, "bath", "shower", (-1050, 0))
        self.assertIn("SHOWER_WINDOW", {e["id"] for e in audit(q)})
        findings = [{e["id"] for e in audit(p)}
                    for _, p in proposals(q, dict(category="SHOWER_WINDOW", object_index=index))]
        self.assertTrue(any("UNREACHABLE" in f and "SHOWER_WINDOW" not in f for f in findings))
        self.assertIn(set(), findings)

    def test_collision_budget_keeps_both_objects_in_play(self):
        """A high cabinet masks the window and the bed overlaps the cabinet.

        Taking three bed moves first used up all the furniture trials. Each
        case had a one-step solution preserving the bed AND closet access.
        """
        shallow = test_wc_clearance.brief(10, 6.5, test_wc_clearance.BRIEFS["T2"][2])
        east = test_wc_clearance.brief(*test_wc_clearance.BRIEFS["T3"]).split("Contraintes :")[0]
        east += "Contraintes :\n- Entrée à l'est.\n"
        for text, balanced, variant in ((shallow, False, 2), (shallow, True, 2), (east, False, 3)):
            with self.subTest(balanced=balanced, variant=variant):
                parsed = analyse(text, "fr")
                _, plans = evaluate(text, parsed["rooms"], parsed["envelope"], balanced=balanced)
                plan = plans[variant-1]
                n = min(c["number"] for c in plan["cells"] if c["role"] == "bedroom")
                index, item = next((i, o) for i, o in enumerate(plan["objects"], 1)
                                   if o["cell"] == n and o["kind"] == "wardrobe")
                window = next(box(*o["box"]) for o in plan["openings"] if o["a"] == n and o["kind"] == "window")
                shape = Polygon(item["polygon"])
                dx = round(window.centroid.x-shape.centroid.x)
                dy = round(window.bounds[1]-shape.bounds[3])
                blocked = translated_fixture(plan, index, dx, dy)
                issue = next(e for e in audit(blocked) if e["id"] == "COLLISION")
                candidates = list(proposals(blocked, dict(issue, category="COLLISION")))
                self.assertTrue(any(p["objects"][index-1] != blocked["objects"][index-1]
                                    for _, p in candidates[:2]))
                result = coordinate(blocked)
                self.assertEqual(result.analysis["outcome"], "REPAIRED")
                self.assertFalse(any(e["id"] == "FITTING_ACCESS" for e in result.issues))
                self.assertEqual([i for i, (a, b) in enumerate(zip(blocked["objects"], result.plan["objects"],
                                                                   strict=True), 1) if a != b], [index])
                self.assertEqual(blocked["openings"], result.plan["openings"])

    def test_missing_symbol_prevents_phantom_translation(self):
        q = deepcopy(self.t2)
        q["geometry"]["fixtures"].clear()
        with self.assertRaises(ValueError):
            obstacle(q, "bedroom", "wardrobe", (-100, 0))
