"""Synthetic single-storey briefs for the additional apartment distributions."""
from collections import Counter
import unittest

from architecture_brief import interpret
from architecture_engine import evaluate
from plan_quality import audit
from plan_solver import expand, rejection

TWO = """Appartement T2 de plain-pied.
Enveloppe extérieure : rectangle de {width} m x {depth} m.
Murs extérieurs : 20 cm. Cloisons : 10 cm.
Programme (surfaces utiles) :
- Entrée : 3 m²
- Séjour : 21 m²
- Cuisine ouverte : 8 m²
- Chambre : 13 m²
- Salle de bain : 5 m²
- WC : 2 m²
- Dégagement : 4 m²
Contraintes :
- Entrée au nord.
- Cuisine ouverte sur le séjour.
"""

THREE = """Appartement T3 de plain-pied.
Enveloppe extérieure : rectangle de 11 m x 8 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Programme (surfaces utiles) :
- Entrée : 4 m²
- Séjour : 19 m²
- Cuisine fermée : 9 m²
- Chambre 1 : 12 m²
- Chambre 2 : 10 m²
- Bureau : 7 m²
- Salle d’eau 1 : 4 m²
- Salle d’eau 2 : 4 m²
- WC : 2 m²
- Dégagement : 6 m²
Contraintes :
- Entrée au nord.
- Séjour au sud.
- Les deux chambres sont desservies par le dégagement.
"""


class ApartmentSearch(unittest.TestCase):
    def solve(self, text):
        parsed = interpret(text)
        report, plans = evaluate(text, parsed["rooms"], parsed["envelope"], balanced=True)
        self.assertTrue(plans, report["issues"])
        for plan in plans:
            self.assertEqual(audit(plan), [])
            self.assertTrue(all(o["clear"] >= 800 for o in plan["openings"] if o["kind"] == "door"))
        return plans

    def test_proportions_with_shallow_bays_and_direct_access(self):
        for w, h in ((9, 7.2), (8.5, 7.6), (8, 8.1), (9.5, 6.8), (10, 6.5),
                     (11, 6), (10.5, 6.2)):
            with self.subTest(width=w, depth=h):
                plans = self.solve(TWO.format(width=w, depth=h))
                self.assertEqual(len({p["id"] for p in plans}), 3)
                routes = []
                for p in plans:
                    self.assertEqual((p["width"], p["depth"]), (w, h))
                    ids = {room["role"]: room["number"] for room in p["cells"]}
                    adjacent = [{op["a"], op["b"]} for op in p["openings"]
                                if op["kind"] != "window" and op["clear"] >= 800]
                    self.assertIn({ids["corridor"], ids["bedroom"]}, adjacent)
                    self.assertIn({ids["kitchen"], ids["living"]}, adjacent)
                    routes.append({ids["entry"], ids["corridor"]} in adjacent)
                self.assertTrue(any(routes))

    def test_initial_program_closed_kitchen_office_and_two_shower_rooms(self):
        for p in self.solve(THREE):
            roles = Counter(c["role"] for c in p["cells"])
            self.assertEqual((roles["office"], roles["bedroom"], roles["bath"]), (1, 2, 2))
            for c in p["cells"]:
                links = [op for op in p["openings"] if c["number"] in (op["a"], op["b"])]
                objects = {o["kind"] for o in p["objects"] if o["cell"] == c["number"]}
                if c["role"] == "kitchen":
                    self.assertEqual({o["kind"] for o in links}, {"door", "window"})
                if c["role"] == "office":
                    self.assertTrue({"desk", "chair"} <= objects)
                    self.assertTrue(any(o["kind"] == "window" for o in links))
                if c["role"] == "bath":
                    self.assertTrue({"shower", "basin"} <= objects)
                    self.assertTrue(any(o["kind"] == "door" for o in links))

    def test_minimum_furniture_module_is_explained_in_both_languages(self):
        rows = expand(interpret(THREE.replace("Bureau : 7", "Bureau : 2"))["rooms"])
        for lang in ("fr", "en"):
            reason, advice = rejection(rows, (11000, 8000, 250, 100, 800), lang)
            self.assertIn("Bureau", reason)
            self.assertIn("×", advice)
