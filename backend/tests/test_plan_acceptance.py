"""Project-facing checks for compact layouts, preferences and failed searches."""
from pathlib import Path
import unittest

from architecture_brief import interpret
from architecture_engine import evaluate
import test_space_program


class PlanAcceptance(unittest.TestCase):
    source = Path(__file__).with_name("appartement_76.txt").read_text(encoding="utf-8")

    def test_side_entry_with_southern_living_room(self):
        for direction, coord, mm in (("est", 2, 11000), ("ouest", 0, 0)):
            with self.subTest(side=direction):
                text = self.source.replace("au nord", "à l’" + direction)
                parsed = interpret(text)
                report, plans = evaluate(text, parsed["rooms"], parsed["envelope"], balanced=True)
                self.assertTrue(plans, report["issues"])
                for plan in plans:
                    door, = [o for o in plan["openings"] if o["kind"] == "door" and not o["b"]]
                    self.assertEqual(door["box"][coord], mm)
                    self.assertTrue(all(r["status"] == "applied" for r in plan["requirements"]))

    def test_proposal_is_feasible_but_not_automatically_accepted(self):
        b = interpret(self.source)
        dims = dict(b["envelope"], depth=5)
        result, plans = evaluate(self.source, b["rooms"], dims, balanced=True)
        self.assertFalse(result.get("token"))
        self.assertFalse(plans)
        error = result["issues"][0]
        self.assertEqual(error["id"], "CAPACITY")
        self.assertEqual(dims["depth"], 5)
        report, plans = evaluate(self.source, b["rooms"], dims | error["adjustment"], balanced=True)
        self.assertTrue(plans, report["issues"])

    def test_do_not_reverse_a_negative_or_impose_a_preference(self):
        intro = self.source.split("Contraintes")[0] + "Contraintes :\n- "
        req, = interpret(intro+"Je ne veux pas de cuisine fermée.")["program"]["requirements"]
        self.assertEqual(req["kind"], "review")
        self.assertTrue(req["mandatory"])
        req, = interpret(intro+"Je préfère une entrée à l’est.")["program"]["requirements"]
        self.assertEqual((req["kind"], req["direction"], req["mandatory"]), ("orientation", "east", False))

    def test_compact_choice_requires_fresh_consent_and_survives_reopening(self):
        test_space_program.Studies.setUp(self)
        url = "p/design/levels/"
        body = {"text": Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")}
        first = self.c.post(url+"review", json=body).json()
        body["compact"] = True
        alt = self.c.post(url+"review", json=body).json()
        self.assertTrue(alt["feasible"])
        self.assertNotEqual(first["token"], alt["token"])
        body.update(confirmed=True, token=first["token"])
        self.assertEqual(self.c.post(url+"preview", json=body).status_code, 409)
        body.update(token=alt["token"])
        floors = self.c.post(url+"preview", json=body).json()["floors"]
        self.assertEqual([p["level"]["landing_depth_mm"] for p in floors], [1000]*3)
        key = self.c.post(url+"save", json=body).json()["id"]
        row = self.c.get("p/design/history/"+key).json()
        self.assertTrue(row["study"]["compact"])
        self.assertEqual(row["plan"]["floors"], floors)
