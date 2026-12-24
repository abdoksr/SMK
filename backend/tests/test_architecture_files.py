"""Read the actual export, not the parameters passed to a writer."""
from base64 import a85decode
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import unittest
import zlib

import ezdxf
from PIL import Image
from shapely import Polygon, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from architecture_files import dxf, pdf, png
from studio_plan import generate


def fixture(width=7):
    text = Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")
    data = interpret(text)
    plan = generate(data["rooms"], dict(data["envelope"], width=width))
    return dict(plan, kind="architecture", issues=[], text="NOT_FOR_EXPORT")


def page_content(blob):
    """Decode the single in-memory ReportLab content stream without OS tools."""
    stream = re.search(rb"stream\r?\n(.*?)endstream", blob, re.S)[1]
    if b"/ASCII85Decode" in blob:
        stream = a85decode(stream, adobe=True)
    if b"/FlateDecode" in blob:
        stream = zlib.decompress(stream)
    return stream


class ArchitectureFiles(unittest.TestCase):
    def test_native_dxf_matches_source(self):
        plan = fixture(7.25)
        raw = dxf(plan)
        self.assertNotIn(b"NOT_FOR_EXPORT", raw)
        drawing = ezdxf.read(StringIO(raw.decode("utf-8")))
        audit = drawing.audit()
        self.assertFalse(audit.errors or audit.fixes)
        self.assertEqual(drawing.header["$INSUNITS"], 4)
        layers = drawing.modelspace().groupby("layer")
        for key in ("MURS", "CLOISONS", "FENETRES", "PORTES", "SANITAIRES", "MOBILIER", "LIMITES"):
            self.assertTrue(layers["SMK-"+key])
        walls = union_all([Polygon(e.get_points("xy")) for e in layers["SMK-MURS"]])
        self.assertEqual(walls.bounds, (0, 0, 7250, 5000))
        labels = [e.plain_text() for e in drawing.modelspace().query("TEXT")]
        self.assertIn("Séjour avec coin nuit", labels)
        self.assertIn("Entrée", labels)
        self.assertEqual(len(layers["SMK-SURFACES"]), len(plan["cells"]))
        for e, room in zip(layers["SMK-SURFACES"], plan["cells"]):
            self.assertEqual(e.dxftype(), "LWPOLYLINE")
            self.assertTrue(e.closed)
            name, area, unit = e.get_xdata("SMK")
            self.assertEqual((name.value, unit.value), (room["name"], "m²"))
            shape = Polygon(e.get_points("xy"))
            self.assertTrue(shape.equals(Polygon(room["polygon"])))
            self.assertAlmostEqual(shape.area, area.value*1_000_000)
        self.assertEqual(len(layers["SMK-COTES"]), len(plan["dimensions"]))
        for dim, (_, start, end, _, _) in zip(layers["SMK-COTES"], plan["dimensions"]):
            self.assertEqual(dim.dxftype(), "DIMENSION")
            self.assertEqual(dim.dxf.text, "<>")
            self.assertIn(dim.dxf.geometry, drawing.blocks)
            self.assertAlmostEqual(dim.get_measurement(), abs(end-start))

    def test_measured_pdf_scale(self):
        for width, denominator in [(7, 25), (7.25, 50)]:
            plan = fixture(width)
            raw = pdf(plan)
            box = re.search(rb"/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)", raw)
            for pt, mm in zip(box.groups(), (420, 297)):
                self.assertAlmostEqual(float(pt)*25.4/72, mm, places=2)
            page = page_content(raw)
            self.assertNotIn(b"NOT_FOR_EXPORT", page)
            self.assertIn(f"1/{denominator} ".encode(), page)
            for word in (b"Demand", b"Obtenu", b"Hypoth", b"Limites", b"Hors ex", b"100 %"):
                self.assertIn(word, page)
            # Every wall polygon must have the exact physical span printed.
            closed_paths = re.findall(rb"^n ([\d. ml]+) h$", page, re.M)
            shapes = [Polygon([(float(x)*25.4/72, float(y)*25.4/72)
                               for x, y in re.findall(rb"([\d.]+) ([\d.]+) [ml]", path)])
                      for path in closed_paths]
            for wall in plan["geometry"]["walls"]:
                expected = Polygon([(158+(x-500*width)/denominator, 145+(y-2500)/denominator)
                                    for x, y in wall])
                self.assertTrue(any(p.equals_exact(expected, .001) for p in shapes))
        en = page_content(pdf(fixture(), "en"))
        for label in (b"Target", b"Drawn", b"Assumptions", b"Limitations", b"29.95"):
            self.assertIn(label, en)

    def test_png_is_decodable_and_preserves_aspect(self):
        raw = png(fixture())
        self.assertNotIn(b"NOT_FOR_EXPORT", raw)
        with Image.open(BytesIO(raw)) as image:
            image.load()
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.width*297, image.height*420)
            self.assertGreater(image.width, 1600)
            self.assertGreater(len(image.getcolors(1 << 20)), 30)

    def test_export_selected_engine_model_without_mutating_it(self):
        for filename, expected in (("studio", (7000, 5000)), ("appartement_76", (11000, 8000)),
                                   ("appartement_b", (13000, 8500))):
            with self.subTest(program=filename):
                text = Path(__file__).with_name(filename+".txt").read_text(encoding="utf-8")
                data = interpret(text)
                report, plans = evaluate(text, data["rooms"], data["envelope"])
                self.assertTrue(report["feasible"], report["issues"])
                plan = plans[0]
                before = json.dumps(plan)
                drawing = ezdxf.read(StringIO(dxf(plan).decode("utf-8")))
                audit = drawing.audit()
                self.assertFalse(audit.errors or audit.fixes)
                model = drawing.modelspace()
                walls = union_all([Polygon(e.get_points("xy")) for e in model.groupby("layer")["SMK-MURS"]])
                self.assertEqual(walls.bounds, (0, 0, *expected))
                self.assertEqual(len(model.groupby("layer")["SMK-SURFACES"]), len(plan["cells"]))
                self.assertCountEqual([round(d.get_measurement(), 3) for d in model.query("DIMENSION")],
                                      [abs(b-a) for _, a, b, _, _ in plan["dimensions"]])
                page = page_content(pdf(plan))
                self.assertIn(b"1/25 " if expected[0] == 7000 else b"1/50 ", page)
                with Image.open(BytesIO(png(plan))) as image:
                    image.verify()
                self.assertEqual(json.dumps(plan), before)

    def test_blocked_studies_never_export(self):
        plan = fixture()
        bad = fixture()
        bad["cells"][0]["area"] += 1
        for exporter in (dxf, png, pdf):
            for study in (dict(plan, kind="zoning"), dict(plan, issues=[dict(severity="critical")]), bad):
                with self.assertRaises(ValueError):
                    exporter(study)
