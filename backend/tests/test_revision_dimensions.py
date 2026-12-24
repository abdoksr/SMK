"""Check room dimensions on real revisions, including an 11 mm setback."""
from pathlib import Path
import unittest

from shapely import LineString, Point, Polygon, box

from architecture_brief import interpret
from architecture_engine import evaluate
from plan_revision import revise


class RevisionDimensions(unittest.TestCase):
    def proposals(self, fixture, instruction):
        text = Path(__file__).with_name(fixture+".txt").read_text(encoding="utf-8")
        brief = interpret(text)
        _, plans = evaluate(text, brief["rooms"], brief["envelope"])
        source = plans[0]
        report, candidates = revise(source, "a"*64, text, dict(
            instruction=instruction, lang="fr", locked_rooms=[], lock_envelope=True))
        self.assertTrue(candidates, report)
        for plan in candidates:
            dims = plan["dimensions"]
            self.assertEqual(dims[:2], source["dimensions"][:2])
            openings = [o for o in plan["openings"] if o["kind"] != "open"]
            self.assertEqual([d[2]-d[1] for d in dims[2:2+len(openings)]],
                             [o["clear"] for o in openings])
            room_dims = dims[2+len(openings):]
            self.assertEqual(len(room_dims), 2*len(plan["cells"]))
            lengths = {}
            for index, cell in enumerate(plan["cells"]):
                floor = Polygon(cell["polygon"])
                lengths[cell["role"]] = []
                for vertical in (0, 1):
                    orientation, low, high, axis, witness = room_dims[2*index+vertical]
                    self.assertEqual(orientation, vertical)
                    self.assertEqual(witness, axis)
                    ends = [(axis, d) if vertical else (d, axis) for d in (low, high)]
                    self.assertTrue(floor.covers(LineString(ends)))
                    self.assertTrue(all(floor.boundary.covers(Point(p)) for p in ends))
                    # The witness line must measure a useful part of the room.
                    strip = (box(axis-145, low, axis+145, high) if vertical
                             else box(low, axis-145, high, axis+145))
                    self.assertTrue(floor.covers(strip), cell["name"])
                    lengths[cell["role"]].append(high-low)
            yield lengths

    def test_small_return_does_not_replace_the_living_room_depth(self):
        # The first solution leaves 11 mm between the hall and the entrance.
        choices = list(self.proposals("verification_b", "Agrandis le dégagement de 1 m²"))
        self.assertEqual(choices[0]["living"], [5490, 5250])

    def test_door_shift_keeps_a_full_depth_dimension_on_option_b(self):
        choices = list(self.proposals("appartement_b", "Optimise les circulations"))
        self.assertEqual(choices[0]["living"][1], 5469)

    def test_l_shaped_kitchen_after_reallocation(self):
        choices = list(self.proposals("studio", "Réduis la cuisine de 1 m²"))
        self.assertIn([2500, 2000], [c["kitchen"] for c in choices])
