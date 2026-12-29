"""Read back the actual PDF, including long reports and blocked sheets."""

import unittest

import pypdfium2 as pdfium
from reportlab.lib.pagesizes import A4
from sheet_checklist import pdf


def _view(label):
    return dict(
        label=label, kind="floor", width_m=8.5, depth_m=10, walls=13, doors=2, windows=0, dimensions=35
    )


def _pages(raw):
    texts = []
    with pdfium.PdfDocument(raw) as doc:
        for page in doc:
            try:
                for actual, expected in zip(page.get_size(), A4):
                    if abs(actual - expected) > 0.1:
                        raise AssertionError("Page size differs from A4")
                text = page.get_textpage()
                texts.append(" ".join(text.get_text_bounded().split()))
                text.close()
            finally:
                page.close()
    return texts


class TestSheetChecklist(unittest.TestCase):
    def test_review_and_manual_checks_on_separate_pages(self):
        report = dict(
            ready=True,
            scale=100,
            scale_source="dimensions",
            dimensions=245,
            views=[_view(f"Niveau {i}") for i in range(7)],
            issues=[dict(severity="warning", message="Confirmer les appuis.")],
            client="NE_PAS_REPRODUIRE",
        )
        raw = pdf(report)
        self.assertEqual(raw, pdf(report))
        first, manual = _pages(raw)
        for phrase in (
            "1/100",
            "cotes imprimées",
            "245",
            "8,50 × 10,00",
            "Niveau 6",
            "Un zéro ne prouve pas",
            "Confirmer les appuis.",
            "ni attestation",
        ):
            self.assertIn(phrase, first)
        self.assertNotIn("NE_PAS_REPRODUIRE", first + manual)
        self.assertNotIn("Contrôles manuels", first)
        for phrase in (
            "Contrôles manuels",
            "Plans et fondations",
            "Façades et baies",
            "Coupes et hauteurs",
            "Écarts et décisions",
            "Hors dépôt",
        ):
            self.assertIn(phrase, manual)

    def test_unknown_scale_and_missing_views(self):
        first, _ = _pages(
            pdf(
                dict(
                    ready=False,
                    scale=None,
                    scale_source="unknown",
                    views=[],
                    dimensions=0,
                    issues=[dict(severity="error", message="Source <b>illisible</b> & incomplète.")],
                )
            )
        )
        for phrase in (
            "Blocage",
            "Cotation en attente",
            "Échelle à déterminer",
            "Aucune vue identifiée",
            "Source <b>illisible</b> & incomplète.",
        ):
            self.assertIn(phrase, first)
        self.assertNotIn("1/", first)

    def test_pagination_keeps_all_rows_and_long_messages(self):
        pages = _pages(
            pdf(
                dict(
                    ready=True,
                    scale=50,
                    scale_source="manual",
                    dimensions=2450,
                    views=[_view(f"Repère {i:03d}") for i in range(70)],
                    issues=[dict(severity="info", message="Contrôle des coupes. " * 300 + "Dernier repère.")],
                )
            )
        )
        self.assertGreater(len(pages), 4)
        self.assertIn("saisie manuelle", pages[0])
        for page in pages[:-1]:
            if "Repère" in page:
                self.assertIn("Fenêtres", page)
        payload = " ".join(pages[:-1])
        for i in range(70):
            self.assertEqual(payload.count(f"Repère {i:03d}"), 1)
        self.assertIn("Dernier repère.", payload)
        self.assertIn("Planche finale", pages[-1])
