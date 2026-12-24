"""P8 arbitration on actual solver drawings. No network or saved client fixture."""
from copy import deepcopy
import unittest

from architectural_coordinator import Budget, coordinate
from architecture_engine import evaluate
from architecture_files import dxf, pdf
from brief_interpreter import analyse
from coordination_checks import inspect_plan
from furnishing import improve
from plan_circulation import walkable
from plan_diversity import Allocation
from plan_quality import audit, private_route
from preview_check import replay_coordination
from repair_agents import proposals
from test_partition_bounds import TWO_BATHS
from test_repair_agents import apartment, obstacle
from test_wc_clearance import brief, BRIEFS


def run_apartment(text, balanced=False, **options):
    data = analyse(text, "fr")
    return evaluate(text, data["rooms"], data["envelope"], balanced=balanced, **options)


class Coordinator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t2 = improve(apartment("T2"))
        cls.t3 = improve(apartment("T3"))
        cls.door, cls.index = obstacle(cls.t2, "bedroom", "wardrobe", (-1850, 0))
        cls.window, _ = obstacle(cls.t2, "bedroom", "wardrobe", (-1900, 3135))

    def repaired(self, source, **kwargs):
        previous = deepcopy(source)
        r = coordinate(source, **kwargs)
        self.assertEqual(source, previous)
        self.assertEqual(r.analysis["outcome"], "REPAIRED")
        self.assertTrue(r.analysis["checked"])
        self.assertNotEqual(r.analysis["model_revision"], r.analysis["source_revision"])
        self.assertFalse(audit(r.plan))
        self.assertTrue(private_route(r.plan))
        self.assertFalse([i for i in inspect_plan(r.plan, (), "fr")[0] if i["severity"] == "critical"])
        # Only annotation anchors move to avoid the repositioned fixtures.
        def physical(p):
            return [{k: v for k, v in c.items() if k != "label"} for c in p["cells"]]
        self.assertEqual(physical(source), physical(r.plan))
        self.assertEqual(source["envelope"], r.plan["envelope"])
        for ticket in r.analysis["tickets"]:
            if ticket["severity"] == "CRITICAL":
                self.assertEqual(ticket["status"], "RESOLVED")
                self.assertEqual(ticket["history"][:2], ["DETECTED", "ASSIGNED"])
                self.assertEqual(ticket["history"][-2:], ["REPAIRING", "RESOLVED"])
                self.assertTrue(ticket["resolution"])
        return r

    def test_p8_01_collision(self):
        r = self.repaired(self.door)
        self.assertIn("SWING_COLLISION", {t["category"] for t in r.analysis["tickets"]})

    def test_p8_02_real_wc_drafts_and_no_observer_aliasing(self):
        observed = {}

        def snapshot(before, after, journal):
            observed[journal["model_revision"]] = before
            after.clear()
            journal.clear()

        report, plans = run_apartment(brief(*BRIEFS["T2"]), observer=snapshot)
        self.assertEqual(len(plans), 3)
        self.assertEqual(report["auto_corrections"], 3)
        self.assertGreater(report["coordination"]["solver"]["solved"], 0)
        for p, summary in zip(plans, report["variants"]):
            j = p["coordination"]
            self.assertEqual(j, summary["coordination"])
            src = observed[j["model_revision"]]
            self.assertIn("WC_CLEARANCE", {i["id"] for i in audit(src)})
            t = next(t for t in j["tickets"] if t["category"] == "WC_CLEARANCE")
            self.assertEqual(t["conflict_with"], "WC_USAGE_ZONE")
            self.assertEqual(t["clearance_mm"], 800)
            self.assertEqual(t["status"], "RESOLVED")
            self.assertTrue(j["checked"])
            self.assertFalse(audit(p))

    def test_p8_03_private_route(self):
        p, _ = obstacle(self.t3, "entry", "wardrobe", (0, -1500))
        self.assertFalse(private_route(p))
        r = self.repaired(p)
        self.assertIn("PASSAGE_BLOCKED", {t["category"] for t in r.analysis["tickets"]})

    def rejected(self, p, code):
        previous = deepcopy(p)
        r = coordinate(p)
        self.assertEqual(p, previous)
        self.assertIsNone(r.plan)
        self.assertFalse(r.analysis["checked"])
        self.assertIn(code, {t["category"] for t in r.analysis["tickets"]})
        self.assertFalse(any(t["status"] == "RESOLVED" for t in r.analysis["tickets"]))

    def test_p8_04_overlapping_rooms(self):
        p = deepcopy(self.t2)
        p["cells"][0]["polygon"] = p["cells"][1]["polygon"]
        self.rejected(p, "OVERLAP")

    def test_p8_05_footprint(self):
        p = deepcopy(self.t2)
        c = p["cells"][0]
        c["polygon"] = [[x+round(p["width"]*1000), y] for x, y in c["polygon"]]
        self.rejected(p, "OUTSIDE")

    def test_p8_06_tall_unit_against_glazing(self):
        r = self.repaired(self.window)
        self.assertEqual(r.plan["openings"], self.window["openings"])
        self.assertEqual(r.analysis["tickets"][0]["category"], "WINDOW_BLOCKED")

    def test_p8_07_15_real_regression_discarded_and_snapshot_restored(self):
        q, _ = obstacle(self.t2, "bath", "shower", (-1050, 0))
        r = self.repaired(q)
        self.assertGreater(r.analysis["regressions"], 0)
        failed = next(e for e in r.analysis["events"] if e.get("reason") == "REGRESSION")
        self.assertEqual(failed["restored"], r.analysis["source_revision"])
        self.assertNotEqual(failed["revision"], r.analysis["model_revision"])
        self.assertTrue(all(t["status"] == "RECHECK_FAILED" for t in failed["conflicts"]))
        self.assertIn("UNREACHABLE", {t["category"] for t in failed["conflicts"]})

    def test_p8_08_earlier_opening_choice_prevents_later_furniture_repair(self):
        blocked, proof = replay_coordination(self.t2, ())
        r = self.repaired(blocked)
        self.assertEqual(proof.analysis, r.analysis)
        events = r.analysis["events"]
        self.assertEqual(events[0]["action"], "TRIAL")
        self.assertEqual(events[1]["reason"], "DEAD_END")
        self.assertEqual(events[0]["revision"], events[1]["revision"])
        self.assertEqual(events[1]["restored"], r.analysis["source_revision"])
        self.assertEqual(sum(e["action"] == "COMMIT" for e in events), 2)
        self.assertEqual(r.plan["openings"], blocked["openings"])
        self.assertEqual(sum(x != y for x, y in zip(r.plan["objects"], blocked["objects"])), 2)
        self.assertEqual(r.analysis, coordinate(blocked).analysis)

    def test_p8_09_compare_several_and_keep_best_when_interrupted(self):
        r = self.repaired(self.door)
        self.assertGreaterEqual(r.analysis["solutions"], 2)
        limited = self.repaired(self.door, budget=Budget(attempts=1))
        self.assertTrue(limited.analysis["budget_exhausted"])
        self.assertEqual(limited.analysis["solutions"], 1)

    def test_p8_10_budget_is_not_an_impossibility_proof(self):
        for limit in (Budget(attempts=0), Budget(depth=0), Budget(seconds=0)):
            r = coordinate(self.window, budget=limit)
            self.assertIsNone(r.plan)
            self.assertEqual(r.analysis["outcome"], "BUDGET_EXHAUSTED")
            self.assertFalse(r.analysis["checked"])

    def test_p8_11_duplicate_search_states_not_expanded(self):
        # Two disciplines can independently offer exactly the same move.
        def shared_moves(p, t):
            for move in proposals(p, t):
                yield move
                yield deepcopy(move)
        r = self.repaired(self.window, propose=shared_moves)
        self.assertGreater(r.analysis["loops"], 0)
        self.assertEqual(r.analysis["solutions"], 1)
        self.assertLessEqual(r.analysis["attempts"], 6)

    def test_p8_12_three_real_options_both_modes(self):
        for mode in (False, True):
            report, plans = run_apartment(brief(*BRIEFS["T3"]), mode)
            self.assertEqual(len({walkable(p) for p in plans}), 3)
            self.assertEqual(len({Allocation(p).key for p in plans}), 3)
            self.assertEqual(report["coordination"]["networks"], 3)

    def test_p8_13_no_admissible_change_to_locked_room(self):
        p = deepcopy(self.window)
        room = p["objects"][self.index-1]["cell"]
        p["revision"] = {"locked_rooms": [room]}
        r = coordinate(p)
        self.assertIsNone(r.plan)
        self.assertEqual(r.analysis["outcome"], "SEARCH_EXHAUSTED")
        self.assertTrue(any(e.get("reason") == "LOCKED" for e in r.analysis["events"]))
        self.assertEqual(r.analysis["source_revision"], r.analysis["model_revision"])

    def test_p8_14_model_bound_vs_impossible_vs_separate_choices(self):
        text = "Enveloppe extérieure : 13 m x 8 m. Murs extérieurs : 25 cm. Cloisons : 10 cm.\n"+TWO_BATHS
        text += "Contraintes :\n- Entrée au nord.\n- Séjour au sud.\n"
        for mode in (False, True):
            report, plans = run_apartment(text, mode)
            self.assertEqual(len(plans), 3)
            self.assertFalse(report.get("requires_living_consent"))
            j = report["coordination"]
            self.assertEqual(j["distribution"], "service_gallery")
            self.assertEqual(j["two_band_bound"]["required"], 4500000)
            self.assertEqual(j["two_band_bound"]["closed_max"], 3913700)
            # The same model limitation still applies to an explicitly open kitchen.
            open_text = text.replace("Cuisine", "Cuisine ouverte")
            refusal, impossible = run_apartment(open_text, mode)
            self.assertFalse(impossible)
            self.assertEqual(refusal["coordination"]["outcome"], "MODEL_LIMIT")
            self.assertFalse(refusal.get("requires_living_consent"))
            self.assertEqual(len(refusal["coordination"]["alternatives"]), 2)
            data = analyse(text, "fr")
            for change in ({"depth": 7.8}, {"partition": 0.16}):
                _, trial = evaluate(text, data["rooms"], {**data["envelope"], **change}, balanced=mode)
                self.assertEqual(len(trial), 3)
                self.assertTrue(all(len(p["cells"]) == 9 and p["requested_area"] == 85 for p in trial))
            self.assertEqual(run_apartment(text.replace("13 m", "8 m"), mode)[0]["coordination"]["outcome"],
                             "INFEASIBLE")

    def test_p8_edit_has_own_revision_and_preserves_fridge(self):
        from test_redistribution import studies, edit, GARDEN
        text, variants = studies("appartement_b")
        original = variants[0]
        _, moved = edit(text, original, GARDEN)
        _, back = edit(text, moved[0], "Déplace la cuisine près de l’entrée")
        for before, after in ((original, moved[0]), (moved[0], back[0])):
            log = after["coordination"]
            self.assertEqual(log["parent_revision"], before["coordination"]["model_revision"])
            self.assertNotEqual(log["parent_revision"], log["model_revision"])
            self.assertTrue(log["checked"])
            self.assertEqual(sum(o["kind"] == "fridge" for o in after["objects"]), 1)
            self.assertFalse(audit(after))

    def test_p8_16_missing_cad_layer_is_not_a_valid_drawing(self):
        for name in ("doors", "windows", "fixtures", "sanitary"):
            with self.subTest(name=name):
                changed = deepcopy(self.t2)
                changed["geometry"][name] = []
                self.rejected(changed, "SYMBOL_MISMATCH")

    def test_p8_16_after_two_step_repair_export_real_geometry(self):
        _, result = replay_coordination(self.t2, ())
        self.assertTrue(dxf(result.plan))
        self.assertTrue(pdf(result.plan).startswith(b"%PDF"))
