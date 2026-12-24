"""Check room dimensions on real revisions, including living room setbacks."""
from pathlib import Path
import unittest

from shapely import LineString, Point, Polygon, box

from architecture_brief import interpret
from architecture_engine import evaluate
from plan_revision import revise


class RevisionDimensions(unittest.TestCase):
    def proposals(self, fixture, instruction, *, balanced=False):
        text = Path(__file__).with_name(fixture+".txt").read_text(encoding="utf-8")
        brief = interpret(text)
        _, plans = evaluate(text, brief["rooms"], brief["envelope"], balanced=balanced)
        source = plans[0]
        # Measure the source footprint independently of both sets of annotations.
        living = next(c for c in source["cells"] if c["role"] == "living")
        x0, y0, x1, y1 = Polygon(living["polygon"]).bounds
        spans = [x1-x0, y1-y0]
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
            yield lengths, spans

    def test_small_return_does_not_replace_the_living_room_depth(self):
        for balanced in (False, True):
            with self.subTest(balanced=balanced):
                choices = list(self.proposals("verification_b", "Agrandis le dégagement de 1 m²",
                                              balanced=balanced))
                lengths, spans = choices[0]
                self.assertEqual(lengths["living"], spans)

    def test_door_shift_keeps_a_full_depth_dimension_on_option_b(self):
        for balanced in (False, True):
            with self.subTest(balanced=balanced):
                choices = list(self.proposals("appartement_b", "Optimise les circulations",
                                              balanced=balanced))
                lengths, spans = choices[0]
                self.assertEqual(lengths["living"][1], spans[1])

    def test_l_shaped_kitchen_after_reallocation(self):
        choices = list(self.proposals("studio", "Réduis la cuisine de 1 m²"))
        self.assertIn([2500, 2000], [c["kitchen"] for c, _ in choices])
