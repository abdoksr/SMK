"""P7. Check connections on the furnished drawings independently from the scores."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

from architecture_engine import evaluate
from brief_interpreter import analyse
from plan_circulation import describe, links, walkable
from preview_check import verify_circulation
from studio_plan import rect

CASES = json.loads(Path(__file__).with_name("circulation.json").read_text(encoding="utf-8"))


def study(text, balanced=False):
    parsed = analyse(text, "fr")
    return evaluate(text, parsed["rooms"], parsed["envelope"], "fr", balanced=balanced)


class Circulation(unittest.TestCase):
    def test_preflight_uses_exact_benchmark_inputs(self):
        script = Path(__file__).resolve().parents[2] / "test_puissance_smk.py"
        with patch.object(sys, "path", list(sys.path)):
            original = runpy.run_path(str(script))["CASES"]
        self.assertEqual(CASES, [list(c[2:]) for c in original])

    def test_both_modes_on_full_synthetic_corpus(self):
        with self.assertLogs("smk.check", level="INFO") as logs:
            verify_circulation()
        for mode in ("standard", "balanced"):
            self.assertRegex("\n".join(logs.output),
                             f"SMK217 mode={mode} cases=16 (trios=12 distinct=12 expected_refusals=3 missing=1"
                             "|trios=13 distinct=13 expected_refusals=3 missing=0) write=none")

    def test_furniture_can_block_an_apparent_800_mm_door(self):
        plan = dict(cells=[dict(number=1, role="entry", polygon=rect(0, 0, 2000, 2400)),
                           dict(number=2, role="office", polygon=rect(2100, 0, 4700, 2400))],
                    openings=[dict(kind="door", a=1, b=2, clear=800, box=[2000, 750, 2100, 1650])],
                    objects=[])
        self.assertEqual(walkable(plan), {("entry", "office")})
        plan["objects"].append(dict(polygon=rect(2100, 500, 2600, 1900)))
        self.assertEqual(links(plan), {("entry", "office")})
        self.assertFalse(walkable(plan))

    def test_no_credit_for_style_position_numbering_or_mirror(self):
        rooms = [dict(number=1, role="corridor"), dict(number=2, role="bedroom"), dict(number=3, role="bedroom")]
        door = dict(a=1, b=2, kind="door", clear=800, box=[0, 0, 900, 100])
        graph = links(dict(cells=rooms, openings=[door]))
        other = dict(door, a=3, b=1, kind="open", box=[1100, 0, 2000, 100])
        self.assertEqual(graph, links(dict(cells=rooms, openings=[other, other])))
        self.assertFalse(links(dict(cells=rooms, openings=[dict(other, clear=799)])))

    def test_office_and_bath_have_three_distinct_routes_in_each_mode(self):
        text = next(t for _, t, _, _ in CASES if "Bureau" in t)
        for mode in (False, True):
            report, plans = study(text, mode)
            self.assertEqual(len(plans), 3)
            paths = set()
            for plan, summary in zip(plans, report["variants"], strict=True):
                network = walkable(plan)
                self.assertEqual(links(plan), network)
                self.assertIn(("corridor", "entry"), network)
                self.assertIn(("bedroom", "corridor"), network)
                paths.add((("entry", "office") in network, ("bath", "entry") in network))
                self.assertIn("Accès directs depuis l’entrée", " ".join(summary["reasons"]))
            self.assertEqual(paths, {(True, False), (False, True), (False, False)})
            # If a limited brief only admits repeated connections, disclose them.
            rows = [dict(reasons=[]), dict(reasons=[])]
            describe([plans[0], plans[0]], rows, lambda fr, en: fr)
            self.assertIn("Mêmes liaisons que la variante 2", rows[0]["reasons"][0])

    def test_explicit_kitchen_choice_precedes_diversity(self):
        for word, closed in (("fermée", True), ("ouverte", False)):
            text = next(t for _, t, _, _ in CASES if "Cuisine fermée" in t).replace("fermée", word)
            _, plans = study(text)
            self.assertEqual(len(plans), 3)
            for plan in plans:
                kitchen = next(c for c in plan["cells"] if c["role"] == "kitchen")
                self.assertEqual(bool(kitchen.get("closed")), closed)
                self.assertEqual(sum(o["kind"] == "fridge" for o in plan["objects"]), 1)
                for op in plan["openings"]:
                    if kitchen["number"] in (op["a"], op["b"]) and op["kind"] != "window":
                        self.assertEqual(op["kind"], "door" if closed else "open")
