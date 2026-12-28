"""P16. Every input is synthetic. No accounts or external requests."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import unittest
from unittest.mock import patch

from reportlab.pdfgen.canvas import Canvas

import regulation_catalog as catalog
import regulation_reader as reader
from regulation_checks import assess, _coverage
from stepped_levels import propose


def sample_pdf():
    out = BytesIO()
    pdf = Canvas(out)
    for i in range(1, 9):
        if i != 4:
            pdf.drawString(55, 690, "Article %s" % i)
            pdf.drawString(55, 655, "Zone B | Recul 2,50 m | Emprise 65 %")
        pdf.showPage()
    pdf.save()
    return out.getvalue()


def check(report, code, index=0):
    return next(item for item in report["checks"]
                if item["code"] == code and item.get("variant") == index)


class PageRange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = sample_pdf()

    def test_progressive_cursor_across_scan_to_eof(self):
        with patch.object(reader, "read", reader._batch), patch.object(reader, "_scan", return_value=(
                "المادة ٤\nالمنطقة ٣ | التراجع ٢٫٥ م | ٧٥٪", None)):
            batches = list(catalog.progressive(self.source, start=3, count=7))
        self.assertEqual([b["next"] for b in batches], [5, 8, None])
        self.assertEqual({b["fingerprint"] for b in batches}, {sha256(self.source).hexdigest()})
        pages = [p for b in batches for p in b["pages"]]
        self.assertEqual([p["page"] for p in pages], list(range(3,9)))
        self.assertEqual(pages[1]["source"], "ocr")
        for page in pages:
            hint = page["rows"][0]
            self.assertFalse(hint["verified"])
            self.assertTrue(page["text"].startswith(hint["excerpt"], hint["offset"]))
            self.assertEqual(hint["line"], 2)
            self.assertEqual(len(hint["cells"]), 3)
            for s in page["signals"]:
                self.assertTrue(page["text"].startswith(s["reference"], s["offset"]))
        self.assertEqual(pages[1]["rows"][0]["nearby_article"], "المادة ٤")
        self.assertEqual(pages[2]["rows"][0]["nearby_article"], "Article 5")

    def test_limits_do_not_produce_partial_or_infinite_retries(self):
        for first, count in ((False,2), (0,3), (1,13), (1,0), (2,2.25), (True,False)):
            with self.assertRaises(ValueError):
                list(catalog.progressive(self.source, first, count))
        with patch("regulation_catalog.inspect_pdf", return_value={
                "total": 8, "pages":[{"page": 1}], "next": 1}):
            with self.assertRaises(ValueError):
                list(catalog.progressive(self.source, 1, 8))

    def test_unreadable_page_is_visible_and_does_not_lend_an_article(self):
        with patch.object(reader, "read", reader._batch), patch.object(reader, "_scan", return_value=("", "OCR_TIMEOUT")):
            batches = list(catalog.progressive(self.source,3,3,"fra"))
        pages = [p for b in batches for p in b["pages"]]
        self.assertEqual([p["page"] for p in pages], [3,4,5])
        self.assertEqual(pages[1]['reason'], "OCR_TIMEOUT")
        self.assertEqual(pages[1]['rows'], [])
        self.assertEqual(pages[1]['signals'], [])
        self.assertEqual(pages[2]['rows'][0]['nearby_article'], 'Article 5')

    def test_hint_limits_ambiguous_columns_and_ocr_units(self):
        text = "Recul 1,8 m façade\nLa note du 02/12/2000.\n"+"A | 3 | 80 %\n"*80
        rows = catalog.row_hints(text)
        self.assertEqual(rows[0]['kind'], 'clause')
        self.assertEqual(len(rows[0]['cells']),1)
        self.assertIsNone(rows[0]['nearby_article'])
        self.assertEqual(len(rows), 40)
        self.assertEqual(rows[1]['line'],3)
        self.assertEqual([m['reference'] for m in catalog.signals("٢٫٥ م ٧٥٪")], ["٢٫٥ م","٧٥٪"])


LOT = dict(city="Marrakech", zone="Z", phase="A", lot="42", reference="Essai p. 4",
           usage="R+2", confirmed=True)


class GeometricReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.homes = [v["floors"] for v in propose(width=8, depth=10, court_width=3,
                     court_depth=4, side="right", bedrooms=2)["variants"]]

    def test_coverage_threshold_without_rounding(self):
        self.assertEqual(len(self.homes), 3)
        for pct,expected in [(85,False), (84.999,True), (85.001,False)]:
            report = assess(dict(LOT,max_coverage_pct=pct),{},self.homes,None,None)
            for i in range(3):
                result = check(report,"coverage",i)
                self.assertIn("68 m² / 80 m² = 85 %",result["detail"])
                self.assertEqual(result["blocking"],expected)
                self.assertEqual(result["source"],LOT["reference"])

    def test_reviewed_setbacks_are_measured_from_the_street(self):
        limits = dict(front_setback=.001,left_setback=1,back_setback=2,right_setback=3)
        report = assess(dict(LOT,measurements=limits),{},self.homes,None,None)
        for key in limits:
            self.assertTrue(check(report,key)["blocking"])
        shape = _coverage(dict(width=8,depth=10,court_mm=None, openings=[],
                              geometry=dict(walls=[],partitions=[]),
                              cells=[dict(polygon=[(1000,500),(1000,8000),(5000,8000),(5000,500)])]))
        self.assertEqual([shape[k] for k in limits], [500,1000,2000,3000])

    def test_coverage_never_uses_unreviewed_numbers(self):
        for patch in (dict(confirmed=False),dict(reference=''),dict(max_coverage_pct=False),
                      dict(max_coverage_pct=150), dict(max_coverage_pct=float("nan"))):
            c = dict(LOT,max_coverage_pct=1,measurements={"front_setback":1})
            c.update(patch)
            report = assess(c,{},self.homes,None,None)
            self.assertFalse(report["blocking"])
            self.assertFalse(any(item["code"] in ("coverage","front_setback") for item in report["checks"]))

    def test_broken_or_misplaced_void_is_not_a_measurement(self):
        for condition in ('missing','duplicate','misplaced'):
            stack = deepcopy(self.homes[0])
            if condition == 'missing':
                stack[0]['geometry']['walls'] = []
            elif condition == 'duplicate':
                stack[0]['cells'].append(stack[0]['cells'][0])
            else:
                stack[0]['court_mm']=[2000,2000,4000,4000]
            report = assess(dict(LOT,max_coverage_pct=90),{},[stack],None,None)
            self.assertTrue(check(report,'footprint')['blocking'])

    def test_r3_uses_five_plates_and_an_interior_court(self):
        # Minimal synthetic section to exercise the comparison in isolation.
        floors = [dict(width=10,depth=12,height_mm=3000,elevation_mm=i*3000,
                       court_mm=(1000,3000,4000,7000),cells=[]) for i in range(5)]
        c = dict(LOT,usage="R+3",measurements={"max_height":14.99,"court_width":3,"court_depth":4})
        report = assess(c,{},[floors],None,None)
        self.assertEqual(check(report,'court')['status'],'checked')
        self.assertTrue(check(report,'height')['blocking'])
        self.assertTrue(check(assess(LOT,{},[floors],None,None),'usage')['blocking'])

    def test_evidence_gates_trace_token_in_both_modes(self):
        import secrets
        import guide_service as gs
        secret = secrets.token_hex()
        for balanced in (True,False):
            payload = dict(text='Maison marocaine R+2 à Marrakech, terrain 8 × 10 m, façade sur rue de 8 m, '
                                'cour 3 × 4 m au fond à droite, séjour moderne, entrée protégée, cuisine fermée, 2 chambres.',
                           answers=[dict(key='use',value='home'),dict(key='section',value='yes')],balanced=balanced)
            for patch, expected in [(dict(max_coverage_pct=85), None), (dict(max_coverage_pct=84.999), 'coverage'),
                                    (dict(confirmed=False, max_coverage_pct=84.999), None),
                                    (dict(measurements={'front_setback':.001}), 'front_setback')]:
                review = gs.Review(**payload,territory=dict(LOT,**patch))
                result, plans = gs.evaluate(review,secret,{'project':'test'})
                if expected:
                    self.assertTrue(check(result['regulation'],expected)['blocking'])
                    self.assertFalse(plans or result['token'] or result['ready'])
                else:
                    self.assertTrue(result['token'])
                    self.assertEqual(len(plans),3)
