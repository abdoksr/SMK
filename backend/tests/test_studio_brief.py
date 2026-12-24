"""Regression briefs for the studio. Preserve the original punctuation and line breaks."""
from pathlib import Path
import unittest

from brief_interpreter import analyse, envelope


STUDIO = Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")


class StudioBrief(unittest.TestCase):
    def test_exact_studio_text(self):
        result = analyse(STUDIO)
        self.assertEqual(result["rooms"], [
            dict(name="Entrée", count=1, group="circulation", area=3),
            dict(name="Séjour avec coin nuit", count=1, group="living", area=18),
            dict(name="Cuisine ouverte", count=1, group="service", area=5),
            dict(name="Salle d'eau avec WC", count=1, group="service", area=4),
        ])
        self.assertEqual(result["envelope"], dict(width=7, depth=5, wall=.2, partition=.1, min_door=.8))
        self.assertEqual(result["constraints"], [
            "entrée au nord, grande fenêtre au sud, salle d'eau accessible depuis l'entrée, porte de 80 cm minimum.",
        ])
        self.assertIn("Dessine les murs, portes, fenêtres et cotes sur des calques séparés.", result["instructions"])
        self.assertIn("Présente d'abord ton interprétation et attends ma validation.", result["notes"])
        self.assertEqual(analyse(STUDIO.replace("\n", "\\\r\n")), result)

    def test_english_compound_labels_and_metric_units(self):
        text = ("Building envelope: 7 250 × 5 000 mm. Exterior walls: 200 mm. Interior walls 0.10 m.\n"
                "Rooms:\n- Living room with sleeping area: 18 sqm\n- Bathroom with WC: 4 sqm\n"
                "Constraints: entry to the north, bathroom reached\nfrom the entry, minimum door width 80 cm.\n"
                "Draw walls and windows on separate layers.\nWait for my approval.")
        result = analyse(text, "en")
        self.assertEqual(result["envelope"], dict(width=7.25, depth=5, wall=.2, partition=.1, min_door=.8))
        self.assertEqual(result["rooms"], [
            dict(name="Living room with sleeping area", area=18, count=1, group="living"),
            dict(name="Bathroom with WC", area=4, count=1, group="service"),
        ])
        self.assertEqual(result["constraints"], [
            "entry to the north, bathroom reached from the entry, minimum door width 80 cm.",
        ])

    def test_with_still_separates_independently_measured_rooms(self):
        for text in ("Salon 20 m² avec terrasse 8 m²", "Living room 20 sqm with terrace 8 sqm"):
            with self.subTest(text=text):
                rooms = analyse(text)["rooms"]
                self.assertEqual([(r["group"], r["area"]) for r in rooms], [("living", 20), ("outdoor", 8)])

    def test_postfix_with_keeps_annotation_without_inventing_a_room(self):
        line = "Salle d’eau de 4 m² avec WC"
        result = analyse(line)
        self.assertEqual(result["rooms"], [dict(name="Salle d’eau", count=1, group="service", area=4)])
        self.assertIn(line, result["notes"])

    def test_option_b_does_not_assign_door_width_or_use_area_as_depth(self):
        text = Path(__file__).with_name("appartement_b.txt").read_text(encoding="utf-8")
        self.assertEqual(envelope(text), dict(width=13, depth=8.5, wall=.25, partition=.10))

    def test_dimensions_are_explicit_and_scoped(self):
        self.assertEqual(envelope("Enveloppe extérieure de 7,50 m sur 500 cm. Porte de 90 cm."),
                         dict(width=7.5, depth=5))
        self.assertEqual(envelope("Enveloppe : 7 x 5 m. Murs extérieurs 20 cm. Murs extérieurs 25 cm."),
                         dict(width=7, depth=5))
        for text in ("terrain 7 x 5 m", "Plot 8m by 6m, kitchen 3 m by 2 m", "Studio de 35 m²",
                     "Largeur 7 m. Murs extérieurs 20 cm", "Enveloppe 7 x 5 m ou 8 x 6 m",
                     "Enveloppe 7 x 5 m. Enveloppe 8 x 6 m.", "Enveloppe 7 x 5 m²",
                     "Enveloppe 7 x 5", "Enveloppe 7 x 0 m", "Enveloppe -7 x 5 m",
                     "Terrain de dimensions extérieures 15 x 18 m", "Cuisine de dimensions extérieures 2 x 3 m",
                     "Enveloppe 7 x 5 m" + " " * 4000):
            with self.subTest(text=text):
                self.assertEqual(envelope(text), {})
                self.assertNotIn("envelope", analyse(text))
