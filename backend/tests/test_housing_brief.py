"""French and English housing briefs. Synthetic geometry, offline only."""

from copy import deepcopy
import unittest

from architecture_brief import interpret
from architecture_engine import _check, evaluate
from coordination_checks import inspect_plan
from dining import dining_valid
from test_extended_layout import COURT


def rules(text):
    return interpret(text)["program"]["requirements"]


class HousingBrief(unittest.TestCase):
    def test_party_wall_is_not_assumed_blind_without_a_clear_instruction(self):
        for text in (
            "Mur nord mitoyen.", "Façade mitoyenne sans ouverture.",
            "Façade nord mitoyenne sans ouverture sauf dans la cuisine.",
            "Ne pas laisser la façade est aveugle.",
        ):
            with self.subTest(text=text):
                self.assertTrue(any(r["mandatory"] and r["kind"] == "review" for r in rules(text)))

    def test_explicit_sides_and_preferences(self):
        for phrase, sides in (
            ("Façades est et ouest mitoyennes sans ouverture.", ["east", "west"]),
            ("Aucune ouverture sur le mur mitoyen ouest.", ["west"]),
            ("Mur mitoyen nord sans ouvertures.", ["north"]),
            ("Pas d’ouverture sur la façade sud.", ["south"]),
            ("No openings on the west party wall.", ["west"]),
            ("East party wall without openings.", ["east"]),
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual([(r["kind"], r["direction"], r["mandatory"]) for r in rules(phrase)],
                                 [("no_opening", side, True) for side in sides])
        option, = rules("Contraintes : façade sud aveugle si possible.")
        self.assertEqual((option["kind"], option["mandatory"]), ("no_opening", False))

    def test_doors_and_windows_are_checked_on_the_requested_side(self):
        rule, = rules("Façade ouest mitoyenne sans ouverture.")
        plan = dict(width=11, depth=8, openings=[dict(kind="window", box=[5000, 3600, 5250, 5400])])
        self.assertTrue(_check(rule, plan))
        for kind in ("door", "window"):
            op = dict(kind=kind, box=[0, 3200, 250, 4200])
            self.assertFalse(_check(rule, dict(plan, openings=[op])))
        self.assertFalse(_check(rule, dict(plan, footprint={"shape": "L"})))

    def test_blind_sides_are_applied_and_contradictions_block_approval(self):
        text = """Enveloppe extérieure : 11,8 m x 8 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Programme :
Entrée : 5 m²
Séjour : 25 m²
Cuisine : 10 m²
Chambre 1 : 14 m²
Chambre 2 : 12 m²
Salle de bain : 6 m²
WC : 2 m²
Dégagement : 7 m²
Contraintes :
- Entrée au nord.
- Séjour au sud.
- Façades est et ouest mitoyennes sans ouverture."""
        data = interpret(text)
        _, plans = evaluate(text, data["rooms"], data["envelope"])
        self.assertTrue(plans)
        for plan in plans:
            self.assertTrue(all(0 < op["box"][0] <= op["box"][2] < 11800 for op in plan["openings"]))
            self.assertTrue(all(r["status"] == "applied" for r in plan["requirements"]))
        blocked, invalid = evaluate(text + "\n- Façade nord aveugle.", data["rooms"], data["envelope"])
        self.assertFalse(invalid or blocked["token"] or blocked["feasible"])
        self.assertTrue(any("aveugle" in i["location"] for i in blocked["issues"]))

    def test_only_merge_a_known_measured_patio_reference(self):
        for suffix in ("de plain-pied", "de plain pied"):
            intro = "Maison avec patio " + suffix + ".\n"
            parsed = interpret(intro + "Patio : 14 m²")
            self.assertEqual([(r["name"], r["area"]) for r in parsed["rooms"]], [("Patio", 14)])
            self.assertEqual(parsed["program"]["levels"], 1)
            self.assertTrue(any(r["area"] is None for r in interpret(intro)["rooms"]))
        self.assertEqual(len(interpret("Maison avec patio de 8 m².\nPatio : 14 m²")["rooms"]), 2)

    def test_courtyard_fittings_rechecked_after_installation(self):
        source = COURT.replace("patio, de plain-pied", "patio de plain-pied")
        for seats in (4, 6):
            text = source if seats == 4 else source + "\n- Table à manger de 6 places obligatoire."
            data = interpret(text)
            _, plans = evaluate(text, data["rooms"], data["envelope"])
            self.assertEqual(len(plans), 3)
            for plan in plans:
                self.assertEqual(plan["wc_clearance_mm"], 800)
                self.assertTrue(dining_valid(plan))
                self.assertEqual(plan["dining_seats"], seats)
                self.assertEqual(sum(o["kind"] == "fridge" for o in plan["objects"]), 1)
                issues, _ = inspect_plan(plan, data["program"]["requirements"], "fr")
                self.assertFalse([i for i in issues if i["severity"] == "critical"])
            broken = deepcopy(plans[0])
            broken["objects"] = [o for o in broken["objects"] if o["kind"] != "fridge"]
            issues, _ = inspect_plan(broken, data["program"]["requirements"], "fr")
            self.assertIn("FRIDGE_MISSING", [i["id"] for i in issues])
