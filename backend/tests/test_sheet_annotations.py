"""Measure the printable room labels and native dimensions, not only the schedule."""
from copy import deepcopy
from io import StringIO
import re
import unittest

import ezdxf
from reportlab.lib.units import mm
from shapely import LineString, Point, Polygon, box, union_all

from architecture_cad import denominator
from architecture_files import dxf, pdf
from sheet_annotations import presentation
from test_architecture_files import fixture, page_content
from test_plan_revision import source
from test_redistribution import studies


def pdf_marks(data):
    """Extract ReportLab's vector text anchor, point size and WinAnsi content."""
    stream = page_content(data)
    for match in re.finditer(rb'\nq\n[-.0-9 ]+ ([-.0-9]+) ([-.0-9]+) cm\n[^\n]*\n'
                             rb'BT /F\d+ ([.\d]+) Tf [^\n]*\nBT .*? Tm \((.*)\) Tj T\* ET', stream):
        x, y, size, text = match.groups()
        value = re.sub(rb'\\([0-7]{3})', lambda m: bytes([int(m[1], 8)]), text)
        yield float(x)/mm, float(y)/mm, float(size), value.decode("cp1252")


class SheetAnnotations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studio = fixture()
        cls.flat = source("appartement_b")[0]
        cls.patio = studies("patio")[1][0]

    def test_area_and_name_on_the_drawing_in_both_exports(self):
        for plan, lang in ((self.studio, "fr"), (self.flat, "en"), (self.patio, "fr")):
            original = deepcopy(plan)
            sheet = presentation(plan, lang)
            w, h = plan["width"]*1000, plan["depth"]*1000
            scale = denominator(w, h)
            marks = list(pdf_marks(pdf(plan, lang)))
            doc = ezdxf.read(StringIO(dxf(plan, lang).decode()))
            model = doc.modelspace()
            labels = list(model.query('TEXT[layer=="SMK-TEXTES"]'))
            axes = [LineString([tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]])
                    for e in model.query('LINE[layer=="SMK-AXES"]')]
            for cell in sheet["cells"]:
                note = cell["annotation"]
                inside = box(*note["bounds"]).buffer(-.01)
                self.assertFalse(any(a.intersects(inside) for a in axes))
                area = f'{cell["area"]:.2f} m²'
                expected = area.replace(".", ",") if lang == "fr" else area
                self.assertEqual(note["lines"][-1][2], expected)
                self.assertEqual(" ".join(line[2] for line in note["lines"][:-1]), cell["name"])
                for x, y, text, size in note["lines"]:
                    self.assertGreaterEqual(size, 7.4)
                    px, py = 158+(x-w/2)/scale, 145+(y-h/2)/scale
                    # Verify both the string and the coordinate within the plan,
                    # so a matching string in the schedule cannot pass this test.
                    self.assertTrue(any(t == text and s == size and abs(u-px)+abs(v-py) < .001
                                        for u, v, s, t in marks), (text, px, py))
                    tag, = [t for t in labels if t.plain_text() == text and
                            Point(tuple(t.dxf.align_point)[:2]).distance(Point(x, y)) < .001]
                    self.assertGreaterEqual(tag.dxf.height/scale, 1.8)
                    self.assertEqual(tag.dxf.rotation, 90 if note["vertical"] else 0)
            dims = list(model.query('DIMENSION[layer=="SMK-COTES"]'))
            self.assertEqual(len(dims), len(plan["dimensions"]))
            for dim, source_dim, bounds in zip(dims, plan["dimensions"], sheet["dimension_boxes"]):
                self.assertAlmostEqual(dim.get_measurement(), abs(source_dim[2]-source_dim[1]))
                text, = (e for e in dim.virtual_entities() if e.dxftype() == "MTEXT")
                self.assertGreaterEqual(text.dxf.char_height/scale, 1.8)
                self.assertLess(box(*bounds).centroid.distance(Point(tuple(text.dxf.insert)[:2])), .001)
            self.assertEqual(plan, original)

    def test_room_and_measurement_clearances(self):
        for plan in (self.studio, self.flat, self.patio, source("appartement_76")[0]):
            drawing = presentation(plan)
            marks = []
            obstacles = [Polygon(o["swing"]) for o in plan.get("openings", []) if o.get("swing")]
            obstacles += [Polygon(o["polygon"]) for o in plan.get("objects", [])]
            obstacles += [LineString(line) for key in ("fixtures", "sanitary", "doors", "windows")
                          for line in plan["geometry"].get(key, [])]
            ink = union_all(obstacles)
            for cell in drawing["cells"]:
                note = cell["annotation"]
                rect = box(*note["bounds"])
                room = Polygon(cell["polygon"])
                if note["leader"]:
                    self.assertTrue(room.covers(Point(note["leader"][0])))
                    self.assertLess(rect.distance(Point(note["leader"][1])), .001)
                else:
                    self.assertTrue(room.covers(rect))
                marks.append(rect)
            for v, a, b, line, _ in drawing["dimensions"]:
                stroke = LineString([(line, a), (line, b)] if v else [(a, line), (b, line)])
                self.assertFalse(any(stroke.intersects(mark) for mark in marks))
            walls = union_all([Polygon(shape) for layer in ("walls", "partitions")
                               for shape in plan["geometry"][layer]])
            for bounds in drawing["dimension_boxes"][2:]:
                self.assertFalse(walls.intersects(box(*bounds)))
            marks += [box(*b) for b in drawing["dimension_boxes"]]
            for i, mark in enumerate(marks):
                self.assertFalse(ink.intersects(mark), (i, mark))
                self.assertFalse(any(mark.intersects(other) for other in marks[:i]), (i, mark))

    def test_dimension_clearance_does_not_erase_an_opening_measurement(self):
        from sheet_annotations import visible_segments
        for plan in (self.flat, self.patio, source("appartement_76")[0]):
            drawing = presentation(plan)
            for v, lo, hi, axis, _ in drawing["dimensions"]:
                if abs(hi-lo) <= 1000:
                    a, b = [(axis, t) if v else (t, axis) for t in (lo, hi)]
                    self.assertTrue(visible_segments(a, b, drawing["stroke_mask"]), (a, b))

    def test_native_dimension_graphics_clear_equipment(self):
        for p in (self.flat, self.studio):
            doc = ezdxf.read(StringIO(dxf(p).decode()))
            occupied = union_all([Polygon(o["polygon"]) for o in p.get("objects", ())] +
                                 [Polygon(o["swing"]) for o in p.get("openings", ()) if o.get("swing")])
            dims = doc.modelspace().query("DIMENSION")
            self.assertEqual(len(p["dimensions"]), len(dims))
            for dim, (_, a, b, _, _) in zip(dims, p["dimensions"]):
                self.assertAlmostEqual(dim.get_measurement(), abs(a-b))
                for segment in doc.blocks.get(dim.dxf.geometry).query("LINE"):
                    path = LineString([tuple(point)[:2] for point in (segment.dxf.start, segment.dxf.end)])
                    self.assertFalse(path.intersects(occupied))

    def test_wc_assumptions_survive_paper_export(self):
        for lang, phrases in (("fr", ("Extraction mécanique", "Porte pliante")),
                              ("en", ("mechanical ventilation", "Folding door"))):
            page = page_content(pdf(self.flat, lang))
            raw = re.sub(rb'\\([0-7]{3})', lambda v: bytes([int(v[1], 8)]), page).decode("cp1252")
            doc = ezdxf.read(StringIO(dxf(self.flat, lang).decode()))
            texts = [tag.dxf.text for tag in doc.layouts.get("SMK-A3").query("TEXT")]
            for phrase in phrases:
                self.assertIn(phrase, raw)
                self.assertTrue(any(phrase in value for value in texts), texts)

    def test_long_label_and_legacy_symbols(self):
        plan = deepcopy(self.studio)
        plan.pop("objects", None)
        plan.pop("openings", None)
        plan["cells"][0]["name"] = "Entrée principale et vestiaire de réception du personnel"
        drawing = presentation(plan)
        tag = drawing["cells"][0]["annotation"]
        self.assertTrue(len(tag["lines"]) > 2 or tag["leader"])
        self.assertEqual(" ".join(line[2] for line in tag["lines"][:-1]), plan["cells"][0]["name"])
        self.assertTrue(pdf(plan).startswith(b"%PDF"))
        self.assertFalse(ezdxf.read(StringIO(dxf(plan).decode())).audit().errors)
