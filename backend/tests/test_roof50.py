"""Geometry first. Read the resulting A3 and IFC entities independently."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import unittest

from pypdf import PdfReader
from shapely import Polygon, box, union_all

import levels
import plan_sheets
from roof_sheet import roof_pdf, stair_clearance
from spatial_ifc import scene, export


class RoofStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.floors = levels.generate(text)["floors"]

    def test_slab_parapet_and_actual_outlets(self):
        before = deepcopy(self.floors)
        model = scene(self.floors)
        pieces = model["elements"]
        deck, = (p for p in pieces if p["kind"] == "roof")
        self.assertEqual((deck["index"], deck["z"], deck["height"]), (2, 8800, 200))
        self.assertEqual(Polygon(deck["polygon"]).area, 10600*8800)
        self.assertEqual(model["quantities"]["roof_m2"], 93.28)
        parapets = [p for p in pieces if p["kind"] == "parapet"]
        edge = box(0,0,10600,8800).difference(box(150,150,10450,8650))
        lower = union_all([Polygon(p["polygon"]) for p in parapets if p["z"] == 9000])
        slots = union_all([box(0,y-110,150,y+110) for y in (2200,6600)])
        self.assertTrue(edge.difference(lower).equals(slots))
        self.assertTrue(union_all([Polygon(p["polygon"]) for p in parapets]).equals(edge))
        self.assertEqual({p["height"]+p["z"] for p in parapets}, {9450})
        ifc = export(self.floors)
        self.assertEqual(ifc.count(b"=IFCROOF("), 1)
        self.assertEqual(ifc.count(b".PARAPET."), 4)
        self.assertIn(b".FLAT_ROOF.", ifc)
        self.assertEqual(before, self.floors)

    def test_stair_projection_and_roof_report(self):
        self.assertEqual(stair_clearance(self.floors), dict(vertical_mm=2800,checked_surfaces=34))
        for lang, words in (("fr", ["9,45 m","2,80 m","34 surfaces","1,5 %","HORS EXÉCUTION"]),
                            ("en", ["9.45 m","2.80 m","34 rough","1.5%","NOT FOR CONSTRUCTION"])):
            page, = PdfReader(BytesIO(roof_pdf(self.floors, lang))).pages
            self.assertAlmostEqual(float(page.mediabox.width)*25.4/72, 420, places=2)
            text = page.extract_text()
            for word in words:
                self.assertIn(word, text)

    def test_identical_doors_both_styles_all_floors(self):
        for i, floor in enumerate(self.floors):
            for style in ("presentation", "technique"):
                page, = PdfReader(BytesIO(plan_sheets.export(floor,"fr",style,"pdf"))).pages
                text = page.extract_text()
                for j in range(sum(o["kind"] == "door" for o in floor["openings"])):
                    self.assertIn(f"P{j+1:02d}",text)
                self.assertIn("Indice", text)
                self.assertIn(f"N{i}-", text)
                if style == "technique":
                    self.assertIn("10,600", text)
