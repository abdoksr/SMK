"""Conversation, manual corrections and project boundary regressions."""
import unittest

from architecture_brief import interpret
from brief_dialogue import answer, describe, Unclear


class Draft(unittest.TestCase):
    def test_prose_and_typo_without_default_areas(self):
        text = ("Génère un studio de 35 m² avec une cuisne ouverte, une salle de bain, un coin nuit séparé, "
                "un espace de rangement et une grande fenêtre donnant sur le salon.")
        parsed = interpret(text)
        dialogue = describe(text, parsed, "fr")
        self.assertEqual(dialogue["corrections"], ["cuisne → cuisine"])
        self.assertEqual([r["name"] for r in parsed["rooms"]],
                         ["cuisine ouverte", "salle de bain", "Espace nuit séparé", "Rangement"])
        self.assertTrue(all(r["area"] is None for r in parsed["rooms"]))
        self.assertIn("width", [q["id"] for q in dialogue["questions"]])
        self.assertEqual([r["kind"] for r in parsed["program"]["requirements"]], ["window", "open_to"])

    def test_turns_replay_and_form(self):
        asked = "Studio. Séjour 18 m². Entrée au nord."
        a = answer(asked, "7 x 5 m, murs extérieurs 20 cm et cloisons 10 cm.", "fr")
        b = answer(a["text"], "Ajoute un bureau de 10 m² ; passe le séjour à 16,5 m².", "fr")
        c = answer(b["text"], "Finalement entrée au sud.", "fr")
        self.assertFalse(c["dialogue"]["questions"])
        self.assertEqual(c["program"], interpret(c["text"])["program"])
        self.assertEqual(c["program"]["requirements"][0]["direction"], "south")
        self.assertEqual([r["area"] for r in c["rooms"]], [16.5, 10])
        d = answer(c["text"], "Profondeur 550 cm.", "fr", rows=[c["rooms"][1]], envelope=dict(width=9))
        self.assertEqual(d["envelope"], {"width": 9, "depth": 5.5})
        self.assertEqual(d["rooms"], c["rooms"][1:])

    def test_refuses_ambiguous_partials_or_invalid_commands(self):
        text = "Chambre 1 : 10 m². Chambre 2 : 12 m²"
        for s in ("Chambre 14 m²", "Largeur -1 m", "Très bien", "↳ test", "Murs 20 cm, démolis la maison",
                  "Entrée 0 m²", "Width 5 m, width 6 m", "Profondeur 0,0005 m"):
            with self.subTest(s=s), self.assertRaises(Unclear):
                answer(text, s, "fr")
        with self.assertRaises(Unclear):
            answer("s"*3990, "Largeur 7 m", "fr")

    def test_structured_contract_has_no_transport_or_side_effect(self):
        import json
        from structured_brief import prepare_request, compare_suggestion
        text = "Salon 20 m²"
        program = interpret(text)["program"]
        self.assertTrue(prepare_request(text)["text"]["format"]["strict"])
        suggested = json.loads(json.dumps(program))
        suggested["rooms"][0]["area"] = 24.0
        self.assertEqual(list(compare_suggestion(json.dumps(suggested), program)), ["rooms"])
        self.assertEqual(program["rooms"][0]["area"], 20)
        suggested["rooms"][0]["area"] = -1.0
        with self.assertRaises(ValueError):
            compare_suggestion(json.dumps(suggested), program)

    def test_floors_and_english(self):
        text = "Maison R+2.\nRDC : Entrée 4 m², salon 24 m²\nÉtage 1 : Chambre 15 m²\nÉtage 2 : Bureau 12 m²"
        data = describe(text, interpret(text), "fr")
        self.assertEqual([d["rooms"] for d in data["levels"]], [["Entrée", "salon"], ["Chambre"], ["Bureau"]])
        self.assertTrue(data["scope"])
        a = answer("Studio. Bathroom 5 sqm.", "Width 8 m, depth 6 m, partitions 100 mm, walls 25 cm", "en")
        self.assertEqual(a["program"]["envelope"]["wall"], .25)
        self.assertFalse(a["dialogue"]["questions"])


class Api(unittest.TestCase):
    def setUp(self):
        from test_space_program import Studies
        Studies.setUp(self)

    def test_access_and_transcript(self):
        data = {"lang": "fr", "text": "Studio. Salon de 18 m²."}
        self.assertTrue(self.c.post("p/design/analyse", json=data).json()["dialogue"]["questions"])
        req = dict(data, reply="Enveloppe 7 x 5 m, murs 20 cm, cloisons 10 cm")
        self.assertEqual(self.c.post("private/design/dialogue", json=req).status_code, 404)
        self.assertEqual(self.c.post("p/design/dialogue", json=dict(req, reply="inconnu")).status_code, 422)
        self.assertEqual(self.c.post("p/design/dialogue", json=dict(req, owner_id="other")).status_code, 422)
        r = self.c.post("p/design/dialogue", json=req).json()
        self.assertEqual(r["dialogue"]["mode"], "local")
        self.assertEqual(r["envelope"]["depth"], 5)
        self.assertEqual(self.c.get("p/design/history").json()["items"], [])
