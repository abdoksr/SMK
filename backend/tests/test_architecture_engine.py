"""Black-box checks on synthetic briefs. No user, network or production fixture."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

import architecture_engine as engine
from architecture_brief import interpret
from plan_quality import audit


def data(name):
    text = Path(__file__).with_name(name+".txt").read_text(encoding="utf-8")
    parsed = interpret(text)
    return text, parsed["rooms"], parsed["envelope"]


class Engine(unittest.TestCase):
    def test_throughput_is_bounded_and_no_geometry_before_review(self):
        for name in ("studio", "appartement_76", "appartement_b"):
            with self.subTest(name=name):
                args = data(name)
                report, plans = engine.evaluate(*args)
                self.assertTrue(report["feasible"], report)
                self.assertLessEqual(report["attempts"], 5)
                self.assertGreaterEqual(len(plans), 2)
                self.assertLessEqual(len(plans), 3)
                self.assertEqual(len({p["id"] for p in plans}), len(plans))
                self.assertEqual(report["token"], engine.evaluate(*args)[0]["token"])
                for p, v in zip(plans, report["variants"], strict=True):
                    self.assertNotIn("geometry", v)
                    self.assertNotIn("polygon", v["cells"][0])
                    self.assertEqual(v["id"], p["id"])
                    self.assertTrue(all(r["status"] == "applied" for r in p["requirements"]))
                    self.assertEqual(audit(p), [])
                    self.assertTrue(all(p["geometry"].values()))
                    self.assertEqual(p["width"], args[2]["width"])
                    self.assertEqual(p["depth"], args[2]["depth"])
                    self.assertEqual(len(p["cells"]), len(args[1]))
                    for c in p["cells"]:
                        self.assertLessEqual(abs(c["area_mm2"]/1e6/c["requested"]-1), .05000001)

    def test_missing_impossible_and_unsupported_have_no_plan_or_approval(self):
        source, rooms, env = data("studio")
        cases = [(source, rooms, {**env, "depth": None}, "MISSING"),
                 (source, rooms, {**env, "width": 4}, "CAPACITY"),
                 (source, rooms, {**env, "min_door": .799}, "DIMENSIONS"),
                 (source+" \n- Jardin au nord.", rooms, env, "R"),
                 (source.replace("au nord", "à l'est"), rooms, env, "R"),
                 (source.replace("plain-pied", "2 niveaux"), rooms, env, "SCOPE"),
                 (source, rooms+[dict(rooms[0], name="Bureau", area=.25)], env, "TYPOLOGY")]
        for text, fields, envelope, code in cases:
            with self.subTest(code=code):
                report, plans = engine.evaluate(text, fields, envelope)
                self.assertEqual((report["feasible"], report["token"], plans), (False, None, []))
                self.assertTrue(any(i["id"].startswith(code) and i["suggestion"] for i in report["issues"]), report)

    def test_south_entrance_with_north_daylight_is_measured(self):
        text, rooms, env = data("studio")
        text = text.replace("au sud", "au NORD").replace("au nord", "au sud")
        report, plans = engine.evaluate(text, rooms, env)
        self.assertTrue(report["feasible"], report)
        for p in plans:
            self.assertEqual(audit(p), [])
            entrance = next(o for o in p["openings"] if o["kind"] == "door" and not o["b"])
            self.assertEqual(entrance["box"][1], 0)
            self.assertTrue(any(o["kind"] == "window" and o["box"][3] == 5000 and
                                o["clear"] >= 1800 for o in p["openings"]))

    def test_retry_discards_collision_and_stops_on_cycle(self):
        args = data("studio")
        good, second = engine.evaluate(*args)[1]
        bad = deepcopy(good)
        bad["objects"].append(bad["objects"][0])
        with patch.object(engine, "_candidates", return_value=iter([bad, second])):
            report, plans = engine.evaluate(*args)
            self.assertEqual((report["corrections"], len(plans)), (1, 1))
            self.assertEqual(plans[0]["id"], second["id"])
        with patch.object(engine, "_candidates", return_value=iter([bad, bad, second])):
            report, plans = engine.evaluate(*args)
            self.assertEqual((report["attempts"], plans), (1, []))
            self.assertTrue(any(i["severity"] == "critical" for i in report["issues"]))

    def test_multiset_and_clearance_variation_without_named_examples(self):
        text, rooms, env = data("appartement_76")
        beds = [r for r in rooms if r["name"].startswith("Chambre")]
        inputs = [r for r in reversed(rooms) if r not in beds]
        inputs.append(dict(beds[0], name="Chambre", count=2, area=12.5))
        report, plans = engine.evaluate(text, inputs, {**env, "min_door": .85})
        self.assertTrue(plans, report)
        for p in plans:
            self.assertEqual(len(p["cells"]), 8)
            self.assertTrue(all(o["clear"] >= 850 for o in p["openings"] if o["kind"] == "door"))
