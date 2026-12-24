"""Independent audit of the raw opening records in each trio."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    from scripts.verify_circulation import links, series
finally:
    sys.path.pop(0)


def plan():
    return {
        "cells": [
            {"number": 1, "name": "Entrée", "role": "entry"},
            {"number": 2, "name": "Séjour", "role": "living"},
            {"number": 3, "name": "Cuisine", "role": "kitchen"},
            {"number": 4, "name": "Bureau", "role": "office"},
        ],
        "openings": [
            {"kind": "door", "a": 1, "b": 0, "clear": 800},
            {"kind": "open", "a": 1, "b": 2, "clear": 900},
            {"kind": "open", "a": 2, "b": 3, "clear": 1000},
            {"kind": "door", "a": 1, "b": 4, "clear": 900},
        ],
    }


class VerifyCirculation(unittest.TestCase):
    def test_renumbering_reversing_and_splitting_do_not_add_links(self):
        original = plan()
        copy = deepcopy(original)
        copy["id"] = "new"
        copy["cells"].reverse()
        for room in copy["cells"]:
            room["number"] *= 7
        for op in copy["openings"]:
            op["a"], op["b"] = op["b"] * 7, op["a"] * 7
            op["box"] = [0, 0, 900, 100]
        copy["openings"].extend([
            {"kind": "open", "a": 7, "b": 14, "clear": 850},
            {"kind": "open", "a": 7, "b": 21, "clear": 799},
            {"kind": "window", "a": 7, "b": 21, "clear": 1500},
        ])
        self.assertIn(("door", "Entrée", "Extérieur"), links(copy)[1])
        self.assertEqual(series([original, copy, plan()]), (1, 1, False, []))

    def test_same_room_pair_with_different_kind_is_reported_separately(self):
        a, b, c = plan(), plan(), plan()
        b["openings"].append({"kind": "open", "a": 1, "b": 3, "clear": 800})
        c["openings"][2]["kind"] = "door"
        self.assertEqual(series([a, b, c])[:3], (3, 2, True))
        c["openings"][-1]["a"] = 2  # The office now opens to the living room.
        self.assertEqual(series([a, b, c])[:3], (3, 3, False))

    def test_missing_options_and_inconsistent_rooms_cannot_improve_the_count(self):
        with self.assertRaises(ValueError):
            series([plan(), plan()])
        c = plan()
        c["cells"][-1]["name"] = "Chambre"
        with self.assertRaises(ValueError):
            series([plan(), plan(), c])
