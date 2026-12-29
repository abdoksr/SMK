"""Small synthetic CAD sheets. No client data, storage or network."""

import json
import unittest
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject
from reportlab.pdfgen.canvas import Canvas
from sheet_reader import PT, SheetError


def fixture(scale=100, dimensioned=True, mixed=False, walls=True, facade=8):
    buf = BytesIO()
    page = Canvas(buf, pagesize=(1000, 700), invariant=1)
    page.translate(60, 80)
    p = 1000 * PT / scale
    page.setFont("Helvetica", 0.4 * p)
    page.drawString(0, 0, "PLAN RDC")
    if walls:
        page.addLiteral("/OC /Walls BDC")
        for x, y, w, h in [
            (0, 2, 8, 0.2),
            (0, 11.8, 8, 0.2),
            (0, 2, 0.2, 10),
            (7.8, 2, 0.2, 10),
            (3, 2, 0.1, 10),
        ]:
            page.rect(x * p, y * p, w * p, h * p, fill=1)
        page.addLiteral("EMC")
    if facade:
        page.drawString(13 * p, 0, "FACADE")
        page.rect(13 * p, 2 * p, facade * p, 9 * p)
    if dimensioned:
        page.addLiteral("/OC /Dims BDC")
        for i, value in enumerate((2, 3, 4, 5, 6, 7)):
            q = p / 2 if mixed and i >= 3 else p
            y = (13 + 0.7 * i) * p
            page.line(0, y, value * q, y)
            page.setFont("Helvetica", 0.18 * p)
            page.drawCentredString(value * q / 2, y + 0.06 * p, f"{value:.2f}")
        page.addLiteral("EMC")
    page.showPage()
    page.save()
    writer = PdfWriter(clone_from=PdfReader(buf))
    props = DictionaryObject()
    for key, name in [("/Dims", "DIMENSIONING"), ("/Walls", "MURS")]:
        props[NameObject(key)] = writer._add_object(
            DictionaryObject(
                {NameObject("/Type"): NameObject("/OCG"), NameObject("/Name"): TextStringObject(name)}
            )
        )
    writer.pages[0]["/Resources"][NameObject("/Properties")] = props
    writer.root_object[NameObject("/OCProperties")] = DictionaryObject(
        {NameObject("/OCGs"): ArrayObject(props.values()), NameObject("/D"): DictionaryObject()}
    )
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class SheetAnalysis(unittest.TestCase):
    def review(self, data, scale="auto"):
        from sheet_analysis import process

        return json.loads(process(data, scale, "review", False))

    def test_scale_evidence_and_faces_in_both_directions(self):
        from sheet_analysis import analyse

        for n in (75, 100, 150, 200, 500):
            with self.subTest(scale=n):
                _, result, marks = analyse(fixture(n))
                self.assertEqual(result["scale"], n)
                self.assertEqual(result["scale_source"], "dimensions")
                self.assertGreaterEqual(result["scale_matches"], 3)
                view = result["views"][0]
                self.assertEqual((view["label"], view["width_m"], view["depth_m"]), ("RDC", 8, 10))
                self.assertEqual(len(marks), result["dimensions"])
                self.assertTrue(any(m.vertical and m.text == "10,00" for m in marks))
                self.assertTrue(any(not m.vertical and m.text == "8,00" for m in marks))
                self.assertIn("2,80", [m.text for m in marks])
                self.assertIn("4,70", [m.text for m in marks])

    def test_no_scale_or_ambiguous_scale(self):
        from sheet_analysis import process

        undecided = fixture(dimensioned=False)
        self.assertFalse(self.review(undecided)["ready"])
        self.assertEqual(self.review(undecided, "100")["scale_source"], "manual")
        self.assertTrue(self.review(undecided, "100")["ready"])
        mixed = fixture(mixed=True)
        for scale in ("auto", "100", "50"):
            result = self.review(mixed, scale)
            self.assertFalse(result["ready"])
            self.assertIsNone(result["scale"])
            self.assertIn("Plusieurs échelles", result["issues"][0]["message"])
        for request in [("auto", True), ("100", False), ("50", True), ("1", True)]:
            with self.assertRaises(SheetError):
                process(fixture(), request[0], "pdf", request[1])

    def test_vector_layer_is_reversible(self):
        from sheet_analysis import process
        from sheet_dimensions import LAYER

        data = fixture()
        output = process(data, "100", "pdf", True)
        old = PdfReader(BytesIO(data)).pages[0]
        pdf = PdfReader(BytesIO(output))
        page = pdf.pages[0]
        self.assertEqual(old.mediabox, page.mediabox)
        src = page["/Contents"]
        self.assertEqual(old.get_contents().get_data(), src[1].get_object().get_data())
        self.assertIn("8,00", page.extract_text())
        oc = pdf.root_object["/OCProperties"]
        self.assertEqual(oc["/OCGs"][-1].get_object()["/Name"], LAYER)
        self.assertIn(oc["/OCGs"][-1], oc["/D"]["/ON"])
        with self.assertRaises(SheetError):
            process(output, "100", "pdf", True)

    def test_missing_walls_and_unsupported_files(self):
        from sheet_analysis import process

        report = self.review(fixture(walls=False))
        self.assertEqual((report["ready"], report["dimensions"]), (False, 0))
        with self.assertRaises(SheetError):
            process(fixture(walls=False), "100", "pdf", True)
        for option in ("multiple", "rotate", "link", "crop"):
            writer = PdfWriter(clone_from=PdfReader(BytesIO(fixture())))
            if option == "multiple":
                writer.add_blank_page(width=600, height=800)
            if option == "rotate":
                writer.pages[0].rotate(90)
            if option == "link":
                writer.add_uri(0, "https://example.invalid/", [10, 10, 11, 11])
            if option == "crop":
                writer.pages[0].cropbox.upper_right = (120, 110)
            out = BytesIO()
            writer.write(out)
            with self.assertRaises(SheetError):
                self.review(out.getvalue())

    def test_cross_view_notices(self):
        from sheet_geometry import View, checks

        self.assertTrue(
            any("Largeur projetée" in i["message"] for i in self.review(fixture(facade=7))["issues"])
        )
        self.assertFalse(
            any("Largeur projetée" in i["message"] for i in self.review(fixture(facade=8))["issues"])
        )
        views = [
            View("floor", "RDC", (0, 0, 8, 10), heights=[2.8, 3]),
            View("floor", "R+1", (0, 0, 8, 10), levels=[3.1, 3.1]),
            View("floor", "R+2", (0, 0, 8, 10), levels=[3.1, 3.1, 5.9]),
            View("foundation", "Fondations", (0, 0, 8.4, 10)),
            View("section", "Coupe", (0, 0, 9, 11), section_height=9.9),
            View("facade", "Façade", (0, 0, 8, 11), levels=[0.15, 3.1, 6, 9.5]),
        ]
        messages = " ".join(i["message"] for i in checks(views))
        for fragment in ("ne progressent pas", "Hauteurs sous dalle", "8,40 m", "9,90 m", "9,35 m", "5,90 m"):
            self.assertIn(fragment, messages)

    def test_door_and_text_kept_clear(self):
        from sheet_dimensions import Layout, _meets
        from sheet_geometry import View

        view = View(
            "floor",
            "RDC",
            (2, 2, 10, 12),
            walls=[(2, 2, 2.2, 12), (9.8, 2, 10, 12)],
            swings=[(9, 6.6, 9.8, 7.5)],
        )
        keep = (5.3, 5.1, 6.6, 5.6)
        layout = Layout(25, 19, [], [("Texte", *keep)])
        layout.add(view)
        inner = [m for m in layout.used if m.base is None]
        self.assertEqual(len(inner), 1)
        for m in inner:
            self.assertFalse(_meets(m.area(), view.swings[0]))
            self.assertFalse(_meets(m.area(), keep))

    def test_switching_off_overlay_restores_the_rendering(self):
        import pypdfium2 as pdfium
        from sheet_analysis import process

        def pixels(data):
            with pdfium.PdfDocument(data) as pdf:
                bitmap = pdf[0].render(scale=1.5)
                return bitmap.to_pil().tobytes()

        source = fixture()
        result = process(source, "100", "pdf", True)
        expected = pixels(source)
        self.assertNotEqual(expected, pixels(result))
        writer = PdfWriter(clone_from=PdfReader(BytesIO(result)))
        settings = writer.root_object["/OCProperties"]
        layer = settings["/OCGs"][-1]
        settings["/D"]["/ON"].remove(layer)
        settings["/D"][NameObject("/OFF")] = ArrayObject([layer])
        out = BytesIO()
        writer.write(out)
        self.assertEqual(expected, pixels(out.getvalue()))

    def test_measured_endpoints_and_printed_values_match(self):
        import re
        from math import hypot

        from sheet_analysis import process

        for scale in (75, 100, 500):
            result = process(fixture(scale), str(scale), "pdf", True)
            pdf = PdfReader(BytesIO(result), strict=True)
            layer = pdf.pages[0]["/Contents"][-1].get_object().get_data()
            point_factor = float(layer.split(b" cm\n")[0].splitlines()[-1].split()[0])
            marks = layer.split(b".013 w\n")[1:]
            self.assertGreater(len(marks), 1)
            for mark in marks:
                lines = mark.splitlines()
                # The second and third strokes are the extension leaders or ticks.
                first, second = (lines[i].split() for i in (2, 6))

                def centre(line):
                    return tuple((float(line[k]) + float(line[k + 3])) / 2 for k in (0, 1))

                x, y = centre(first)
                u, v = centre(second)
                measured = hypot(x - u, y - v) * point_factor * scale / (PT * 1000)
                printed = float(re.search(rb"\(([\d,]+)\) Tj", mark)[1].replace(b",", b"."))
                self.assertAlmostEqual(printed, measured, delta=0.00501)
