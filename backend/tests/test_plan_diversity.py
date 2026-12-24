"""P6. Exercise room allocations, not IDs, furniture or the score of a single plan."""

import json
import unittest
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path

from architecture_brief import interpret
from architecture_engine import evaluate
from dining import dining_valid
from plan_comparison import different, shortlist
from plan_diversity import Allocation, describe, spread
from plan_quality import audit, private_route
from shapely import Polygon, box
from studio_plan import rect
from test_architecture_engine import data
from test_dining_geometry import BRIEF


def sample(split, score=90):
    return {
        "width": 10,
        "depth": 5,
        "score": score,
        "issues": [],
        "cells": [
            {"role": "kitchen", "polygon": rect(0, 0, split, 5000)},
            {"role": "living", "polygon": rect(split, 0, 10000, 5000)},
        ],
    }


class Diversity(unittest.TestCase):
    def test_reflections_point_order_and_room_numbers_are_immaterial(self):
        p = sample(2000)
        p["cells"][1:] = [
            {"role": "bedroom", "polygon": rect(2000, 0, 10000, 2100)},
            {"role": "bedroom", "polygon": rect(2000, 2100, 10000, 5000)},
        ]
        original = deepcopy(p)
        for x, y in product((False, True), repeat=2):
            other = deepcopy(p)
            other["cells"].reverse()
            for i, c in enumerate(other["cells"]):
                c.update(name=str(i), number=i + 9)
                corners = [(10000 - u if x else u, 5000 - v if y else v) for u, v in c["polygon"]]
                c["polygon"] = list(reversed(corners[1:] + corners[:1]))
            self.assertEqual(Allocation(p).key, Allocation(other).key)
            self.assertEqual(different(p, other), 0)
            self.assertEqual(len(shortlist([p, other])), 1)
        self.assertEqual(original, p)

    def test_overlap_and_exact_partition_equivalence_are_separate(self):
        p = sample(2000)
        self.assertAlmostEqual(different(p, sample(3000)), 0.10)
        self.assertLess(different(p, sample(2999)), 0.10)
        q = deepcopy(p)
        q["cells"][1:] = [
            {"role": "living", "polygon": rect(2000, 0, 8000, 5000)},
            {"role": "living", "polygon": rect(8000, 0, 10000, 5000)},
        ]
        self.assertNotEqual(Allocation(p).key, Allocation(q).key)
        self.assertEqual(different(p, q), 0)

    def test_rank_all_three_pairs_and_retain_order(self):
        source = [sample(split, 99 - i) for i, split in enumerate((2500, 2000, 3000, 5000, 2010))]
        for plans in (shortlist(source), list(spread(source, 3))):
            self.assertEqual(len(plans), 3)
            self.assertTrue(all(different(a, b) >= 0.10 for a, b in combinations(plans, 2)))
            self.assertEqual([p["score"] for p in plans], [98, 97, 96])

    def test_close_options_disclosed_before_approval_without_changing_drawings(self):
        plans = [sample(x) for x in (2500, 2520, 3000)]
        original = deepcopy(plans)
        rows = [{"reasons": []} for _ in plans]
        describe(plans, rows, lambda fr, en: en)
        self.assertIn("Similar layout.", rows[0]["reasons"][-1])
        self.assertIn("0.20%", rows[0]["reasons"][-1])
        self.assertEqual(plans, original)

    def test_long_flat_open_kitchen_is_rebuilt_and_checked(self):
        text = BRIEF.format(seats=6).replace("9 m x 7,2 m", "11 m x 6 m")
        program = interpret(text)
        for balanced in (False, True):
            report, plans = evaluate(text, program["rooms"], program["envelope"], balanced=balanced)
            self.assertEqual(len(plans), 3)
            self.assertLessEqual(report["attempts"], 5)
            self.assertEqual(len({Allocation(p).key for p in plans}), 3)
            for a, b in combinations(plans, 2):
                self.assertGreaterEqual(different(a, b), 0.10)
            for p, row in zip(plans, report["variants"], strict=True):
                self.assertNotIn("geometry", row)
                self.assertIn("effet miroir exclu", row["reasons"][-1])
                self.assertTrue(private_route(p) and dining_valid(p))
                self.assertEqual(audit(p), [])
                (kitchen,) = [c for c in p["cells"] if c["role"] == "kitchen"]
                floor = Polygon(kitchen["polygon"])
                (window,) = [
                    o for o in p["openings"] if o["kind"] == "window" and o["a"] == kitchen["number"]
                ]
                self.assertEqual(floor.intersection(box(*window["box"])).length, 1100)
                for obj in p["objects"]:
                    if obj["cell"] == kitchen["number"]:
                        self.assertTrue(floor.covers(Polygon(obj["polygon"])))

    def test_three_distinct_contours_on_additional_programmes(self):
        examples = json.loads(Path(__file__).with_name("design29.json").read_text(encoding="utf-8"))
        for name in ("interior", "office", "villa", "patio", "L", "U", "studio", "verification_a"):
            with self.subTest(name=name):
                text = examples[name] if name in examples else data(name)[0]
                program = interpret(text)
                _, plans = evaluate(text, program["rooms"], program["envelope"], balanced=True)
                self.assertEqual(len(plans), 3)
                self.assertEqual(len({Allocation(p).key for p in plans}), 3)
