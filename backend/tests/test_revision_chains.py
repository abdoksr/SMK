"""V2.9 revision safety, measured against actual server drawings and exports."""
from copy import deepcopy
import json
import unittest

from shapely import Polygon

import architecture_files
from architecture_brief import interpret
from architecture_engine import evaluate
from plan_quality import audit
from plan_revision import instructions, revise
from test_plan_revision import brief, source


COMBINED = ("Déplace la cuisine près de l’entrée, agrandis la chambre parentale de 3 m², "
            "ajoute un dressing et conserve le salon ainsi que les murs extérieurs.")


def request(text, **extra):
    return dict({"instruction": text, "lang": "fr", "locked_rooms": [],
                 "lock_envelope": True, "protect_initial": False, "protected_minima": {}}, **extra)


class RevisionChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.text = source("appartement_b")

    def perform(self, instruction, **options):
        before = deepcopy(self.plan)
        report, plans = revise(self.plan, "1"*64, self.text, request(instruction, **options))
        self.assertEqual(self.plan, before)
        self.assertEqual(report["feasible"], bool(plans))
        self.assertEqual(bool(report["token"]), bool(plans))
        self.assertEqual(len(report["variants"]), len(plans))
        return report, plans

    def test_combination_moves_real_partition_and_all_symbols(self):
        report, plans = self.perform(COMBINED, lock_envelope=False)
        self.assertTrue(plans, report)
        for after, variant in zip(plans, report["variants"], strict=True):
            self.assertFalse(audit(after))
            self.assertEqual(after["revision"]["number"], 1)
            self.assertEqual(after["revision"]["locked_rooms"], [2])
            self.assertTrue(after["revision"]["lock_envelope"])
            self.assertEqual(after["area"], self.plan["area"])
            before = {c["number"]: c for c in self.plan["cells"]}
            revised = {c["number"]: c for c in after["cells"]}
            self.assertEqual(after["geometry"]["walls"], self.plan["geometry"]["walls"])
            self.assertEqual(after["geometry"]["windows"], self.plan["geometry"]["windows"])
            for layer in ("partitions", "doors", "fixtures"):
                self.assertNotEqual(after["geometry"][layer], self.plan["geometry"][layer])
            self.assertEqual(len(self.plan["objects"])+1, len(after["objects"]))
            self.assertEqual(after["objects"][-1]["kind"], "wardrobe")
            self.assertEqual(after["objects"][-1]["cell"], 4)
            for key in before:
                diff = Polygon(revised[key]["polygon"]).area-Polygon(before[key]["polygon"]).area
                self.assertAlmostEqual(diff, {4: 3000000, 5: -3000000}.get(key, 0), delta=5000)
                if key not in (4, 5):
                    self.assertEqual(revised[key], before[key])
            self.assertEqual(len(variant["tradeoffs"]), 2)
            self.assertEqual(variant["tradeoffs"], after["revision"]["tradeoffs"])
            self.assertNotIn("geometry", variant)
        self.assertIn(b"SECTION", architecture_files.dxf(plans[0]))
        self.assertTrue(architecture_files.pdf(plans[0]).startswith(b"%PDF"))

    def test_late_lock_bad_second_step_and_unknown_command_are_atomic(self):
        for instruction, opt in [
            (COMBINED, {"locked_rooms": [5]}),
            (COMBINED, {"locked_rooms": [9]}),
            ("Agrandis le salon de 1 m² puis verrouille le salon", {}),
            ("Ajoute un dressing dans la chambre parentale et ajoute une fenêtre dans la chambre 2", {}),
            ("Ajoute un placard dans l’entrée et réduis la cuisine de 80 m²", {}),
            ("Ajoute une fenêtre dans la chambre 2 puis agrandis la serre", {"lock_envelope": False}),
            ("Ajoute un dressing", {}),
            ("Ajoute un placard de 8 m dans la chambre parentale", {}),
            ("Agrandis le séjour de 1 m² puis réduis le séjour de 1 m²", {}),
            (" puis ".join(["Ajoute une fenêtre dans la chambre 2"]*5), {"lock_envelope": False}),
        ]:
            with self.subTest(instruction=instruction, opt=opt):
                report, plans = self.perform(instruction, **opt)
                self.assertFalse(plans)
                self.assertTrue(report["issues"][0]["suggestion"])

    def test_balanced_studio_resize_keeps_door_passages_and_original_protections(self):
        text = brief("studio")["text"]
        parsed = interpret(text)
        _, originals = evaluate(text, parsed["rooms"], parsed["envelope"], balanced=True)
        before = json.loads(json.dumps(originals[0]))
        locks = [c["number"] for c in before["cells"] if c["role"] == "bath"]
        cmd = request("Agrandis le salon de 2 m² sans modifier la surface totale.", locked_rooms=locks)
        report, plans = revise(before, "a"*64, text, cmd)
        self.assertTrue(plans, report)
        self.assertTrue(locks)
        self.assertEqual(json.loads(json.dumps(originals[0])), before)
        for plan in plans:
            self.assertTrue(plan["revision"]["tradeoffs"])
            self.assertEqual(audit(plan), [])
            for layer in ("walls", "windows", "doors", "sanitary", "partitions"):
                self.assertEqual(before["geometry"][layer], plan["geometry"][layer])
            deltas = {}
            for original, changed in zip(before["cells"], plan["cells"], strict=True):
                if original["number"] in locks:
                    self.assertEqual(original, changed)
                deltas[original["role"]] = Polygon(changed["polygon"]).area - Polygon(original["polygon"]).area
            self.assertEqual(sum(deltas.values()), 0)
            self.assertAlmostEqual(deltas["living"], 2000000, delta=5000)
            self.assertLessEqual(max(deltas["kitchen"], deltas["entry"]), 0)
        blocked, plans = revise(before, "a"*64, text, dict(cmd, protect_initial=True))
        self.assertFalse(plans)
        self.assertEqual(blocked["issues"][0]["id"], "PROTECTED")

    def test_second_requested_room_cannot_fund_the_first_resize(self):
        report, plans = self.perform("Agrandis le séjour de 0,5 m² puis agrandis la cuisine de 0,2 m²")
        self.assertTrue(plans, report)
        for plan in plans:
            self.assertEqual(sum(c["area_mm2"] for c in plan["cells"]),
                             sum(c["area_mm2"] for c in self.plan["cells"]))
            for role, amount in (("living", .5), ("kitchen", .2)):
                before, after = (next(c for c in p["cells"] if c["role"] == role)
                                 for p in (self.plan, plan))
                self.assertAlmostEqual(after["area_mm2"]-before["area_mm2"], amount*1e6, delta=5000)
                self.assertAlmostEqual(after["requested"]-before["requested"], amount)

    def test_locks_and_decimal_comma_in_a_chain(self):
        cmd = "Ajoute un placard de 1,2 m dans l’entrée puis verrouille le séjour"
        self.assertEqual(instructions(cmd)[0]["width"], 1200)
        report, plans = self.perform(cmd, protect_initial=True)
        self.assertTrue(plans, report)
        for plan in plans:
            self.assertEqual(plan["revision"]["tradeoffs"], [])
            self.assertEqual(plan["revision"]["locked_rooms"], [2])
            self.assertEqual(plan["objects"][-1]["cell"], 1)
        en = "Increase the master bedroom by 1 sqm and add a wardrobe in the master bedroom"
        report, plans = self.perform(en, lang="en")
        self.assertTrue(plans, report)
        self.assertIn("initial target", report["variants"][0]["tradeoffs"][0])

    def test_minimum_and_protection_compare_to_original_not_last_adjustment(self):
        self.assertEqual(self.perform(COMBINED, protect_initial=True)[0]["issues"][0]["id"], "PROTECTED")
        self.assertEqual(self.perform(COMBINED, protected_minima={5: 11.0})[0]["issues"][0]["id"], "MINIMUM")
        self.assertEqual(self.perform(COMBINED, protected_minima={15: 1})[0]["issues"][0]["id"], "MINIMUM")
        report, children = self.perform(COMBINED, protected_minima={5: 8.5})
        self.assertTrue(children, report)
        self.assertEqual(children[0]["revision"]["protected_minima"], {"5": 8.5})
        check, returned = revise(children[0], "2"*64, self.text,
                                 request("Verrouille la cuisine", protect_initial=True))
        self.assertFalse(returned)
        self.assertEqual(check["issues"][0]["id"], "PROTECTED")
        _, returned = revise(children[0], "2"*64, self.text, request("Verrouille la cuisine"))
        self.assertEqual(returned[0]["revision"]["original_targets"], report["variants"][0]["original_targets"])
        self.assertEqual(returned[0]["revision"]["tradeoffs"], report["variants"][0]["tradeoffs"])

    def test_no_rounding_loophole_and_search_for_another_solution(self):
        studio, text = source("studio")
        cmd = "Agrandis le séjour de 2 m²"
        protected, choices = revise(studio, "a"*64, text, request(cmd, protect_initial=True))
        self.assertFalse(choices)
        self.assertEqual(protected["issues"][0]["id"], "PROTECTED")
        blocked, _ = revise(studio, "a"*64, text, request(cmd, protected_minima={1: 2.85, 3: 4.75}))
        self.assertEqual(blocked["issues"][0]["id"], "MINIMUM")
        # A minimum on the kitchen alone allows a smaller edit funded by the entrance.
        _, choices = revise(studio, "a"*64, text,
                            request("Agrandis le séjour de 0,5 m²", protected_minima={3: 5}))
        self.assertTrue(choices)
        for choice in choices:
            self.assertGreaterEqual(choice["cells"][2]["area_mm2"], 5000000)


class RevisionConsent(unittest.TestCase):
    def setUp(self):
        from test_space_program import Studies
        Studies.setUp(self)

    def post(self, action, payload, status=200):
        res = self.c.post("p/design/"+action, json=payload)
        self.assertEqual(res.status_code, status, action)
        return res.json() if status == 200 else res.content

    def test_consent_is_bound_to_the_exact_verified_request(self):
        body = brief("studio")
        report = self.post("feasibility", body)
        parent = self.post("save", dict(body, token=report["token"], confirmed=True,
                                        variant=report["variants"][0]["id"]))["id"]
        edit = request("Agrandis le séjour de 2 m²", source_id=parent, protected_minima={"3": 3.5})
        proposal = self.post("revision/propose", edit)
        self.assertTrue(proposal["variants"][0]["tradeoffs"])
        choice = dict(edit, confirmed=True, token=proposal["token"], variant=proposal["variants"][0]["id"])
        for endpoint in ("preview", "save", "export/dxf"):
            self.post("revision/"+endpoint, choice, 422)
        self.assertEqual(len(self.c.get("p/design/history").json()["items"]), 1)
        consent = dict(choice, accept_tradeoffs=True)
        self.post("revision/save", dict(consent, protected_minima={"3": 3}), 409)
        self.post("revision/preview", dict(consent, protect_initial=True), 409)
        saved = self.post("revision/save", consent)["id"]
        self.assertNotEqual(parent, saved)
        child = self.c.get("p/design/history/"+saved).json()["plan"]
        self.assertEqual(child["revision"]["tradeoffs"], proposal["variants"][0]["tradeoffs"])
        self.assertEqual(child["revision"]["protected_minima"], {"3": 3.5})
