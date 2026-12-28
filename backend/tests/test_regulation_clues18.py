"""Tests for page-local reading, independent of parcel checks and legality.

Offline reference set (catalogue ID, PDF page, 1-based line in the frozen
reading). From backend, to replay on a chosen checkout without re-running
OCR, put that checkout's backend on PYTHONPATH and execute this file with
the directory of JSON pages and the directory of original catalogue PDFs.
This measures targeted regression cases, not accuracy on unseen files.
The public documents and their extracted text are never included here.
"""
import json
from pathlib import Path
import sys
import unittest

import regulation_catalog as catalog


# A positive reference must match all specified fields. A negative one
# requires rejection of the exact false label at the marked position.
# "warning" requires a visible abstention, never a silent omission.
REFERENCES = (
    ("04", 2, 26, "signal", {"kind": "article", "reference": "المادة 1-54"}),
    ("04", 2, 54, "signal", {"kind": "article", "reference": "المادة 54 -2"}),
    ("08", 34, 74, "warning", {"flag": "UNIT_CONFLICT", "value": ""}),
    ("11", 24, 2, "reject", {"field": "coverage"}),  # Financial penalty, not C.E.S.
    ("15", 17, 24, "hint", {"field": "levels", "value": "R+3"}),
    ("16", 49, 57, "hint", {"field": "area", "value": "1 000", "unit": "m²",
                           "nearby_section": "2.6.3.7", "section_line": 47}),
    ("16", 83, 17, "warning", {"flag": "UNALIGNED", "value": ""}),
    ("16", 129, 19, "warning", {"flag": "UNALIGNED", "value": "",
                                 "nearby_section": "4.2.11.2"}),
    ("16", 135, 31, "hint", {"field": "area", "value": "1 000", "unit": "m2"}),
    ("16", 138, 2, "hint", {"field": "area", "value": "1 000", "unit": "m²"}),
    ("19", 83, 31, "reject", {"field": "cos"}),  # Trigonometry.
    ("20", 14, 9, "hint", {"field": "glazing_ratio", "value": "45", "unit": "%"}),
    ("21", 7, 6, "warning", {"flag": "NUMBER_RISK", "value": ""}),  # Old unit notation.
    ("21", 15, 16, "hint", {"field": "court", "value": "2", "unit": "mètres",
                             "nearby_article": "ART. 31"}),
    ("21", 15, 24, "warning", {"flag": "LOST_COLUMNS", "value": "", "column": None}),
    ("21", 16, 15, "warning", {"flag": "LOST_COLUMNS", "value": "", "column": None}),
    ("21", 17, 21, "hint", {"field": "ventilation", "nearby_article": "ART. 32",
                            "value": "0,80 x 1", "unit": "m"}),
    ("21", 23, 66, "warning", {"flag": "RATIO_REVIEW", "field": "opening_ratio",
                               "nearby_article": "ART, 63", "value": "1/6me"}),
    ("21", 23, 69, "warning", {"flag": "NUMBER_RISK", "value": ""}),  # OCR lost a digit.
    ("21", 33, 41, "hint", {"field": "street", "value": "5", "unit": "m"}),
    ("30", 7, 12, "warning", {"field": "glazing_ratio", "flag": "COMPARISON",
                             "value": "45", "qualifier": "unknown"}),
    ("30", 7, 14, "warning", {"field": "glazing_ratio", "flag": "COMPARISON",
                             "value": "45", "qualifier": "unknown"}),
    ("34", 78, 35, "reject", {"field": "levels"}),  # Decimal in an equation.
    ("35", 7, 2, "signal", {"kind": "topic", "reference": "Ventilation"}),
)


def replay(cache, originals):
    results = []
    for doc, page, line, action, expected in REFERENCES:
        if catalog.identified((originals / f"{doc}.pdf").read_bytes()) != doc:
            raise ValueError(f"Unexpected PDF {doc}")
        record = json.loads((cache / f"{doc}_{page:04}.json").read_text("utf-8"))
        text = record["text"]
        if (record["page"] != page or len(text.splitlines()) < line
                or record["source"] not in ("text", "ocr")):
            raise ValueError(f"Unexpected page {doc}/{page}")
        group = (catalog.signals(text) if action == "signal"
                 else catalog.prescriptions(text, page, record["source"]))
        rows = [h for h in group if h["line"] == line]
        found = any(
            h["verified"] is False and text.startswith(h.get("reference", h["excerpt"]), h["offset"])
            and all(v in h["warnings"] if k == "flag" else h.get(k) == v
                    for k,v in expected.items()) for h in rows)
        results.append(dict(doc=doc, page=page, line=line, kind=action,
                            passed=not found if action=="reject" else found))
    return results


class Cautions(unittest.TestCase):
    def test_literal_only(self):
        for phrase, field, cue in (
                ("Cour minimale de 12 m².", "court", "minimum"),
                ("Surface minimale de la cour de 12 m².", "court", "minimum"),
                ("Hauteur maximale : 11,5 m.", "height", "maximum"),
                ("Hauteur totale maximale de 11,50 m.", "height", "maximum"),
                ("Petit côté minimal de la cour : 3 m.", "court", "minimum"),
                ("Dimension minimale de la cour : 3 m.", "court", "minimum"),
                ("Hauteur maximale du bâtiment : 12 m.", "height", "maximum"),
                ("Recul minimal sur rue : 5 m.", "setback", "minimum"),
                ("Recul minimal au fond : 4 m.", "setback", "minimum"),
                ("Emprise maximale du RDC : 65 %.", "coverage", "maximum"),
                ("مساحة الفناء الدنيا ١٢ م²", "court", "minimum"),
                ("الارتفاع الأقصى ١١٫٥ م", "height", "maximum")):
            with self.subTest(phrase=phrase):
                text = "  «المادة 54 -2.\n"+phrase
                h, = catalog.prescriptions(text, 6)
                self.assertEqual((h["field"], h["qualifier"], h["warnings"]), (field,cue,[]))
                self.assertEqual(h["article_line"], 1)
                self.assertEqual(h["nearby_article"], "المادة 54 -2")
                self.assertTrue(text.startswith(h["nearby_article"], h["article_offset"]))
                self.assertTrue(text.startswith(h["context"], h["context_offset"]))
                self.assertFalse(h["verified"])

    def test_exceptions_and_limits_of_scope(self):
        for phrase in (
                "Hauteur maximale de 6 m.\nSauf pour les bureaux.",
                "Pour le garage :\nHauteur maximale 6 m.",
                "Hauteur maximale de la porte : 2 m.",
                "Surface minimale de la cour : 2 m.",
                "Largeur minimale de cour : 4 m².",
                "Cour minimale 12 m² ou 15 m²",
                "Hauteur supérieure à 9 m",
                "Hauteur minimale 5 m et recul 2 m",
                "Hauteur maximale 6 m.\nHauteur maximale 8 m.",
                "الارتفاع الأقصى ١١ م إلا في هذه المنطقة"):
            with self.subTest(phrase=phrase):
                clues = catalog.prescriptions("Article 8\n"+phrase)
                self.assertTrue(clues)
                self.assertTrue(all(h["qualifier"]=="unknown" for h in clues))
        h, = catalog.prescriptions("Article 8\nHauteur maximale 6 m", 1, "ocr")
        self.assertEqual(h["qualifier"], "unknown")

    def test_do_not_turn_words_and_arithmetic_into_clauses(self):
        for text in ("Ces obligations à 30 %", "ces unités de 12 m",
                     "Coût = 12 R + 20,5", "cos 2", "cos θ. cos 2"):
            self.assertFalse(catalog.prescriptions(text))
        for text in ("C.E.S. 55 %", "CES 55 %", "COS 1,6", "C.O.S. 1,6"):
            self.assertEqual(len(catalog.prescriptions(text)), 1)

    def test_physical_page_and_section(self):
        text = "Article 8\n2.6.3.7 Section fictive\nSurface 1\u202f200 m²"
        h, = catalog.prescriptions(text, 5)
        self.assertEqual(h["value"], "1\u202f200")
        self.assertIsNone(h["nearby_article"])
        self.assertEqual(h["section_line"], 2)
        self.assertTrue(text.startswith(h["nearby_section"], h["section_offset"]))
        self.assertIn("NO_ARTICLE", h["warnings"])
        self.assertEqual(h["page"], 5)
        self.assertIsNone(catalog.prescriptions("Surface 20 m²",6)[0]["nearby_section"])

    def test_ocr_keeps_corrupt_excerpts_without_guessing_values(self):
        for phrase in ("Hauteur 2 m. 50", "Surface 120 m?", "Surface {4 m2", "Surface 2.500 m2"):
            h, = catalog.prescriptions(phrase, 4, "ocr")
            self.assertEqual((h["value"], h["unit"], h["excerpt"]), ("", "", phrase))
            self.assertIn("OCR", h["warnings"])
            self.assertTrue(set(h["warnings"]) & {"UNIT_CONFLICT","NUMBER_RISK"})

    def test_table_loses_column_boundaries(self):
        text = "Article 8\nVue directe sur cour\n5 12 3\n4 9 2\n5 12 3\nArticle 9\nHauteur maximale 11 m"
        a,b = catalog.prescriptions(text)
        self.assertIn("LOST_COLUMNS", a["warnings"])
        self.assertFalse(a["value"] or a["column"])
        self.assertEqual(a["header_line"], 2)
        self.assertEqual(b["nearby_article"], "Article 9")
        self.assertEqual(b["qualifier"], "maximum")


if __name__ == "__main__":
    report = replay(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps({"revision": catalog.REVISION, "total": len(report),
                      "passed": sum(r["passed"] for r in report),
                      "failures": [r for r in report if not r["passed"]]}))
