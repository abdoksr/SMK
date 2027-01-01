"""Use studies must not alter the chosen plan, solids or opening references."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest import TestCase

from pypdf import PdfReader
from shapely import Polygon, box

import audit_openings
import level_edits
import plan_sheets
import site_review
import use_study56
from verify_levels35 import corpus


class UseStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        text = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.floors = level_edits.generate(text,optimize=True)["floors"]
        wc = next(t for n,_,t in corpus() if n=="separate-wc")
        cls.separate = level_edits.generate(wc,optimize=True)["floors"]

    def test_screen_lies_outside_circulation_and_leaves(self):
        plan = deepcopy(self.floors[0])
        proposal = use_study56.divider(plan)
        self.assertEqual((proposal["length_mm"],proposal["gap_mm"]),(2000,1930))
        crossing = box(*proposal["clear"])
        self.assertEqual(crossing.area,900*1100)
        for o in plan["openings"]:
            if o["swing"]:
                self.assertEqual(Polygon(o["swing"]).intersection(crossing).area,0)
        self.assertEqual(plan,self.floors[0])
        plan["objects"].append(dict(kind="cabinet",cell=2,polygon=list(crossing.exterior.coords)))
        self.assertIsNone(use_study56.divider(plan))
        self.assertIsNone(use_study56.divider(self.floors[1]))

    def test_wc_ceiling_branch_unavailable_when_blocked(self):
        floors=deepcopy(self.separate)
        result = site_review.services(floors)
        self.assertEqual(result["unresolved"],0)
        link, = result["branches"]
        self.assertEqual((link["level"],link["shaft"],link["length_mm"]),(1,"G1",1622))
        self.assertEqual(floors,self.separate)
        beam = box(8620,6200,8750,6300)
        floors[1]["objects"].append(dict(kind="beam",polygon=list(beam.exterior.coords)))
        blocked=site_review.services(floors)
        self.assertEqual(len(blocked["shafts"]),1)
        self.assertEqual(blocked["branches"],[])
        self.assertEqual(blocked["unresolved"],1)

    def test_study_pdf_preserves_complete_opening_schedule(self):
        originals=deepcopy(self.floors)
        expected=audit_openings.require(self.floors)["openings"]
        for lang in ("fr","en"):
            sheets=PdfReader(BytesIO(use_study56.pdf(self.floors,lang))).pages
            self.assertEqual(len(sheets),3)
            for i,page in enumerate(sheets):
                self.assertAlmostEqual(float(page.mediabox.width)*25.4/72,420,places=2)
                text=page.extract_text()
                for o in expected:
                    if o["level"]==i:
                        self.assertEqual(text.count(o["tag"]),1)
                if i==0:
                    self.assertIn("1930 mm",text)
        # On the reference plan every local tag fits, in both editions.
        plans=PdfReader(BytesIO(plan_sheets.dossier(self.floors,"fr"))).pages
        self.assertEqual(len(plans),6)
        for i,page in enumerate(plans):
            text=page.extract_text()
            for o in expected:
                if o["level"]==i%3:
                    self.assertEqual(text.count(o["tag"].split("-")[-1]),1)
        self.assertEqual(self.floors,originals)
