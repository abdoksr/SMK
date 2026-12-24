import random
import unittest
from pathlib import Path

from brief_interpreter import EXAMPLES, analyse


class Brief(unittest.TestCase):
    def test_original_apartment_brief(self):
        text = Path(__file__).with_name("appartement_b.txt").read_text(encoding="utf-8")
        result = analyse(text)
        rooms = result["rooms"]
        self.assertEqual([(r["name"], r["count"], r["area"]) for r in rooms], [
            ("Entrée", 1, 5), ("Séjour", 1, 28), ("Cuisine", 1, 12),
            ("Chambre parentale", 1, 16), ("Chambre 2", 1, 12), ("Chambre 3", 1, 11),
            ("Salle de bain", 1, 6), ("WC", 1, 2), ("Dégagement", 1, 8),
        ])
        self.assertEqual([r["group"] for r in rooms[3:6]], ["private"] * 3)
        self.assertEqual(sum(r["area"] * r["count"] for r in rooms), 100)
        self.assertEqual(result["constraints"], [
            "Entrée au nord ; séjour et chambre parentale au sud.",
            "Cuisine ouverte sur le séjour.",
            "WC séparé, sans accès direct depuis le séjour ou la cuisine.",
            "Chaque chambre a une fenêtre et un accès par le dégagement.",
        ])
        for line in result["constraints"]:
            self.assertEqual(result["notes"].count(line), 1)
        self.assertIn("Attends ma validation.", result["notes"][-1])
        self.assertEqual(analyse(text.replace("\n", "\\\n")), result)

    def test_constraints_before_numbered_rooms(self):
        text = ("Constraints:\r\n\r\n- Kitchen open to the living room.\r\n"
                "- Bedroom 2 needs a window and a door.\r\n"
                "Room schedule:\r\nBedroom 2: 11.5 sqm\r\nOffice 1: 3m x 4m\r\n"
                "2 bedrooms of 14 sqm each")
        result = analyse(text, "en")
        self.assertEqual([(r["name"], r["count"], r["area"]) for r in result["rooms"]], [
            ("Bedroom 2", 1, 11.5), ("Office 1", 1, 12), ("bedrooms", 2, 14),
        ])
        self.assertEqual(result["constraints"], ["Kitchen open to the living room.",
                                                 "Bedroom 2 needs a window and a door."])

    def test_inline_constraint_and_ambiguous_numbers(self):
        result = analyse("Programme : Chambre 2 : 12 m²\nContraintes : Chambre 2 au sud.")
        self.assertEqual(len(result["rooms"]), 1)
        self.assertEqual(result["constraints"], ["Chambre 2 au sud."])
        for ambiguous in ("Salon 12 à 15 m²", "Chambre 2-3 : 12 m²", "Bureau 2000 : 12 m²"):
            self.assertFalse(any(r["area"] for r in analyse(ambiguous)["rooms"]))

    def test_khaoula_schedule(self):
        result = analyse("Salon 24 m², cuisine 12 m², 2 chambres de 14 m² chacune, "
                         "salle de bains 6 m². Prévoir un accès au jardin.")
        rooms = result["rooms"]
        self.assertEqual([r["group"] for r in rooms], ["living", "service", "private", "service"])
        self.assertEqual(sum(r["count"] for r in rooms), 5)
        self.assertEqual(sum(r["area"] * r["count"] for r in rooms), 70)
        self.assertEqual(result["notes"], ["Prévoir un accès au jardin"])
        self.assertIn(result["notes"][0], result["instructions"])

    def test_held_out_unseen_names(self):
        examples = {"grand salon marocain": "living", "terrasse sud": "outdoor",
                    "narrow entrance hall": "circulation", "attic bedroom": "private",
                    "chambre parentale lumineuse": "private", "petite cuisine": "service",
                    "salle d'eau attenante": "service", "covered balcony": "outdoor"}
        for label, expected in examples.items():
            with self.subTest(label=label):
                self.assertFalse(any(label in values for values in EXAMPLES.values()))
                self.assertEqual(analyse(label + " 10 m2")["rooms"][0]["group"], expected)

    def test_english_decimal_and_metric_sizes(self):
        result = analyse("I need two bedrooms of 11 sqm each, kitchen 3m x 4m, home office 9.6 m². "
                         "Bathroom 150 cm × 250 cm. Hall 3500 x 3100 mm. Keep a view of the courtyard.", "en")
        self.assertEqual([(r["count"], r["area"]) for r in result["rooms"]],
                         [(2, 11), (1, 12), (1, 9.6), (1, 3.75), (1, 10.85)])
        self.assertEqual(result["notes"], ["Keep a view of the courtyard"])

    def test_site_and_total_are_not_rooms(self):
        result = analyse("Maison de 100 m² sur terrain de 15 x 18 m avec une chambre de 12,5 m². "
                         "Total 90 m². Sans garage. Lotissement 800 m². Budget 1200. Contact client.")
        self.assertEqual(result["rooms"], [dict(name="chambre", area=12.5, count=1, group="private")])
        self.assertEqual(len(result["notes"]), 6)

    def test_ambiguous_surface_abstention(self):
        for text in ("2 chambres de 22 m² au total", "3 chambres 24 m²", "WC 0 m²", "salon 12.345 m²",
                     "séjour 99999m²", "dressing 4 x 3", "cuisine", "studio 8 à 11m²", "salon -5m2",
                     "bureau de 8m² minimum", "salon 15m2 ou 20m2", "3 chambres de 36 m² réunies"):
            with self.subTest(text=text):
                report = analyse(text)
                self.assertTrue(report["notes"])
                self.assertTrue(all(r["area"] is None for r in report["rooms"]))

    def test_review_context_and_caps(self):
        result = analyse("Chambre donnant sur le jardin 15 m²")
        self.assertEqual(result["rooms"][0]["group"], "private")
        self.assertTrue(result["notes"])
        self.assertEqual(analyse("31 bureaux de 12 m²")["rooms"], [])
        self.assertEqual(len(analyse("30 bureaux de 12m² et un garage 12m²")["rooms"]), 1)
        self.assertFalse(analyse("salon 18 m²" + " " * 4000)["rooms"])

    def test_free_input(self):
        rng = random.Random(284)
        for text in ("", None, "3" * 3900 + " chambres", " ".join(["a"] * 1600),
                     *(rng.randbytes(150).decode("latin1") for _ in range(150))):
            result = analyse(text)
            self.assertLessEqual(sum(r["count"] for r in result["rooms"]), 30)
