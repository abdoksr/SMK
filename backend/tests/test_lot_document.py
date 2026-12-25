"""Generated PDF fixtures only. Run Tesseract tests on the backend image."""
import io
import json
import shutil
import unittest

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from lot_document import MAX_BYTES, DocumentError, crop, extract_document


def fixture(lines, tile=None):
    output = io.BytesIO()
    doc = canvas.Canvas(output, pagesize=(600, 800))
    for line in lines:
        for index, item in enumerate(line.splitlines()):
            doc.drawString(25, 730-25*index, item)
        if tile is not None:
            doc.drawImage(ImageReader(tile), 25, 510, 550, 165)
        doc.showPage()
    doc.save()
    return output.getvalue()


def table():
    image = Image.new("L", (860, 275), 255)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=26)
    draw.text((28, 12), "TRANCHE 42", font=font, fill=0)
    for x in [16, 295, 574, 835]:
        draw.line((x, 65, x, 263), 0, 2)
    for i, cells in enumerate([("N° LOT", "SURFACE (m²)", "HAUTEUR"),
                               ("LOT 12", "111", "R+2"),
                               ("LOT 13", "111", "R+3"),
                               ("LOT 13", "111", "R+2")]):
        y = 65+49*i
        draw.line((16, y, 835, y), 0, 2)
        for x, text in zip((45, 321, 599), cells):
            draw.text((x, y+7), text, 0, font=font)
    draw.line((16, 261, 835, 261), 0, 2)
    return image


class LotDocument(unittest.TestCase):
    def test_native_and_ambiguous(self):
        result = extract_document(fixture([
            "TRANCHE 33\nLot 27 : 155,75 m² R+4 C\nLOT 29 - 123 m2",
            "LOT 27 : 128 m² R+3\nEntrée : 4 m²",
        ]))
        self.assertEqual(2, result["count"])
        first, second, duplicate = result["lots"]
        self.assertEqual(("27", 155.75, "R+4 C", "33", 1),
                         tuple(first[x] for x in ("number", "area", "kind", "phase", "page")))
        self.assertIn("duplicate", first["flags"])
        self.assertIn("conflicting", duplicate["flags"])
        self.assertIn("incomplete", second["flags"])
        self.assertIsNone(second["kind"])
        self.assertNotIn("ocr", result["pages"][0]["source"])
        json.dumps(result, allow_nan=False)

    def test_preserve_programme_without_inventing_lots(self):
        r = extract_document(fixture(["Maison R+1\nSalon 26 m²\n3 chambres de 12 m²\nLot 38"]))
        self.assertEqual([], r["lots"])
        self.assertIn("Salon 26", r["pages"][0]["text"])

    def test_invalid_inputs(self):
        pdf = fixture(["Projet"])
        for payload in (b"", b"%PDF-broken", b"%PDF-"+b"x"*MAX_BYTES, b"not a PDF"):
            with self.assertRaises(DocumentError):
                extract_document(payload)
        for page in (0, -1, 2, True, 1.0):
            with self.assertRaises(DocumentError):
                extract_document(pdf, page=page)
        for rect in ([], [0, 0, 0, 1], [0, .5, 1, .2], [-1, 0, 1, 1],
                     [0, 0, float("nan"), 1], [0, True, 1, 1], [0, 0, 1, 1.1]):
            with self.assertRaises(DocumentError):
                crop(pdf, 1, rect)

    def test_cropped_source_has_bounded_dimensions(self):
        png = crop(fixture(["Document"]), 1, [0, .05, .3, .14])
        with Image.open(io.BytesIO(png)) as im:
            self.assertEqual("PNG", im.format)
            self.assertLessEqual(im.width, 1026)
            self.assertLessEqual(im.height, 422)
            self.assertLess(im.convert("L").getextrema()[0], 120)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required for scanned tables")
    def test_hybrid_scan_page_selection(self):
        sample = fixture(["Première page", "Annexe"], table())
        r = extract_document(sample, page=2)
        self.assertEqual(["text", "hybrid"], [p["source"] for p in r["pages"]])
        self.assertTrue(all(item["page"] == 2 for item in r["lots"]))
        self.assertEqual(["12", "13", "13"], [x["number"] for x in r["lots"]])
        self.assertEqual(111, r["lots"][0]["area"])
        self.assertEqual("R+2", r["lots"][0]["kind"])
        self.assertIn("duplicate", r["lots"][1]["flags"])
        self.assertIn("ocr", r["lots"][0]["flags"])
        self.assertIn("Première", r["pages"][0]["text"])
        png = crop(sample, 2, r["lots"][0]["box"])
        with Image.open(io.BytesIO(png)) as im:
            self.assertLess(im.convert("L").getextrema()[0], 120)

    def test_lot_suffix_and_no_cross_line_guess(self):
        result = extract_document(fixture(["Lot E43 de 166 m² R+2/C\nLot 89\n150 m² R+4"]))
        self.assertEqual(1, len(result["lots"]))
        self.assertEqual("R+2 C", result["lots"][0]["kind"])
        self.assertEqual("E43", result["lots"][0]["number"])

    def test_missing_ocr_preserves_native_text_and_reports_page(self):
        from unittest.mock import patch
        sample = fixture(["Plan de test"], table())
        with patch("lot_ocr.subprocess.run", side_effect=FileNotFoundError):
            r = extract_document(sample)
        self.assertEqual([], r["lots"])
        self.assertEqual([{"page": 1, "code": "OCR_UNAVAILABLE"}], r["warnings"])
        self.assertIn("Plan de test", r["pages"][0]["text"])

    def test_pagination_limit(self):
        from lot_document import MAX_PAGES
        with self.assertRaises(DocumentError) as error:
            extract_document(fixture(["Annexe"] * (MAX_PAGES+1)))
        self.assertEqual("PDF_LIMIT", error.exception.code)
