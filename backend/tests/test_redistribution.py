"""V2.10 acceptance. Real serialised studies, geometry, extraction and reprint."""
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import unittest

import ezdxf
from shapely import Polygon, LineString, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from architecture_files import dxf, pdf
from plan_quality import audit
from plan_revision import instructions, revise
from redistribution import at_destination
from revision_geometry import storage_access

GARDEN = "Déplace la cuisine près du jardin au sud"
OFFICE = "Transforme la chambre 3 en bureau"
CHAIN = GARDEN + ", agrandis le salon de 4 m², transforme la chambre 3 en bureau et conserve les murs extérieurs."
FIXTURES = Path(__file__).parent


def studies(name):
    text = (FIXTURES/(name+".txt")).read_text(encoding="utf8") if name.startswith("appartement") else (
        json.loads((FIXTURES/"design29.json").read_text(encoding="utf8"))[name])
    parsed = interpret(text)
    _, plans = evaluate(text, parsed["rooms"], parsed["envelope"], balanced=True)
    return text, json.loads(json.dumps(plans))


def edit(text, plan, cmd, **flags):
    request = {"instruction": cmd, "lang": "fr", "locked_rooms": [], "lock_envelope": True,
               "protect_initial": True, **flags}
    return revise(plan, "b"*64, text, request)


def role(plan, label):
    return next(c for c in plan["cells"] if c["role"] == label)


def furniture(plan, cell):
    return {item["kind"] for item in plan["objects"] if item["cell"] == cell}


def physical_openings(plan):
    return [(o["box"], o["kind"], o["clear"], o["swing"]) for o in plan["openings"] if o["kind"] != "open"]


class Redistribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text, cls.plans = studies("appartement_b")
        cls.before = cls.plans[0]

    def check(self, plan):
        self.assertEqual(audit(plan), [])
        self.assertTrue(storage_access(plan))
        self.assertTrue(all(c["status"] == "applied" for c in plan["requirements"] if c["mandatory"]))
        self.assertEqual(plan["version"], "2.8")
        self.assertEqual(plan["engine_version"], "2.10")

    def test_real_kitchen_move_from_both_sides_and_back(self):
        t3, flats = studies("appartement_76")
        for text, original in ((self.text, self.plans[0]), (self.text, self.plans[1]), (t3, flats[0])):
            before = deepcopy(original)
            report, alternatives = edit(text, original, GARDEN)
            self.assertTrue(alternatives, report)
            self.assertEqual(original, before)
            self.assertFalse(at_destination(original, "south"))
            for plan in alternatives:
                self.check(plan)
                self.assertTrue(at_destination(plan, "south"))
                self.assertFalse(at_destination(plan, "entry"))
                self.assertEqual(plan["area"], original["area"])
                self.assertEqual(physical_openings(plan), physical_openings(before))
                for layer in ("walls", "partitions", "doors", "windows", "sanitary"):
                    self.assertEqual(plan["geometry"][layer], before["geometry"][layer])
                for use in ("living", "kitchen"):
                    self.assertAlmostEqual(role(plan, use)["area_mm2"], role(before, use)["area_mm2"], delta=5000)
                    self.assertEqual(role(plan, use)["requested"], role(before, use)["requested"])
                kitchen = Polygon(role(plan, "kitchen")["polygon"])
                origin = Polygon(role(before, "kitchen")["polygon"])
                self.assertGreater(kitchen.centroid.distance(origin.centroid), 2000)
                self.assertTrue(any(c["kind"] == "counter" and kitchen.covers(Polygon(c["approach"]))
                                    for c in plan["objects"]))
                self.assertFalse(plan["revision"]["tradeoffs"])
            report, reverted = edit(text, alternatives[0], "Déplace la cuisine près de l’entrée")
            if text == self.text:
                self.assertTrue(reverted, report)
                self.assertTrue(at_destination(reverted[0], "entry"))
                self.check(reverted[0])

    def test_garden_direction_and_new_window_consent(self):
        blocked, _ = edit(self.text, self.before, "Déplace la cuisine près du jardin")
        self.assertEqual(blocked["issues"][0]["id"], "GARDEN_SIDE")
        self.assertIsNone(blocked["token"])
        report, plans = edit(self.text, self.before, "Move the kitchen near the garden to the south",
                             lock_envelope=False, lang="en")
        self.assertTrue(plans, report)
        candidate = plans[0]
        self.check(candidate)
        kitchen = role(candidate, "kitchen")["number"]
        self.assertTrue(any(o["kind"] == "window" and o["a"] == kitchen and o["box"][1] == 0
                            for o in candidate["openings"]))
        self.assertTrue(set(map(str, physical_openings(self.before))).issubset(
            set(map(str, physical_openings(candidate)))))
        self.assertTrue(any("new" in line and "window" in line for line in candidate["revision"]["changes"]))

    def test_conversion_is_not_a_rename(self):
        before = deepcopy(self.before)
        prior = next(c for c in before["cells"] if c["name"] == "Chambre 3")
        report, plans = edit(self.text, before, OFFICE)
        self.assertTrue(plans, report)
        self.assertEqual(self.before, before)
        for proposal, plan in zip(report["variants"], plans, strict=True):
            self.check(plan)
            cell = role(plan, "office")
            self.assertEqual(cell["name"], "Bureau")
            for k in ("polygon", "requested", "area_mm2", "number"):
                self.assertEqual(prior[k], cell[k])
            self.assertEqual(next(c["previous_name"] for c in proposal["cells"] if c["name"] == "Bureau"),
                             "Chambre 3")
            self.assertEqual(furniture(plan, cell["number"]), {"chair", "desk", "wardrobe"})
            self.assertEqual(plan["openings"], before["openings"])
            self.assertEqual(plan["dimensions"], before["dimensions"])
            self.assertNotEqual(plan["geometry"]["fixtures"], before["geometry"]["fixtures"])
            segments = union_all([LineString(path) for path in plan["geometry"]["fixtures"]])
            for item in plan["objects"]:
                if item["cell"] == cell["number"]:
                    self.assertTrue(segments.covers(Polygon(item["polygon"]).boundary))
        report, options = edit(self.text, plans[0], "Convert bedroom 2 into an office", lang="en")
        self.assertTrue(options, report)
        self.assertEqual(len({c["name"] for c in options[0]["cells"] if c["role"] == "office"}), 2)
        self.check(options[0])

    def test_preserve_initial_targets_and_protected_room_after_change_of_use(self):
        before = self.before
        room = next(c for c in before["cells"] if c["name"] == "Chambre 3")
        n = room["number"]
        bad, _ = edit(self.text, before, OFFICE, protected_minima={n: room["area"] + .1})
        self.assertEqual(bad["issues"][0]["id"], "MINIMUM")
        _, options = edit(self.text, before, OFFICE, protected_minima={n: room["area"] - .1})
        converted = options[0]
        study = role(converted, "office")
        self.assertEqual(study["group"], "other")
        blocked, _ = edit(self.text, converted, "Agrandis le bureau de 1 m²", locked_rooms=[n])
        self.assertEqual(blocked["issues"][0]["id"], "LOCKED")
        _, updated = edit(self.text, converted, GARDEN + " et conserve le bureau")
        self.assertTrue(updated)
        for changed in updated:
            self.assertEqual(changed["revision"]["locked_rooms"], [n])
            self.assertEqual(role(changed, "office"), study)
            self.assertEqual(changed["revision"]["original_targets"],
                             [dict(number=c["number"], requested=c["requested"]) for c in before["cells"]])
            self.assertEqual(changed["revision"]["number"], 2)
            self.assertEqual([obj for obj in converted["objects"] if obj["cell"] == n],
                             [obj for obj in changed["objects"] if obj["cell"] == n])

    def test_relocation_resize_and_new_use_are_atomic(self):
        self.assertEqual([c["action"] for c in instructions(CHAIN)], ["kitchen", "delta", "convert", "shell"])
        blocked, proposals = edit(self.text, self.before, CHAIN)
        self.assertFalse(proposals)
        self.assertEqual(blocked["issues"][0]["id"], "PROTECTED")
        report, plans = edit(self.text, self.before, CHAIN, protect_initial=False)
        self.assertTrue(plans, report)
        chosen = plans[0]
        self.check(chosen)
        self.assertEqual(len(chosen["revision"]["tradeoffs"]), 2)
        self.assertTrue(at_destination(chosen, "south"))
        self.assertEqual(role(chosen, "office")["name"], "Bureau")
        self.assertAlmostEqual(role(chosen, "living")["area_mm2"]-role(self.before, "living")["area_mm2"],
                               4000000, delta=5000)
        self.assertEqual(chosen["area"], self.before["area"])
        self.assertEqual(physical_openings(chosen), physical_openings(self.before))
        doc = ezdxf.read(StringIO(dxf(chosen).decode("utf-8")))
        self.assertFalse(doc.audit().has_errors)
        self.assertEqual(doc.header["$INSUNITS"], 4)
        polys = {o.get_xdata("SMK")[0].value: Polygon(o.get_points("xy"))
                 for o in doc.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]')}
        for name in ("Bureau", "Cuisine", "Séjour"):
            self.assertTrue(polys[name].equals(Polygon(next(c["polygon"] for c in chosen["cells"] if c["name"] == name))))
        self.assertNotIn("Chambre 3", polys)
        self.assertTrue(pdf(chosen).startswith(b"%PDF-"))

    def test_reject_locks_constraints_and_conflicts(self):
        original = deepcopy(self.before)
        for cmd, args, problem in [
                (GARDEN + " et conserve le séjour", {}, "LOCKED"),
                (OFFICE, {"locked_rooms": [6]}, "LOCKED"),
                (OFFICE + " et verrouille la chambre 3", {}, "LOCKED"),
                (GARDEN + " puis déplace la cuisine au nord", {}, "CONFLICT"),
                ("Transforme la chambre parentale en bureau", {}, "OFFICE"),
                (GARDEN + " et transforme le salon en bureau", {}, "OFFICE"),
                ("Transforme la chambre en bureau", {}, "AMBIGUOUS"),
                (CHAIN, {"protect_initial": False, "protected_minima": {3: 10}}, "MINIMUM"),
                ("Déplace la cuisine à l’est", {}, "ADJACENCY")]:
            with self.subTest(cmd=cmd):
                report, plans = edit(self.text, self.before, cmd, **args)
                self.assertFalse(plans)
                self.assertIsNone(report["token"])
                self.assertEqual(report["issues"][0]["id"], problem)
                self.assertEqual(self.before, original)

    def test_conversion_preserves_courtyard_and_stepped_floors(self):
        for name in ("villa", "patio", "L", "U"):
            text, plans = studies(name)
            report, revised = edit(text, plans[0], "Transforme la chambre 2 en bureau")
            self.assertTrue(revised, (name, report))
            child = revised[0]
            self.check(child)
            for k in ("dimensions", "openings", "area", "indoor_area", "outdoor"):
                self.assertEqual(plans[0][k], child[k])
