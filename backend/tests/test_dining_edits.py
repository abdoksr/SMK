"""Seating capacity survives local edits, serialisation and locked rooms."""

from copy import deepcopy
import json
import unittest

from shapely import LineString, Polygon, box, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from plan_revision import validated
from test_plan_revision import brief
from test_redistribution import GARDEN, edit, role, studies


class DiningEdits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = brief("appartement_b")["text"].replace(
            "Contraintes :", "Contraintes :\n- Table à manger de 6 places obligatoire."
        )
        parsed = interpret(cls.text)
        report, options = evaluate(cls.text, parsed["rooms"], parsed["envelope"], balanced=True)
        if len(options) != 3:
            raise AssertionError(report)
        cls.source = json.loads(json.dumps(options[0]))

    def check_group(self, plan, seats):
        self.assertEqual(plan["dining_seats"], seats)
        (table,) = [Polygon(o["polygon"]) for o in plan["objects"] if o["kind"] == "dining_table"]
        chairs = [Polygon(o["polygon"]) for o in plan["objects"] if o["kind"] == "dining_chair"]
        self.assertEqual(len(chairs), seats)
        # Derive the occupied area from the actual chairs, not the metadata.
        x, y, r, t = union_all([table, *chairs]).bounds
        horizontal = table.bounds[2] - table.bounds[0] > table.bounds[3] - table.bounds[1]
        dx, dy = (800, 450) if horizontal else (450, 800)
        clearance = box(x - dx, y - dy, r + dx, t + dy)
        self.assertTrue(Polygon(role(plan, "living")["polygon"]).covers(clearance))
        for obj in plan["objects"]:
            if obj["kind"] not in ("dining_table", "dining_chair"):
                self.assertEqual(clearance.intersection(Polygon(obj["polygon"])).area, 0)
        strokes = union_all([LineString(path) for path in plan["geometry"]["fixtures"]])
        for part in [table, *chairs]:
            self.assertTrue(strokes.covers(part.boundary))

    def test_resize_and_relocate_keep_six_places_and_cad_strokes(self):
        original = deepcopy(self.source)
        for command in ("Réduis le séjour de 2 m²", GARDEN):
            with self.subTest(command=command):
                report, plans = edit(self.text, self.source, command, protect_initial=False)
                self.assertEqual(len({p["id"] for p in plans}), 3, report)
                for plan in plans:
                    self.check_group(plan, 6)
                self.assertEqual(original, self.source)

    def test_locked_lounge_and_incomplete_source(self):
        report, plans = edit(
            self.text, self.source, "Transforme la chambre 2 en bureau et conserve le séjour"
        )
        self.assertTrue(plans, report)
        n = role(self.source, "living")["number"]
        original = [o for o in self.source["objects"] if o["cell"] == n]
        for plan in plans:
            self.assertEqual([o for o in plan["objects"] if o["cell"] == n], original)
        broken = deepcopy(self.source)
        broken["objects"].remove(next(o for o in broken["objects"] if o["kind"] == "dining_chair"))
        report, plans = edit(self.text, broken, GARDEN)
        self.assertEqual(plans, [])
        self.assertEqual(report["issues"][0]["id"], "SOURCE")

    def test_revision_of_unmarked_four_seat_archive_keeps_source_unchanged(self):
        text, plans = studies("appartement_b")
        legacy = plans[0]
        legacy.pop("dining_seats")
        before = deepcopy(legacy)
        validated(legacy, text, "fr")
        report, changed = edit(text, legacy, "Réduis le séjour de 1 m²", protect_initial=False)
        self.assertTrue(changed, report)
        for plan in changed:
            self.check_group(plan, 4)
        self.assertEqual(legacy, before)
