"""Handle motions on actual generated, serialised plans and the project API."""
from copy import deepcopy
from io import StringIO
import json
import unittest

import ezdxf
from shapely import LineString, Polygon

from architecture_brief import interpret
from architecture_engine import evaluate
from architecture_files import dxf
from plan_geometry import reflect
from plan_quality import audit
from test_plan_revision import brief, source
from test_redistribution import edit, studies

COMMAND = "Cloison 6/5 +20 mm, Porte 1 +100 mm, Fenêtre 2 -100 mm"


def opening(plan, n):
    return [o for o in plan["openings"] if o["kind"] != "open"][n-1]


def common_height(plan):
    """Measure the common wall from the floors, with room 6 west of room 5."""
    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    left, right = floors[6].bounds, floors[5].bounds
    low, high = max(left[1], right[1]), min(left[3], right[3])
    if high <= low or right[0]-left[2] != 1000*plan["envelope"]["partition"]:
        return 0
    for number, x in ((6, left[2]), (5, right[0])):
        if not floors[number].boundary.covers(LineString([(x, low), (x, high)])):
            return 0
    return high-low


class HandleMoves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.plans = studies("appartement_b")

    def test_real_offsets_recalculated_dimensions_and_exported_areas(self):
        parsed = interpret(self.text)
        _, plans = evaluate(self.text, parsed["rooms"], parsed["envelope"], balanced=False)
        standard = next((p for p in json.loads(json.dumps(plans)) if common_height(p)), None)
        self.assertIsNotNone(standard, "No standard variant with a common 6/5 partition")
        for balanced, original in ((False, standard), (True, self.plans[0])):
            with self.subTest(balanced=balanced):
                self.check_offsets(original)

    def check_offsets(self, original):
        prior = deepcopy(original)
        # A 20 mm eastward shift transfers the strip along the common 6/5 wall.
        floors = {c["number"]: Polygon(c["polygon"]) for c in prior["cells"]}
        transferred = 20 * common_height(prior)
        self.assertGreater(transferred, 0)
        report, choices = edit(self.text, original, COMMAND, lock_envelope=False)
        self.assertTrue(report["feasible"], report)
        plan, = choices
        self.assertEqual(original, prior)
        self.assertEqual(plan["revision"]["original_targets"],
                         [dict(number=c["number"], requested=c["requested"]) for c in original["cells"]])
        self.assertEqual(plan["area"], original["area"])
        self.assertFalse(audit(plan))
        for i, step in ((1, 100), (2, -100)):
            old, new = opening(original, i), opening(plan, i)
            self.assertEqual(new["box"], [v+step if k%2 == 0 else v for k, v in enumerate(old["box"])])
            self.assertEqual(new["clear"], old["clear"])
            self.assertEqual(new["swing"], [(x+step, y) for x, y in old["swing"]])
            self.assertTrue(any(d[1] == new["box"][0]+(50 if i == 1 else 0) and
                                d[2]-d[1] == new["clear"] for d in plan["dimensions"]))
        self.assertNotEqual(plan["geometry"]["windows"], original["geometry"]["windows"])
        self.assertNotEqual(plan["geometry"]["doors"], original["geometry"]["doors"])
        self.assertNotEqual(plan["geometry"]["partitions"], original["geometry"]["partitions"])
        model = ezdxf.read(StringIO(dxf(plan).decode("utf-8"))).modelspace()
        contours = {item.get_xdata("SMK")[0].value: Polygon(item.get_points("xy"))
                    for item in model.query('LWPOLYLINE[layer=="SMK-SURFACES"]')}
        for i, before in enumerate(original["cells"]):
            c = plan["cells"][i]
            shape = Polygon(c["polygon"])
            self.assertTrue(shape.equals(contours[c["name"]]))
            self.assertEqual(shape.area, c["area_mm2"])
            number = c["number"]
            self.assertEqual(number, before["number"])
            self.assertEqual(floors[number].area, before["area_mm2"])
            self.assertEqual(shape.area - floors[number].area, {5: -transferred, 6: transferred}.get(number, 0))

    def test_direction_survives_reflection_and_alternative_programme(self):
        other, choices = studies("appartement_76")
        # P6 no longer fills slot 2 with a mirror of slot 1. Construct the
        # reflected fixture explicitly and exercise the same serialised edit.
        self.assertGreater(common_height(self.plans[0]), 0)
        reflected = json.loads(json.dumps(reflect(deepcopy(self.plans[0]), east=True)))
        self.assertFalse(audit(reflected))
        self.assertNotEqual(reflected["cells"], self.plans[1]["cells"])
        for text, plan in ((self.text, reflected), (other, choices[0])):
            pair = "5/6" if text == self.text else "6/5"
            report, options = edit(text, plan, f"Partition {pair} -15 mm", lang="en")
            self.assertTrue(options, report)
            left = int(pair[0])-1
            self.assertEqual(Polygon(options[0]["cells"][left]["polygon"]).bounds[2],
                             Polygon(plan["cells"][left]["polygon"]).bounds[2]-15)
            self.assertEqual(plan["geometry"]["walls"], options[0]["geometry"]["walls"])
            self.assertIn("west", options[0]["revision"]["changes"][0])
        studio, text = source("studio")
        report, options = edit(text, studio, "Window 3 +100 mm", lang="en", lock_envelope=False)
        self.assertTrue(options, report)
        self.assertEqual(opening(options[0], 3)["box"][0], opening(studio, 3)["box"][0]+100)
        self.assertEqual(edit(text, studio, "Door 2 +100 mm")[0]["issues"][0]["id"], "SLIDING")

    def test_reject_entire_batch_on_lock_or_invalid_geometry(self):
        source = self.plans[0]
        initial = deepcopy(source)
        for command, flags, expected in [
            (COMMAND, {}, "SHELL"),
            (COMMAND, {"lock_envelope":False, "locked_rooms":[4]}, "LOCKED"),
            ("Cloison 6/5 +20 mm", {"locked_rooms":[5]}, "LOCKED"),
            ("Cloison 6/5 +20 mm", {"protected_minima":{5:11.6}}, "MINIMUM"),
            ("Porte 1 +100 mm, Porte 1 +150 mm", {}, "CONFLICT"),
            ("Fenêtre 1 +1 mm", {}, "OPENING"),
            ("Porte 1 +50 mm, Porte 99 +1 mm", {}, "OPENING"),
            ("Cloison 6/5 +20 mm, Porte 1 -600 mm", {}, "OPENING_POSITION"),
            ("Cloison 6/5 +20 mm, Porte 1 +99999 mm", {}, "SUPPORT"),
            ("Cloison 6/5 +20 mm, détruire le mur", {}, "INSTRUCTION"),
            ("Porte 1 +0 mm", {}, "INSTRUCTION"),
        ]:
            with self.subTest(command=command):
                result, options = edit(self.text, source, command, **flags)
                self.assertFalse(options)
                self.assertIsNone(result["token"])
                self.assertEqual(result["issues"][0]["id"], expected)
                self.assertEqual(initial, source)

    def test_tradeoff_confirmation_and_immutable_source(self):
        from test_space_program import Studies
        Studies.setUp(self)
        path = "p/design/"
        payload = dict(brief("appartement_b"), balanced=True)
        result = self.c.post(path+"feasibility", json=payload).json()
        accepted = dict(payload, confirmed=True, token=result["token"], variant=result["variants"][0]["id"])
        origin = self.c.post(path+"save", json=accepted).json()["id"]
        before = self.c.get(path+"history/"+origin).json()
        body = dict(source_id=origin, locked_rooms=[], lock_envelope=True, protect_initial=True,
                    instruction="Cloison 6/5 +100 mm")
        refusal = self.c.post(path+"revision/propose", json=body).json()
        self.assertEqual(refusal["issues"][0]["id"], "PROTECTED")
        body["protect_initial"] = False
        checked = self.c.post(path+"revision/propose", json=body).json()
        self.assertTrue(checked["variants"][0]["tradeoffs"])
        req = dict(body, confirmed=True, variant=checked["variants"][0]["id"], token=checked["token"])
        self.assertEqual(self.c.post(path+"revision/save", json=req).status_code, 422)
        req["accept_tradeoffs"] = True
        stale = dict(req, instruction="Cloison 6/5 +99 mm")
        self.assertEqual(self.c.post(path+"revision/save", json=stale).status_code, 409)
        result = self.c.post(path+"revision/preview", json=req).json()
        child = self.c.post(path+"revision/save", json=req).json()["id"]
        self.assertNotEqual(child, origin)
        self.assertEqual(self.c.get(path+"history/"+child).json()["plan"], result)
        self.assertEqual(self.c.get(path+"history/"+origin).json(), before)
