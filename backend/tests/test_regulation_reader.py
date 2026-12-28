"""Deterministic fixtures. No files from a client, network or database."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont, features
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

import regulation_reader as reader

_FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def pdf(lines, image=None, arabic=False):
    stream = io.BytesIO()
    c = canvas.Canvas(stream, pagesize=(600, 800))
    for line in lines:
        if arabic:
            # ReportLab's basic drawString positions glyphs from left to right.
            pdfmetrics.registerFont(TTFont("TestArabic", str(_FONT)))
            c.setFont("TestArabic", 12)
            line = line[::-1]
        if image:
            c.drawImage(ImageReader(image), 30, 280, 540, 162)
        c.drawString(40, 740, line)
        c.showPage()
    c.save()
    return stream.getvalue()


def has_model(lang):
    if not shutil.which("tesseract"):
        return False
    langs = subprocess.check_output(["tesseract", "--list-langs"], text=True, timeout=4)
    return lang in langs.splitlines()


class RegulationReader(unittest.TestCase):
    def test_exact_page_numbers_after_sixty_and_end(self):
        lines = [f"Article {n} — Référence de l’étage" for n in range(1, 110)]
        data = pdf(lines)
        batch = reader.read(data, start=106)
        self.assertEqual(109, batch['total'])
        self.assertFalse(batch['partial'])
        self.assertEqual(109, batch['next'])
        self.assertEqual([106, 107, 108], [p['page'] for p in batch['pages']])
        self.assertTrue(all(p['source'] == 'text' and p['text'] == lines[p['page']-1]
                            for p in batch['pages']))
        last = reader.read(data, start=batch["next"])
        self.assertEqual(1, len(last['pages']))
        self.assertIsNone(last['next'])
        self.assertFalse(last['partial'])

    def test_invalid_inputs(self):
        data = pdf(["Article I"])
        for args in ({"start": True}, {"start": 0}, {"count": 0}, {"count": 4},
                     {"start": 2}, {"start": 2.0}, {"ocr_lang": "fra+file"}, {"ocr_lang": []}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                reader.read(data, **args)
        for bad in (b"", None, b"%PDF-false", b"%PDF-" + b"0"*reader.PDF_LIMIT):
            with self.assertRaises(ValueError):
                reader.read(bad)

    def test_oversize_and_blank_pages_are_reported(self):
        batch = reader.read(pdf(["X"*34_000, "", "Article III"]))
        self.assertTrue(batch['partial'])
        self.assertEqual("TEXT_LIMIT", batch['pages'][0]['reason'])
        self.assertEqual("unreadable", batch['pages'][1]['source'])
        self.assertEqual("Article III", batch['pages'][2]['text'])

    def test_missing_model_preserves_other_pages(self):
        with patch.dict(os.environ, {"TESSDATA_PREFIX": "/missing/models"}):
            result = reader.read(pdf(["Article I", "Extrait du bulletin officiel"]))
        self.assertTrue(result['partial'])
        self.assertEqual("Article I", result['pages'][0]['text'])
        self.assertEqual("OCR_UNAVAILABLE", result['pages'][1]['reason'])

    def test_spent_ocr_budget_keeps_progress_and_resumes(self):
        data = pdf(["Article premier", "", "Article suivant"])
        with patch.object(reader, "_scan", return_value=("", "OCR_TIMEOUT")):
            batch = reader._batch(data, 1, 3, "fra")
            self.assertTrue(batch['partial'])
            self.assertEqual(2, batch['next'])
            self.assertEqual([1], [p['page'] for p in batch['pages']])
            retry = reader._batch(data, batch["next"], 1, "fra")
            self.assertEqual("OCR_TIMEOUT", retry['pages'][0]['reason'])
            self.assertEqual(3, retry['next'])

    @unittest.skipUnless(_FONT.exists(), "Arabic typeface required")
    def test_arabic_native(self):
        line = "المادة الأولى"
        item = reader.read(pdf([line], arabic=True))['pages'][0]
        self.assertEqual("text", item['source'])
        self.assertEqual(line, item['text'])

    @unittest.skipUnless(_FONT.exists() and has_model("fra"), "French Tesseract model required")
    def test_french_scan_with_selectable_watermark(self):
        with Image.new("L", (1000, 300), 255) as image:
            ImageDraw.Draw(image).text((40, 90), "Article 29 du règlement", fill=0,
                                        font=ImageFont.truetype(str(_FONT), 66))
            data = pdf(["Extrait du bulletin officiel Source : www.sgg.gov.ma"], image)
        item = reader.read(data, ocr_lang="fra")['pages'][0]
        self.assertEqual("ocr", item['source'])
        self.assertIn("Article 29", item['text'])

    @unittest.skipUnless(_FONT.exists() and features.check("raqm") and has_model("ara"),
                         "Arabic Tesseract model, typeface and shaping engine required")
    def test_arabic_scan(self):
        with Image.new("L", (1000, 300), 255) as image:
            ImageDraw.Draw(image).text((80, 70), "المملكة المغربية", fill=0, direction="rtl",
                                        font=ImageFont.truetype(str(_FONT), 73))
            data = pdf([""], image)
        item = reader.read(data, ocr_lang="ara")['pages'][0]
        self.assertEqual("ocr", item['source'])
        self.assertIn("المغربية", item['text'])


class ProgressAndScope(unittest.TestCase):
    def test_first_scan_yields_and_next_resumes(self):
        with patch.object(reader, "_scan", return_value=("Article premier", None)):
            data = pdf(["", "Article deux"])
            first = reader._batch(data, 1, 3, "fra")
            self.assertTrue(first["partial"])
            self.assertEqual(2, first["next"])
            self.assertEqual("ocr", first["pages"][0]["source"])
            second = reader._batch(data, first["next"], 3, "fra")
            self.assertEqual("Article deux", second["pages"][0]["text"])
            self.assertIsNone(second["next"])

    def test_preproduction_bench_scope(self):
        import regulation_bench
        import regulation_catalog
        import verify_p15
        docs = [r for r in regulation_catalog.items() if r["id"] in verify_p15.PAGES]
        self.assertEqual(30, len(docs))
        self.assertTrue(all(regulation_bench.allowed(r["url"]) for r in docs))
        for url in ("https://example.org/wp-content/uploads/sample.pdf", "http://ordrearchicentre.org/",
                    "https://ordrearchicentre.org/path", "https://ordrearchicentre.org@other.org/wp-content/uploads/a.pdf"):
            self.assertFalse(regulation_bench.allowed(url))
