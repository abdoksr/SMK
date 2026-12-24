"""Dining capacity comes from explicit instructions, never room counts or areas."""

from unittest import TestCase

from pydantic import ValidationError

from architecture_brief import Program, interpret
from brief_dialogue import Unclear, answer


def requirements(text, lang="fr"):
    return interpret(text, lang)["program"]["requirements"]


class DiningBrief(TestCase):
    def test_whole_clauses_in_both_languages(self):
        for text, size, lang in (
            ("Contraintes :\n- Table à manger de 6 places obligatoire.", 6, "fr"),
            ("Prévoir une table de quatre couverts dans le séjour.", 4, "fr"),
            ("Table à manger : six personnes.", 6, "fr"),
            ("Une table avec 4 chaises.", 4, "fr"),
            ("Un coin repas pour six.", 6, "fr"),
            ("4 places à table.", 4, "fr"),
            ("A six-seater dining table required.", 6, "en"),
            ("I need a dining table for six.", 6, "en"),
            ("Constraints: dining table for four people.", 4, "en"),
            ("Add a dining table for 6 in the living room.", 6, "en"),
            ("4-seat table.", 4, "en"),
        ):
            with self.subTest(text=text):
                parsed = interpret(text, lang)
                self.assertEqual(parsed["rooms"], [])
                (rule,) = parsed["program"]["requirements"]
                self.assertEqual((rule["kind"], rule["subject"], rule["seats"]), ("dining", "living", size))
                self.assertTrue(rule["mandatory"])
                self.assertIsNone(rule["value_mm"])
                self.assertIn(rule["source"], text)

    def test_room_count_and_area_kept(self):
        for line, size in (
            ("Séjour de 22 m² avec une table à manger de 6 places.", 6),
            ("Séjour avec une table pour 4 personnes : 22 m²", 4),
            ("Living room 22 sqm with a four-seat dining table", 4),
        ):
            with self.subTest(line=line):
                result = interpret(line)
                (room,) = result["rooms"]
                self.assertEqual((room["count"], room["area"]), (1, 22))
                (dining,) = result["program"]["requirements"]
                self.assertEqual(dining["seats"], size)
        for text in ("Salon et salle à manger 22 m²", "Salle à manger : 6 m²", "4 chambres de 12 m²"):
            self.assertEqual(requirements(text), [])
        label = "Séjour avec coin repas"
        self.assertEqual(interpret(label + " : 22 m²")["rooms"][0]["name"], label)

    def test_no_silent_fallback_on_unsupported_or_ambiguous_requirements(self):
        for line in (
            "Table de 8 places.",
            "Une table pour 4 ou 6 personnes.",
            "Pas de table à manger pour six.",
            "Table ronde de 6 places.",
            "Table 4 places dans la cuisine.",
            "Table de 6 places au nord.",
            "Table à manger de 6 places : 1,2 × 0,75 m.",
            "Dining table for 5.",
            "Dining table for six near the window.",
            "Table 4 places. Table 6 places.",
        ):
            with self.subTest(line=line):
                rules = requirements(line)
                self.assertTrue(rules)
                self.assertTrue(all(r["kind"] == "review" and r["mandatory"] for r in rules))
        (rule,) = requirements("Si possible une table à manger pour 6 personnes.")
        self.assertFalse(rule["mandatory"])
        self.assertEqual(rule["seats"], 6)

    def test_changed_capacity_replays_without_dropping_other_rules(self):
        text = "Contraintes : entrée au nord. Table pour quatre."
        result = answer(text, "Finalement une table de six places.", "fr")
        self.assertEqual(result["program"], interpret(result["text"])["program"])
        orientation, dining = result["program"]["requirements"]
        self.assertEqual(orientation["direction"], "north")
        self.assertEqual(dining["seats"], 6)
        with self.assertRaises(Unclear):
            answer(text, "Table 6 places, table 4 places.", "fr")

    def test_structured_seat_count_is_typed_and_only_present_for_dining(self):
        program = interpret("Contraintes : table à manger 6 places et entrée au nord.")["program"]
        rule, orientation = program["requirements"]
        self.assertNotIn("seats", orientation)
        self.assertEqual(Program.model_validate(program).model_dump(), program)
        for capacity in (8, None, "six"):
            rule["seats"] = capacity
            with self.assertRaises(ValidationError):
                Program.model_validate(program)
