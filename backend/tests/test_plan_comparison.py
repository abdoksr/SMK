"""Measured comparison of approved alternatives on the unchanged five briefs."""
from itertools import combinations
import unittest

from test_architecture_engine import data
import architecture_engine as engine
from plan_comparison import WEIGHTS, different, quality, shortlist
from plan_quality import audit


class Comparison(unittest.TestCase):
    def test_do_not_fall_back_to_rectangle_when_site_constraints_are_incomplete(self):
        text, rooms, env = data("studio")
        for extra in ("Retrait de 2 x 2 m.", "R+1.", "Murs existants à conserver.", "Existing walls."):
            with self.subTest(extra=extra):
                report, plans = engine.evaluate(extra + "\n" + text, rooms, env, balanced=True)
                self.assertFalse(plans)
                self.assertIsNone(report["token"])
                self.assertIn(report["issues"][0]["id"], ("FOOTPRINT", "SCOPE"))

    def test_compare_distinct_feasible_layouts(self):
        for name in ("studio", "appartement_76", "appartement_b", "verification_a", "verification_b"):
            with self.subTest(name=name):
                report, plans = engine.evaluate(*data(name), balanced=True)
                self.assertEqual(len(plans), 3)
                self.assertTrue(all(different(a, b) >= .025 for a, b in combinations(plans, 2)))
                scores = []
                for v, p in zip(report["variants"], plans, strict=True):
                    self.assertEqual(audit(p), [])
                    self.assertEqual(v["metrics"], p["metrics"])
                    self.assertEqual(v["metrics"].keys(), WEIGHTS.keys())
                    self.assertTrue(all(0 <= x <= 100 for x in v["metrics"].values()))
                    scores.append(round(sum(v["metrics"][k]*w for k, w in WEIGHTS.items())/100, 2))
                    self.assertEqual(scores[-1], v["score"])
                self.assertEqual(scores, sorted(scores, reverse=True))

    def test_same_layout_does_not_count_twice_and_missing_windows_reduce_score(self):
        report, plans = engine.evaluate(*data("studio"), balanced=True)
        p = plans[0]
        self.assertEqual(len(shortlist([p, p])), 1)
        p["openings"] = [o for o in p["openings"] if o["kind"] != "window"]
        score, _ = quality(p, lambda fr, en: fr)
        self.assertEqual(p["metrics"]["daylight"], 0)
        self.assertLess(score, report["variants"][0]["score"])
