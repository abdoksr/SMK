"""Synthetic pages only. No urban-planning limits are assumed by the parser."""

import unittest

from regulation_tables import page_cautions, parse_tables

FR = (
    "Article 8\r\n"
    " Zone | Hauteur maximale (m) | Emprise maximale (%) | Surface minimale de cour (m²) \r\n"
    " Z-test | 12,5 | 85 | 12 \r\n"
    "B2 | 14 | 80 | 15"
)
AR = (
    "المادة ٨\n"
    "المنطقة | الارتفاع الأقصى (م) | نسبة التغطية القصوى (٪) | مساحة الفناء الدنيا (م²)\n"
    "أ١ | ١٢٫٥ | ٨٥ | ١٢\n"
    "ب٢ | ١٤ | ٨٠ | ١٥"
)


class Grid(unittest.TestCase):
    def test_two_zones_with_exact_sources(self):
        for page, zones in [(FR, ("Z-test", "B2")), (AR, ("أ١", "ب٢"))]:
            cells = parse_tables(page)
            self.assertEqual(len(cells), 6)
            self.assertEqual([c["value"] for c in cells], ["12.5", "85", "12", "14", "80", "15"])
            self.assertEqual([c["target"] for c in cells], ["height", "coverage", "court_area"] * 2)
            self.assertEqual([c["unit"] for c in cells], ["m", "%", "m²"] * 2)
            for i, cell in enumerate(cells):
                self.assertEqual(cell["header_line"], 2)
                self.assertEqual(cell["header"], page.splitlines()[1])
                self.assertEqual(cell["line"], 3 + i // 3)
                self.assertEqual(cell["column"], 2 + i % 3)
                self.assertEqual(cell["excerpt"], page.splitlines()[2 + i // 3])
                self.assertEqual(cell["zone"], zones[i // 3])
                self.assertEqual(cell["warnings"], [])

    def test_order_and_repeated_units(self):
        page = (
            "Article 4\n"
            "| Petit côté minimal de la cour (m) | CES max. (%) | Zone | Hauteur totale maximale (m) |\n"
            "| 2,375 m | 78 % | A7 | 11.25 m |\n"
            "| 2,4 m | 80% | B | 12 |"
        )
        cells = parse_tables(page)
        self.assertEqual([c["value"] for c in cells], ["2.375", "78", "11.25", "2.4", "80", "12"])
        self.assertEqual([c["target"] for c in cells], ["court_span", "coverage", "height"] * 2)
        self.assertEqual([c["column"] for c in cells], [1, 2, 4] * 2)
        self.assertFalse(any(c["warnings"] for c in cells))

    def test_explicit_structure_only(self):
        for sep in ["|", "│", ";", "؛", "\t"]:
            self.assertEqual(len(parse_tables(FR.replace("|", sep))), 6)
        for sep in [" ", "  ", "   ", "\n"]:
            self.assertEqual(parse_tables(FR.replace("|", sep)), [])

    def test_literal_separators_survive_native_pdf(self):
        from regulation_reader import read
        from verify_local18 import local_pdf

        page, = read(local_pdf(FR.splitlines()))["pages"]
        self.assertEqual(page["source"], "text")
        self.assertEqual(parse_tables(page["text"], source=page["source"]), parse_tables(FR))

    def test_title_order(self):
        text = FR.replace("Hauteur maximale", "Hauteur maximale totale").replace(
            "Emprise maximale", "Emprise maximale au sol")
        self.assertEqual([c["value"] for c in parse_tables(text)], ["12.5", "85", "12", "14", "80", "15"])

    def test_no_ocr_and_no_stitching(self):
        for source in ["ocr", "unreadable", "unknown", None]:
            self.assertEqual(parse_tables(FR, source=source), [])
        self.assertEqual(parse_tables(FR.splitlines()[1]), [])
        self.assertEqual(parse_tables("\n".join(FR.splitlines()[2:])), [])
        self.assertEqual(parse_tables(FR + "\n" + FR), [])

    def test_never_drop_or_shift_a_damaged_row(self):
        for tail in [
            "B2 | 14 | | 15", "B2 | 14 | 80", "B2 | 14 | 80 |", "B2 | 14 | 80 | 15 |",
            "B2 | 14 | 80 | 15 | 20", "B2 | 14 | 80 ; 15", "B2 ; 14 ; 80 ; 15", "B2  14   80   15",
            "B2 | 14\n| 80 | 15", "\nB2 | 14 | 80 | 15", "B2 | 14 | 80 | 15*",
            "Z-TEST | 14 | 80 | 15", "| 14 | 80 | 15", "B2/C3 | 14 | 80 | 15",
        ]:
            with self.subTest(tail=tail):
                self.assertFalse(parse_tables(FR.rsplit("\n", 1)[0] + "\n" + tail))

    def test_decline_unresolved_amounts_and_units(self):
        for value in [
            "14 cm", "14 m²", "14.000", "14?5", "1 4", "1-4", "14,00.0", "-14", "0", "١4", "1e4",
            "14 ou 16", "≤ 14", "14~", "14,4321", "14 / 20", "14,5*", "14\u202e", "14 %", "14 m 50",
        ]:
            self.assertFalse(parse_tables(FR.replace("14", value)), value)
        self.assertFalse(parse_tables(FR.replace("80", "101")))
        self.assertFalse(parse_tables(FR.replace("85", "85 m")))
        self.assertFalse(parse_tables(FR.replace("15", "15 m")))

    def test_decline_unqualified_ambiguous_or_duplicate_titles(self):
        for title in [
            "Hauteur", "Hauteur (m)", "Hauteur maximale", "Hauteur minimale (m)", "Hauteur maximale (cm)",
            "Hauteur maximale (m²)", "Hauteur maximale de façade (m)", "Hauteur maxm", "Zone",
            "COS max (%)", "ces max (%)", "Emprise au sol maximale (%)", "Superficie maximale de cour (m²)",
        ]:
            self.assertFalse(parse_tables(FR.replace("Hauteur maximale (m)", title)), title)

    def test_no_silent_truncation(self):
        body = "\n".join(f"Z{i} | 11 | 70 | 9" for i in range(14))
        self.assertFalse(parse_tables("\n".join(FR.splitlines()[:2]) + "\n" + body))

    def test_remote_exceptions_and_footnotes(self):
        for caveat in [
            "Article abrogé", "Disposition annulée.", "تلغى المقتضيات السابقة", "Sous réserve de l’article 9.", "Sauf pour les parcelles en angle.", "DÉROGATION.",
            "Les lots en angle font exception.", "En cas de surélévation.", "Cf. art. 5.", "Voir annexe.",
            "Selon les dispositions locales.", "Ces limites renvoient au plan.", "(2)", "¹", "Excep-\ntion",
            "Selon\nla zone.", "À condition de ne pas dépasser le seuil.", "La décision figure à l'article 4.",
            "باستثناء البقع الركنية", "إِلَّا فِي حَالَة تَجْدِيدٍ", "مع مراعاة", "وفقا للمادة ٢",
            "راجـع الملحق", "كما هو مذكور في المادة ٣", "غير أن هذا استثناء", "وإذا كان الموقع", "دون موافقة",
        ]:
            with self.subTest(caveat=caveat):
                for page in [FR, AR]:
                    text = page + "\n" * 12 + caveat
                    self.assertTrue(page_cautions(text))
                    self.assertFalse(any(not c["warnings"] for c in parse_tables(text)))
                self.assertTrue(page_cautions("Article 1\nHauteur maximale 10 m.\n" + caveat))

    def test_preamble_and_teaching_instructions_do_not_erase_warnings(self):
        exercise = (
            "Note : NR-227\nDonnées pour illustrer le calcul.\nArticle 1\n"
            "Hauteur maximale 11 m.\nInstructions\nPour comparer, revenez à la page de départ."
        )
        self.assertFalse(page_cautions(exercise))
        for restriction in [
            "Note : règle différente", "Sous réserve de modification", "Pour les lots en pente",
            "Pour tester une zone de 12 m", "Pour comparer, voir l’article 7", "Pour cet exemple uniquement",
            "Article 3\nPour tester les résultats", "Note : NR-228", "على أن تطبق هذه الشروط فقط",
        ]:
            self.assertTrue(page_cautions(exercise + "\n" + restriction), restriction)
        for title in [
            "Note : dispositions spéciales", "Note : voir 7", "Note : B5 sous réserve de la pente",
            "Exceptions", "Pour les parcelles d’angle", "Annexe", "Non applicable", "Dérogations",
        ]:
            self.assertTrue(page_cautions(title + "\n" + exercise), title)

    def test_ordinary_article_and_area_are_not_footnotes(self):
        for page in [FR, AR, "Commune : Marrakech\nZone : A\nArticle 8\nCour minimale 12 m².",
                     "المادة ٨\nمساحة الفناء الدنيا ١٢ م²", "Note de renseignements\nArticle 2"]:
            self.assertFalse(page_cautions(page))


if __name__ == "__main__":
    unittest.main()
