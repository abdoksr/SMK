"""P22 presentation must remain an overlay, including on mirrored and mixed lots."""
from copy import deepcopy
from io import StringIO
from unittest import TestCase
from xml.etree import ElementTree as ET

import ezdxf
from shapely import Polygon, box

from building_readback import signature, compare
from export_validator import _pdf_text, _stream
from stepped_levels import propose
from studio_cad import dxf
from studio_sheets import scene, supports, svg, pdf, STYLES


class StudioSheets(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.levels = propose(width=8, depth=10, court_width=3, court_depth=4,
                             side="left", stair_kind="l", bedrooms=3)["variants"][0]["floors"]

    def test_same_extents_geometry_sources_and_witnesses(self):
        for p in self.levels:
            before = deepcopy(p)
            self.assertTrue(supports(p))
            a, b = [scene(p, "fr", style) for style in STYLES]
            self.assertEqual((a.scale, b.scale), (50, 50))
            self.assertEqual((a.ox, a.oy), (b.ox, b.oy))
            self.assertLess(len(a.visible_dims), len(b.visible_dims))
            self.assertEqual(len(b.visible_dims), len(p["dimensions"]))
            for d in (a, b):
                for rec, source in zip(d.dims, p["dimensions"], strict=True):
                    self.assertEqual((*rec[:3], rec[4]), (*source[:3], source[4]))
                for i in d.visible_dims:
                    vertical, _, _, axis, _ = d.dims[i]
                    self.assertFalse(0 <= axis <= (d.w if vertical else d.h))
            self.assertEqual(p, before)

    def test_exterior_labels_and_interiors_do_not_mask_furniture(self):
        for p in self.levels:
            for style in STYLES:
                d = scene(p, "fr", style)
                self.assertFalse(d.callouts)
                for x, y, _, _, w, h, _ in d.labels:
                    label = box(x-w/2, y-h/2, x+w/2, y+h/2)
                    self.assertTrue(any(poly.covers(label) for _, poly in d.rooms))
                    for o in p["objects"]:
                        self.assertEqual(label.intersection(Polygon(o["polygon"])).area, 0)

    def test_vector_exports_share_names_and_areas(self):
        mixed = propose(width=8, depth=10, court_width=3, court_depth=4, side="right",
                        start=1, commercial=True, heights=(5.2, 2.5, 2.5), balanced=True, lang="en")
        for lang, p in (("fr", self.levels[0]), ("en", mixed["variants"][-1]["floors"][1])):
            for style in STYLES:
                d = scene(p, lang, style)
                self.assertTrue(d.labels)
                xml = set(ET.fromstring(svg(p, lang, style)).itertext())
                _, content = _stream(pdf(p, lang, style))
                labels = {text for text, _, _ in _pdf_text(content)}
                for _, _, name, area, *_ in d.labels:
                    self.assertTrue({name, area} <= xml & labels, (name, area))

    def test_readback_detects_moved_ink_even_if_p21_model_is_unchanged(self):
        raw = dxf(self.levels[0], "fr", "technique")
        doc = ezdxf.read(StringIO(raw.decode()))
        wall = doc.modelspace().query('LWPOLYLINE[layer=="SMK-P22-MURS"]')[0]
        wall.translate(20, 0, 0)
        out = StringIO()
        doc.write(out)
        changed = out.getvalue().encode()
        self.assertEqual(signature(raw), signature(changed))
        self.assertIn("Écart sur SMK-P22-MURS", compare(signature(raw, visible=True), changed, True, visible=True))

    def test_unsupported_sheet_does_not_fake_a_rectangular_site(self):
        self.assertFalse(supports(dict(self.levels[0], parcel={"irregular":True})))
        with self.assertRaises(ValueError):
            scene(self.levels[0], "fr", "unknown")
