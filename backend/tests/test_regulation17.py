"""Offline, synthetic control cases. No legal limits or client documents."""
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

import regulation_catalog as cat


# Single explicit readings. Each predicate requires field, number, unit,
# exact evidence, physical page and a non-confirmed status.
CASES = [
    ("Hauteur maximale 11,40 m", "height","11,40","m"),
    ("Recul rue de 2,5 m", "setback","2,5","m"),
    ("C.E.S. 65 %", "coverage","65","%"),
    ("Cour 3 × 4 m", "court","3 × 4","m"),
    ("C.O.S. = 1,6", "cos","1,6",""),
    ("Emprise de la voie 12 mètres", "street","12","mètres"),
    ("Superficie minimale 92 m²", "area","92","m²"),
    ("Niveaux autorisés R + 2","levels","R + 2",""),
    ("الـتـراجُع ٣ أمتار","setback","٣","أمتار"),
    ("الارتفاع ١١٫٥ م","height","١١٫٥","م"),
    ("العُلو ١٤ مترا","height","١٤","مترا"),
    ("المساحة ٧٥ م²","area","٧٥","م²"),
    ("نسبة التغطية ٦٥٪","coverage","٦٥","٪"),
    ("الفناء ٤ × ٥ م","court","٤ × ٥","م"),
    ("عرض الطريق ٨ م","street","٨","م"),
    ("البروز ٨٠ سم","projection","٨٠","سم"),
]


class Clues(TestCase):
    def test_explicit_values(self):
        for phrase, field, value, unit in CASES:
            with self.subTest(phrase=phrase):
                text="  Article 10\n "+phrase
                row,=cat.prescriptions(text,7)
                self.assertEqual((row["field"],row["value"],row["unit"]),(field,value,unit))
                self.assertEqual((row["page"],row["line"],row["nearby_article"]),(7,2,"Article 10"))
                self.assertTrue(text.startswith(row["excerpt"], row["offset"]))
                self.assertEqual(row["excerpt"],phrase)
                self.assertFalse(row["verified"])

    def test_independent_inline_clauses(self):
        hints=cat.prescriptions("Article 6\nHauteur 8 m et recul 3 m")
        self.assertEqual([(h["field"],h["value"]) for h in hints],[("height","8"),("setback","3")])

    def test_uncertain_locations_and_ranges_keep_all_values(self):
        for text,warning in [
            ("Hauteur 11 m ou 13 m", "UNALIGNED"),
            ("Hauteur et recul 3 m", "UNALIGNED"),
            ("Zone | Hauteur (m) | Recul (m)\nB | 8", "UNALIGNED"),
            ("Zone | Hauteur (m) | Recul (m)\nB || 4", "UNALIGNED"),
            ("Zone | Hauteur (m) | Recul (m)\nB  7  3", "UNALIGNED"),
            ("Zone | Hauteur (m) | Recul (m)\nB 7 m 3 m", "UNALIGNED"),
            ("Zone | Hauteur (m)\nB | 7 %", "UNIT_CONFLICT"),
            ("Zone | Hauteur\nB | 7", "NO_UNIT"),
            ("Hauteur 8 m sauf dérogation", "CONDITIONAL"),
            ("الارتفاع ٣ م حسب المنطقة", "CONDITIONAL"),
            ("Recul 3 à 5 m", "CONDITIONAL"),
            ("R+2 ou R+3", "MULTIPLE"),
            ("Recul rue 3 m\nRecul fond 4 m", "MULTIPLE"),
        ]:
            with self.subTest(text=text):
                hints=cat.prescriptions("Article 1\n"+text)
                self.assertTrue(hints)
                for h in hints:
                    self.assertIn(warning,h["warnings"])
                    self.assertTrue(h["ambiguous"])
                    self.assertFalse(h["verified"])
                    if warning=="UNALIGNED":
                        self.assertFalse(h["value"])
        self.assertEqual(cat.prescriptions("Recul 3 à 5 m")[0]["value"],"3 à 5")

    def test_english_or_french_punctuation_and_arabic_columns(self):
        for text in (
            "Zone | Hauteur (m) | Recul (m)\nB | 9 | 3",
            "Zone  Hauteur (m)  Recul (m)\nB  9  3",
            "المنطقة؛ الارتفاع (م)؛ التراجع (م)\nب؛ 9؛ 3",
        ):
            text="المادة ٤\n"+text
            hints=cat.prescriptions(text,41,"ocr")
            self.assertEqual([(h["field"],h["value"],h["column"]) for h in hints],
                             [("height","9",2),("setback","3",3)])
            for h in hints:
                self.assertEqual(h["nearby_article"],"المادة ٤")
                self.assertEqual(h["header"],text.splitlines()[1])
                self.assertEqual(h["header_line"],2)
                self.assertTrue(text.startswith(h["excerpt"],h["offset"]))
                self.assertEqual(set(h["warnings"]),{"TABLE","HEADER_UNIT","OCR"})
                self.assertFalse(h["verified"])

    def test_wrapped_scope_and_no_cross_page_guess(self):
        text = "Article 12\n  Hauteur maximale\n   fixée à 10,5 m.\nSection 2\nRecul 5 m"
        a,b=cat.prescriptions(text)
        self.assertTrue(text.startswith(a["excerpt"],a["offset"]))
        self.assertIn("WRAPPED",a["warnings"])
        self.assertEqual(a["line"],2)
        self.assertEqual(a["nearby_article"],"Article 12")
        self.assertIsNone(b["nearby_article"])
        self.assertEqual(cat.prescriptions("3 m sur rue"),[])
        self.assertEqual(cat.prescriptions("Article 10\nHauteur.\n12 m"),[])

    def test_directory_not_a_threshold(self):
        text = ("Liste des communes\nRégion | Préfecture ou Province Commune\n"
                "Région X | Province de Alpha Exemple\nVille test\nPréfecture de Bravo Bravo")
        rows = cat.row_hints(text)
        self.assertEqual([h["line"] for h in rows],[3,5])
        self.assertTrue(all(h["kind"]=="directory" and h["ambiguous"] and
                            not h["verified"] and text.startswith(h["excerpt"],h["offset"]) for h in rows))
        self.assertEqual(cat.prescriptions(text),[])
        self.assertFalse(cat.row_hints("Une province de X et une commune."))
        self.assertEqual(cat.prescriptions("Recul du 02/12/2000. Loi 12-90."),[])
        self.assertEqual(cat.prescriptions("Au cours de l’année 2025, 120 m de voie."),[])

    def test_bounded_suggestions_and_no_preconfirmed_values(self):
        rows=cat.prescriptions("Article 7\n"+"Zone 1 | Recul 4 m | Recul 3 m\n"*300)
        self.assertEqual(len(rows),40)
        self.assertTrue(all(not r["verified"] for r in rows))


class Progress(TestCase):
    def test_three_hundred_pages_include_unreadable_and_resume(self):
        data=b"%PDF-synthetic"
        def fake(_data,start,count,lang):
            self.assertLessEqual(count,3)
            actual=1 if start%11==0 else min(304-start,count)
            pages=[dict(page=i,text="Article 1\nCour 4 × 3 m",source="text")
                   if i!=25 else dict(page=25,text="",reason="NO_TEXT",source="unreadable")
                   for i in range(start,start+actual)]
            return dict(total=303,next=start+actual if start+actual<=303 else None,pages=pages)
        with patch.object(cat.regulation_reader,"read",side_effect=fake):
            batch=next(cat.document_slices(data))
            rest=cat.document_slices(data,batch["next"],fingerprint=batch["fingerprint"])
            numbers=[p["page"] for p in batch["pages"]]
            for b in rest:
                for p in b["pages"]:
                    numbers.append(p["page"])
                    self.assertEqual(bool(p["prescriptions"]),p["page"]!=25)
            self.assertEqual(numbers,list(range(1,304)))
            with self.assertRaises(ValueError):
                next(cat.document_slices(data,20,fingerprint=sha256(b"changed").hexdigest()))
            with self.assertRaises(ValueError):
                next(cat.document_slices(data,20,19))
