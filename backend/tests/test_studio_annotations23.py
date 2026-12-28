"""P23 annotations in both exported views of a synthetic 10.48 m house."""
from collections import defaultdict
from io import StringIO
from unittest import TestCase
from xml.etree import ElementTree as ET

import ezdxf
from shapely import Polygon

from export_validator import _pdf_text, _stream
from stepped_levels import propose
from studio_cad import dxf
from studio_sheets import STYLES, pdf, scene, svg


class StudioAnnotations(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stacks = [
            propose(width=8, depth=10, court_width=3, court_depth=4, side=side,
                    stair_kind="l", bedrooms=3, heights=(2.56,)*3, roof_height=2.80,
                    balanced=balanced, profile=dict(reception="modern", kitchen="open", privacy=False)
                    )["variants"][0]["floors"]
            for side, balanced in (("right", False), ("left", True))
        ]

    def test_exterior_chains_keep_witnesses_and_balance_facades(self):
        for stack in self.stacks:
            for plan in stack:
                d = scene(plan, "fr", "technique")
                self.assertEqual(d.scale, 50)
                lines = defaultdict(list)
                for (v, a, b, axis, ref), orig in zip(d.dims, plan["dimensions"], strict=True):
                    self.assertEqual((v, a, b, ref), (*orig[:3], orig[4]))
                    self.assertFalse(0 <= axis <= (d.w if v else d.h))
                    for lo, hi in lines[v, axis]:
                        self.assertTrue(a >= hi or b <= lo, "Overlapping measurements")
                    lines[v, axis].append((a, b))
                north = {axis for v, axis in lines if not v and axis > d.h}
                south = {axis for v, axis in lines if not v and axis < 0}
                self.assertLessEqual(max(len(north), len(south)), 4)
                self.assertLessEqual(abs(len(north)-len(south)), 1)

    def test_ascending_and_descending_arrows_are_on_distinct_flights(self):
        for stack in self.stacks:
            for plan in stack[1:3]:
                d = scene(plan, "fr", "presentation")
                labels = {t for _, t, *_ in d.texts+d.vertical}
                self.assertTrue({"MONTÉE", "DESCENTE"} <= labels)
                arrows = [points for points, layer, _, _, fill, _ in d.paths
                          if layer=="ESCALIER" and fill and len(points)==3]
                self.assertEqual(len(arrows), 2)
                stair = next(poly for c, poly in d.rooms if c["role"]=="stairs")
                self.assertTrue(all(stair.covers(Polygon(arrow)) for arrow in arrows))
                up, down = arrows
                self.assertGreater(up[0][1], up[1][1])
                dx = down[0][0]-down[1][0]
                self.assertEqual(dx < 0, plan["level"]["stairs"]["turn"]=="right")

    def test_empty_court_only_gets_cross_and_entry_has_a_close_marker(self):
        for i, plan in enumerate(self.stacks[0]):
            for style in STYLES:
                d = scene(plan, "fr", style)
                outline = d.plan["_guide"]["court"]["outline"]
                cross = [points for points, layer, *_ in d.paths if layer=="COUR" and len(points)==2]
                self.assertEqual(cross, [[outline[n], outline[n+2]] for n in (0, 1)] if i else [])
                tags = [(x, y) for (x, y), text, *_ in d.texts if text=="ENTRÉE" and y < 0]
                self.assertEqual(tags, [] if i else [(d.street, -6.4*d.scale)])
                if i in (0, 3):
                    directions = {t for _, t, *_ in d.texts+d.vertical} & {"MONTÉE", "DESCENTE"}
                    self.assertEqual(directions, {"DESCENTE"} if i else {"MONTÉE"})

    def test_verified_directions_reach_svg_pdf_and_dxf(self):
        plan = self.stacks[0][1]
        for lang, style, expected in (("fr","technique",{"MONTÉE","DESCENTE"}),
                                      ("en","presentation",{"UP","DOWN"})):
            xml = set(ET.fromstring(svg(plan, lang, style)).itertext())
            _, stream = _stream(pdf(plan, lang, style))
            paper = {s for s, *_ in _pdf_text(stream)}
            doc = ezdxf.read(StringIO(dxf(plan, lang, style).decode()))
            cad = {e.dxf.text for e in doc.modelspace().query('TEXT[layer=="SMK-P22-ANNOTATIONS"]')}
            self.assertTrue(expected <= xml & paper & cad)
