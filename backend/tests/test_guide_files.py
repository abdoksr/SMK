"""Read back P11 drawings from the real engine, on synthetic lots only."""
from copy import deepcopy
from io import StringIO
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

import ezdxf
from shapely import Polygon, box

from export_validator import _pdf_text, _stream
from guide_files import dxf, pdf, svg, section_svg
from levels import generate
from stepped_levels import propose


def read_cad(data):
    return ezdxf.read(StringIO(data.decode("utf-8")))


def print_labels(data):
    _, content = _stream(data)
    return {text for text, _, _ in _pdf_text(content)}


class GuidedSheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dimensions = dict(width=8, depth=10, court_width=3, court_depth=4)
        home = propose(**dimensions, heights=(2.55,)*3)
        mixed = propose(**dimensions, side="right", start=1, commercial=True,
                        heights=(5.2, 2.5, 2.5), balanced=True, lang="en")
        cls.home = home["variants"][0]["floors"]
        cls.mixed = mixed["variants"][-1]["floors"]

    def test_balanced_and_standard_native_floor_exports(self):
        for lang, levels in (("fr", self.home), ("en", self.mixed)):
            for i, plan in enumerate(levels):
                with self.subTest(lang=lang, floor=i):
                    before = deepcopy(plan)
                    labels = print_labels(pdf(plan, lang))
                    self.assertIn("1/50 · A3 · mm", labels)
                    self.assertNotIn("N", labels)
                    notice = "Étude provisoire" if lang == "fr" else "Provisional study"
                    self.assertTrue(any(label.startswith(notice) for label in labels))
                    if i == 3:
                        self.assertIn("Avec escalier et terrasse" if lang == "fr" else "With stairs and terrace", labels)
                    drawing = read_cad(dxf(plan, lang))
                    self.assertEqual(drawing.header["$INSUNITS"], 4)
                    audit = drawing.audit()
                    self.assertFalse(audit.fixes or audit.errors)
                    frame = drawing.layouts.get("SMK-A3")
                    self.assertFalse(frame.query('INSERT[name=="SMK-NORD"]'))
                    self.assertTrue(any(obj.dxf.text.startswith(notice) for obj in frame.query("TEXT")))
                    model = drawing.modelspace()
                    self.assertFalse(model.query('INSERT[name=="SMK-NORD"]'))
                    self.assertEqual(len(model.query('DIMENSION')), len(plan["dimensions"]))
                    contours = list(model.query('LWPOLYLINE[layer=="SMK-SURFACES"]'))
                    self.assertEqual(len(contours), len(plan["cells"]))
                    for entity, room in zip(contours, plan["cells"]):
                        self.assertTrue(entity.closed)
                        self.assertTrue(Polygon(entity.get_points("xy")).equals(Polygon(room["polygon"])))
                    court = list(model.query('LWPOLYLINE[layer=="SMK-COUR"]'))
                    if plan["court_mm"]:
                        self.assertEqual(len(court), 1)
                        self.assertTrue(court[0].closed)
                        self.assertTrue(Polygon(court[0].get_points("xy")).equals(box(*plan["court_mm"])))
                    else:
                        self.assertFalse(court)
                    self.assertEqual(plan, before)

    def test_wrong_court_is_never_drawn(self):
        p = dict(self.home[0], court_mm=[5000, 6000, 8000, 10000])
        for writer in (svg, pdf, dxf):
            with self.assertRaises(ValueError):
                writer(p)

    def test_svg_is_inert_and_no_source_document_is_exported(self):
        plan = deepcopy(self.home[0])
        plan["document"] = {"evidence":"NOT-A-ROOM"}
        plan["cells"][0]["name"] = "<script> & <img>"
        raw = svg(plan, "fr")
        self.assertNotIn("NOT-A-ROOM", raw)
        doc = ET.fromstring(raw)
        self.assertEqual(doc.get("viewBox"), "0 0 420 297")
        tags = {el.tag.split("}")[-1] for el in doc.iter()}
        self.assertEqual(tags, {"svg", "title", "rect", "polygon", "polyline", "text"})
        self.assertIn("<script> & <img>", list(doc.itertext()))
        self.assertNotIn(b"NOT-A-ROOM", dxf(plan, "fr"))
        self.assertFalse(any("NOT-A-ROOM" in label for label in print_labels(pdf(plan, "fr"))))

    def test_legacy_storeys_keep_orientation_and_annotated_preview(self):
        plan = generate(Path(__file__).with_name("levels1.txt").read_text(encoding="utf-8"))["floors"][0]
        self.assertIn("N", print_labels(pdf(plan)))
        self.assertIn("N", list(ET.fromstring(svg(plan)).itertext()))
        drawing = read_cad(dxf(plan))
        self.assertTrue(drawing.layouts.get("SMK-A3").query('INSERT[name=="SMK-NORD"]'))
        self.assertFalse(drawing.modelspace().query('LWPOLYLINE[layer=="SMK-COUR"]'))

    def test_p12_section_diagram_recomputed_from_elevations(self):
        for lang, stack in (("fr",self.home),("en",self.mixed)):
            shape = ET.fromstring(section_svg(stack,lang))
            labels = list(shape.itertext())
            expected = ["+0,00 m","+2,55 m","+5,10 m","+7,65 m","+10,45 m"] if lang=="fr" else [
                        "+0.00 m","+5.20 m","+7.70 m","+10.20 m","+13.00 m"]
            self.assertEqual([text for text in labels if text.startswith("+")],expected)
            self.assertTrue(any("coupe constructive" in text or "construction section" in text
                                for text in labels))
            p = deepcopy(stack[0])
            p["level"]["section"]["top_mm"] += 50
            with self.assertRaises(ValueError):
                section_svg([p,*stack[1:]],lang)
            for writer in (pdf,dxf,svg):
                with self.assertRaises(ValueError):
                    writer(p,lang)
