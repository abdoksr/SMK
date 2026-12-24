"""P10. Real proposals, immutable sources and two-turn API consent."""

from copy import deepcopy
import unittest

from architecture_brief import interpret
from architecture_engine import evaluate
from plan_quality import audit
from plan_revision import revise
from test_plan_revision import brief
from test_revision_chains import request


def first(name, balanced=False):
    text = brief(name)["text"]
    data = interpret(text)
    _, plans = evaluate(text, data["rooms"], data["envelope"], balanced=balanced)
    return plans[0], text


class Conversation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flat = first("appartement_b")
        cls.studio = first("studio")

    def go(self, original, command, **options):
        plan, text = original
        before = deepcopy(plan)
        check, alternatives = revise(plan, "b"*64, text, request(command, **{"protect_initial": True, **options}))
        self.assertEqual(before, plan)
        self.assertEqual(check["feasible"], bool(alternatives))
        self.assertEqual(bool(check["token"]), bool(alternatives))
        for p in alternatives:
            self.assertEqual(sum(c["area_mm2"] for c in before["cells"]), sum(c["area_mm2"] for c in p["cells"]))
            self.assertFalse([i for i in audit(p) if i["severity"] == "critical"])
        return check, alternatives

    def test_two_questions_can_never_commit_the_prefix(self):
        for source in (self.flat, first("appartement_b", True)):
            cmd = "Verrouille le salon puis agrandis la chambre"
            first_question, _ = self.go(source, cmd)
            q = first_question["clarification"]
            self.assertEqual(q["key"], "room_1")
            self.assertEqual({r["value"] for r in q["choices"]}, {"4","5","6"})
            self.assertIsNone(first_question["token"])
            second, _ = self.go(source, cmd, answers={"room_1": "5"})
            self.assertEqual(second["clarification"]["key"], "delta_1")
            self.assertEqual(second["variants"], [])
            for extra in ({"room_1": "3"}, {"room_1": "5", "delta_1": "0.0001"},
                          {"room_1": "5", "delta_1": "0.05", "room_0": "4"},
                          {"room_1": "5", "delta_1": "-1"}):
                self.assertEqual(self.go(source, cmd, answers=extra)[0]["issues"][0]["id"], "ANSWER")
            report, plans = self.go(source, cmd, answers={"room_1": "5", "delta_1": "0,05"})
            self.assertTrue(plans, report)
            for p in plans:
                self.assertEqual(p["revision"]["locked_rooms"], [2])
                self.assertEqual(p["revision"]["focus_room"], 5)
                self.assertAlmostEqual(p["cells"][4]["area_mm2"]-source[0]["cells"][4]["area_mm2"], 50000, delta=5000)

    def test_named_funding_is_exact_preserves_other_cells_and_carries_on(self):
        for src in (self.studio, first("studio", True)):
            p, text = src
            for lang,cmd,follow in (("fr","Transfère 0,10 m² de la cuisine au séjour","Agrandis-le encore de 0,05 m²"),
                                    ("en","Transfer 0.1 sqm from the kitchen to the living room","Increase it by 0.05 sqm")):
                check, files = self.go(src, cmd, locked_rooms=[4], lang=lang)
                self.assertTrue(files, check)
                for out in files:
                    self.assertEqual(out["cells"][0], p["cells"][0])
                    self.assertEqual(out["cells"][3], p["cells"][3])
                    self.assertAlmostEqual(p["cells"][2]["area_mm2"]-out["cells"][2]["area_mm2"],100000,delta=5000)
                    self.assertEqual(out["revision"]["focus_room"], 2)
                _, children = self.go((files[0], text), follow, lang=lang)
                self.assertTrue(children)
                for c in children:
                    self.assertEqual(c["revision"]["locked_rooms"], [4])
                    self.assertEqual(c["revision"]["number"], 2)
                    self.assertEqual(c["cells"][3], p["cells"][3])
                    self.assertAlmostEqual(c["cells"][1]["area_mm2"]-files[0]["cells"][1]["area_mm2"],50000,delta=5000)

    def test_incompatible_transfers_and_conflicting_or_absent_subject(self):
        cmd = "Transfère 0,1 m² de la cuisine au séjour"
        for locks in ([3], [2]):
            self.assertEqual(self.go(self.studio, cmd, locked_rooms=locks)[0]["issues"][0]["id"], "LOCKED")
        for blocked in ("Transfère 0,1 m² du WC au séjour", "Transfère 0,1 m² du séjour au séjour",
                        cmd + " puis diminue la cuisine de 0,1 m²", cmd+" puis supprime la chambre"):
            self.assertFalse(self.go(self.flat, blocked)[1])
        self.assertEqual(self.go(self.flat,"Agrandis-la de 0,10 m²")[0]["clarification"]["key"],"room_0")
        self.assertFalse(self.go(self.flat,"Ajoute-y un placard dans le salon")[1])

    def test_garden_orientation_is_asked_and_applied(self):
        source = first("appartement_b", True)
        command = "Déplace la cuisine près du jardin"
        self.assertEqual(self.go(source, command)[0]["clarification"]["key"], "garden_0")
        self.assertFalse(self.go(source, command, answers={"garden_0":"southwest"})[1])
        r, plans = self.go(source, command, answers={"garden_0":"south"})
        self.assertTrue(plans, r)
        self.assertEqual(plans[0]["revision"]["answers"], {"garden_0":"south"})

    def test_continuation_locks_and_minima_require_authorisation_to_weaken(self):
        _, locked = self.go(self.studio,"Verrouille la cuisine",protected_minima={"3":4.97})
        child = locked[0], self.studio[1]
        cmd = "Transfère 0,10 m² de la cuisine au séjour"
        blocked, _ = self.go(child, cmd, lock_envelope=False, protect_initial=False)
        self.assertEqual(blocked["issues"][0]["id"], "LOCKED")
        _, again = self.go(child,"Verrouille le séjour",lock_envelope=False,protect_initial=False)
        r = again[0]["revision"]
        self.assertTrue(r["lock_envelope"] and r["protect_initial"])
        self.assertEqual(r["protected_minima"], {"3":4.97})
        self.assertEqual(r["locked_rooms"], [2,3])
        _, released = self.go(child,cmd,release_protections=True)
        self.assertTrue(released[0]["revision"]["release_protections"])
        self.assertFalse(self.go(child,cmd,release_protections=True, protected_minima={"3":4.97})[1])

    def test_reference_in_saved_version_follows_well_defined_room(self):
        report, changes = self.go(self.flat,"Agrandis la chambre parentale de 0,10 m²")
        self.assertTrue(changes, report)
        _, more = self.go((changes[0],self.flat[1]),"Ajoute-y un placard")
        self.assertTrue(more)
        self.assertEqual(more[0]["objects"][-1]["cell"], 4)
        _, lock = self.go((more[0],self.flat[1]),"Verrouille-la")
        self.assertEqual(lock[0]["revision"]["locked_rooms"],[4])
        self.assertFalse(self.go((lock[0],self.flat[1]),"Agrandis cette pièce de 0,1 m²")[1])


class DialogueAPI(unittest.TestCase):
    def setUp(self):
        from test_space_program import Studies
        Studies.setUp(self)

    def post(self, action, body, expected=200):
        result = self.c.post("p/design/"+action, json=body)
        self.assertEqual(result.status_code, expected, action)
        return result.json() if expected==200 else None

    def test_bound_answers_stale_choices_and_saved_focus(self):
        body = brief("appartement_b")
        overview = self.post("feasibility", body)
        source_id = self.post("save", dict(body, token=overview["token"], confirmed=True,
                                            variant=overview["variants"][0]["id"]))["id"]
        edit = request("Agrandis la chambre",source_id=source_id,protect_initial=True)
        self.assertFalse(self.post("revision/propose",edit)["feasible"])
        self.post("revision/propose",dict(edit,answers={"extra":"x"}),422)
        edit["answers"] = {"room_0":"5","delta_0":"0.05"}
        proposal = self.post("revision/propose",edit)
        self.assertTrue(proposal["feasible"],proposal["issues"])
        choice = dict(edit, token=proposal["token"],variant=proposal["variants"][0]["id"],confirmed=True)
        self.post("revision/preview", dict(choice,confirmed=False),422)
        self.post("revision/save",dict(choice,answers={"room_0":"4","delta_0":"0.05"}),409)
        self.post("revision/save",dict(choice,release_protections=True),409)
        self.assertEqual(len(self.c.get("p/design/history").json()["items"]), 1)
        saved = self.post("revision/save",choice)["id"]
        plan = self.c.get("p/design/history/"+saved).json()["plan"]
        self.assertEqual(plan["revision"]["focus_room"],5)
        self.assertEqual(plan["revision"]["answers"],edit["answers"])
        next_request = request("Verrouille-la",source_id=saved,protect_initial=True)
        continuation = self.post("revision/propose",next_request)
        self.assertIn("Chambre 2"," ".join(continuation["variants"][0]["changes"]))
