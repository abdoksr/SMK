"""Phase 7. Use real drawings, serialized like a DB read, and the project's own API."""
from copy import deepcopy
from pathlib import Path
import asyncio
import json
import unittest

from architecture_brief import interpret
from architecture_engine import evaluate
from plan_quality import audit
from plan_revision import command, revise, validated


def brief(name):
    text = Path(__file__).with_name(name+".txt").read_text(encoding="utf-8")
    z = interpret(text)
    return dict(engine="2.8", text=text, rooms=z["rooms"], **z["envelope"])


def source(name):
    payload = brief(name)
    _, plans = evaluate(payload["text"], payload["rooms"], interpret(payload["text"])["envelope"])
    return json.loads(json.dumps(plans[0])), payload["text"]


def run(plan, text, instruction, locked=(), shell=True, lang="fr"):
    return revise(plan, "9"*64, text, dict(lang=lang, instruction=instruction, lock_envelope=shell,
                                         locked_rooms=list(locked)))


class PlanChanges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flat, cls.text = source("appartement_b")

    def test_five_programmes_resize_in_place(self):
        for name in ("studio", "appartement_76", "appartement_b", "verification_a", "verification_b"):
            with self.subTest(name=name):
                plan, text = source(name)
                prior = deepcopy(plan)
                locks = [c["number"] for c in plan["cells"] if c["role"] in ("bedroom", "bath")]
                report, plans = run(plan, text, "Agrandis le salon de 2 m² sans modifier la surface totale.", locks)
                self.assertTrue(plans, report)
                for result in plans:
                    self.assertEqual(audit(result), [])
                    self.assertEqual(plan["geometry"]["walls"], result["geometry"]["walls"])
                    self.assertEqual(plan["geometry"]["partitions"], result["geometry"]["partitions"])
                    self.assertEqual(plan["geometry"]["doors"], result["geometry"]["doors"])
                    self.assertEqual(plan["geometry"]["windows"], result["geometry"]["windows"])
                    self.assertEqual(sum(c["area_mm2"] for c in plan["cells"]),
                                     sum(c["area_mm2"] for c in result["cells"]))
                    for a, b in zip(plan["cells"], result["cells"], strict=True):
                        if a["number"] in locks:
                            self.assertEqual(a, b)
                        if a["role"] == "living":
                            self.assertAlmostEqual(b["area_mm2"]-a["area_mm2"], 2000000, delta=5000)
                self.assertEqual(prior, plan)

    def test_revisions_preserve_adjustments_and_refuse_bad_edits(self):
        before, text = source("studio")
        _, plans = run(before, text, "Passe le séjour avec coin nuit à 18,50 m².")
        self.assertTrue(plans)
        self.assertAlmostEqual(plans[0]["cells"][1]["area"], 18.5, places=2)
        self.assertNotEqual(before["cells"][1]["polygon"], plans[0]["cells"][1]["polygon"])
        _, newer = run(plans[0], text, "Verrouille la cuisine")
        self.assertEqual(newer[0]["revision"]["number"], 2)
        self.assertEqual(newer[0]["revision"]["locked_rooms"], [3])
        self.assertEqual(newer[0]["cells"], plans[0]["cells"])
        for cmd in ("Supprime toutes les pièces", "Augmente le séjour de 150 m²", "Verrouille le jardin",
                    "Ajoute une fenêtre dans la cuisine puis agrandis le studio", "Passe la cuisine à 1 m²"):
            report, proposals = run(before, text, cmd)
            self.assertFalse(proposals, cmd)
            self.assertFalse(report["token"])
            self.assertTrue(report["issues"][0]["suggestion"])

    def test_window_on_free_facade_only(self):
        cmd = "Ajoute une fenêtre dans la chambre 2."
        s, text = self.flat, self.text
        for lock, shell, issue in [((), True, "SHELL"), ([5], False, "LOCKED")]:
            report, plans = run(s, text, cmd, lock, shell)
            self.assertEqual(plans, [])
            self.assertEqual(report["issues"][0]["id"], issue)
        report, plans = run(s, text, cmd, (4, 6), False)
        self.assertTrue(plans, report)
        for p in plans:
            self.assertEqual(s["cells"], p["cells"])
            self.assertEqual(s["objects"], p["objects"])
            self.assertEqual(p["openings"][:-1], s["openings"])
            self.assertEqual(p["openings"][-1]["a"], 5)
            self.assertEqual(p["openings"][-1]["kind"], "window")
            self.assertEqual(len(p["geometry"]["walls"]), len(s["geometry"]["walls"])+1)
            self.assertEqual(validated(p, text, "fr"), [])
        self.assertEqual(run(s, text, "Ajoute une fenêtre dans la chambre", shell=False)[1], [])
        self.assertEqual(run(s, text, "Ajoute une fenêtre dans la chambre 2 au nord", shell=False)[1], [])
        self.assertEqual(command("Add a window 80 cm in Bedroom 2 facing south")["width"], 800)
        self.assertIsNone(command("Add a window 0.0005 m in the lounge"))

    def test_routes_and_alternatives(self):
        s, text = self.flat, self.text
        report, choices = run(s, text, "Optimise les circulations sans supprimer de pièce.", [4])
        self.assertTrue(choices, report)
        changed = choices[0]
        self.assertEqual(s["cells"], changed["cells"])
        self.assertEqual(s["objects"], changed["objects"])
        self.assertNotEqual(s["geometry"]["doors"], changed["geometry"]["doors"])
        self.assertEqual(s["geometry"]["walls"], changed["geometry"]["walls"])
        self.assertEqual(audit(changed), [])
        for cmd in ("Propose trois variantes avec les mêmes contraintes.",
                    "Garde les murs extérieurs et modifie uniquement la distribution intérieure.",
                    "Propose three variants"):
            report, options = run(s, text, cmd)
            self.assertEqual(len({p["id"] for p in options}), 3)
            self.assertLessEqual(report["attempts"], 5)
            self.assertTrue(all(not audit(p) for p in options))
            self.assertEqual(len({json.dumps(p["geometry"]) for p in options}), 3)
        self.assertFalse(run(s, text, "Propose trois variantes", range(1, 10))[1])
        self.assertEqual(run(s, text, "Déplace la cuisine près de l’entrée.")[0]["issues"][0]["id"],
                         "ALREADY_ADJACENT")

    def test_french_locks_and_preferences(self):
        for msg in ("Verrouille l’enveloppe", "Verrouille les murs extérieurs", "Lock the envelope"):
            self.assertEqual(command(msg)["action"], "shell")
        self.assertEqual(command("Déverrouille la cuisine")["action"], "unlock")
        payload = brief("studio")
        text = payload["text"].replace("minimum.", "minimum, séjour à l’est si possible.")
        _, plans = evaluate(text, payload["rooms"], interpret(text)["envelope"])
        original = plans[0]
        self.assertTrue(original["issues"])
        _, locked = run(original, text, "Verrouille le séjour")
        self.assertEqual(locked[0]["issues"], original["issues"])
        self.assertTrue(any(r["status"] == "review" for r in locked[0]["requirements"]))
        report, changed = run(original, text, "Ajoute une fenêtre dans le séjour à l’est", shell=False)
        self.assertTrue(changed, report)
        self.assertFalse(changed[0]["issues"])
        self.assertTrue(all(r["status"] == "applied" for r in changed[0]["requirements"]))
        self.assertTrue(original["issues"])

    def test_version_never_bypasses_audit(self):
        plan = deepcopy(self.flat)
        plan["cells"][0]["polygon"] = plan["cells"][1]["polygon"]
        self.assertFalse(run(plan, self.text, "Verrouille le séjour")[1])
        self.assertFalse(run(self.flat, self.text.replace("au nord", "à l'est"), "Verrouille la cuisine")[1])


class RevisionApi(unittest.TestCase):
    def setUp(self):
        from test_space_program import Studies
        Studies.setUp(self)
        source_body = brief("appartement_b")
        report = self.post("feasibility", source_body)
        accepted = dict(source_body, confirmed=True, token=report["token"], variant=report["variants"][0]["id"])
        self.parent = self.post("save", accepted)["id"]
        self.body = dict(source_id=self.parent, lang="fr", instruction="Ajoute une fenêtre dans la chambre 2.",
                         locked_rooms=[6, 4], lock_envelope=False)

    def post(self, endpoint, body, expected=200, pid="p"):
        res = self.c.post(pid+"/design/"+endpoint, json=body)
        self.assertEqual(res.status_code, expected, endpoint)
        return res.content if "export/" in endpoint and expected == 200 else res.json()

    def read(self, key):
        return self.c.get("p/design/history/"+key).json()

    def choice(self, body):
        report = self.post("revision/propose", body)
        self.assertTrue(report["feasible"], report)
        self.assertNotIn("geometry", report["variants"][0])
        return dict(body, variant=report["variants"][0]["id"], token=report["token"], confirmed=True)

    def test_isolated_versioned_workflow(self):
        parent = self.read(self.parent)
        choice = self.choice(self.body)
        p = self.post("revision/preview", choice)
        self.assertEqual(p["revision"]["parent_id"], self.parent)
        self.assertEqual(p["revision"]["instruction"], choice["instruction"])
        self.assertEqual(p["id"], choice["variant"])
        for fmt, sig in (("dxf", b"SECTION"), ("pdf", b"%PDF"), ("png", b"PNG")):
            self.assertIn(sig, self.post("revision/export/"+fmt, choice))
        child = self.post("revision/save", choice)["id"]
        self.assertNotEqual(child, self.parent)
        self.assertEqual(child, self.post("revision/save", choice)["id"])
        self.assertEqual(self.read(child)["plan"], p)
        self.assertNotIn("token", self.read(child)["study"])
        self.assertEqual(parent, self.read(self.parent))
        second = self.choice(dict(self.body, instruction="Verrouille le séjour", source_id=child))
        new = self.post("revision/save", second)["id"]
        self.assertEqual(self.read(new)["plan"]["revision"]["number"], 2)
        self.assertEqual(self.read(new)["plan"]["revision"]["parent_id"], child)
        self.assertEqual(len(self.c.get("p/design/history").json()["items"]), 3)
        self.post("history/"+child+"/export/pdf", dict(lang="fr", confirmed=False), 422)
        self.post("history/"+child+"/export/pdf", dict(lang="fr", confirmed=True), 404, "second")
        self.assertIn(b"SECTION", self.post("history/"+child+"/export/dxf", dict(lang="fr", confirmed=True)))

    def test_isolation_stale_approval_and_archive(self):
        self.post("revision/propose", self.body, 404, "private")
        self.post("revision/propose", self.body, 404, "second")
        self.post("revision/propose", dict(self.body, geometry={}), 422)
        self.post("revision/propose", dict(self.body, locked_rooms=[True]), 422)
        choice = self.choice(self.body)
        for route in ("preview", "save", "export/png"):
            self.post("revision/"+route, dict(choice, confirmed=False), 422)
            for diff in (dict(instruction="Propose trois variantes"), dict(locked_rooms=[]),
                         dict(lock_envelope=True), dict(variant="a"*16), dict(token="f"*64)):
                self.post("revision/"+route, dict(choice, **diff), 409)
        self.assertEqual(len(self.c.get("p/design/history").json()["items"]), 1)
        asyncio.run(self.db.projects.update_one({"id": "p"}, {"$set": {"status": "archive"}}))
        self.post("revision/save", choice, 409)
        asyncio.run(self.db.design_studies.update_one({"id": self.parent}, {"$set": {"plan.area": 12}}))
        self.post("revision/preview", choice, 409)
        self.post("history/"+self.parent+"/export/pdf", dict(lang="fr", confirmed=True), 409)
