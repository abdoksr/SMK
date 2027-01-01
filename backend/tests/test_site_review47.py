"""Model checks are server-side, site requirements are scoped to a single review."""
import json
from copy import deepcopy
from pathlib import Path
import unittest

from shapely import Polygon, box

import level_edits
import levels
import site_review
import test_space_program


class Coordination(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.base = levels.generate(cls.text)["floors"]
        cls.balanced = level_edits.generate(cls.text,optimize=True)["floors"]

    def test_bed_trial_and_clashes(self):
        before = site_review.furniture(self.base)
        after = site_review.furniture(self.balanced)
        self.assertEqual((before["bed_side_mm"], after["bed_side_mm"]), (225,460))
        self.assertEqual(after["beds_measured"],4)
        self.assertEqual(after["closet_gap_mm"],800)
        self.assertEqual(after["swing_conflicts"],0)
        self.assertAlmostEqual(after["guest_offset_m"],1.4)
        self.assertTrue(levels.aligned(self.balanced))
        for p in self.balanced:
            for obj in p["objects"]:
                if obj["kind"] == "bed":
                    self.assertTrue(any(len(path)==5 and Polygon(path).equals(Polygon(obj["polygon"]))
                                        for path in p["geometry"]["fixtures"]))
        damaged = deepcopy(self.balanced)
        opening = next(o for o in damaged[0]["openings"] if o["swing"])
        damaged[0]["objects"].append(dict(cell=opening["a"],kind="seat",polygon=opening["swing"]))
        self.assertEqual(site_review.furniture(damaged)["swing_conflicts"],1)

    def test_vertical_candidate_excludes_solid_zones(self):
        result = site_review.services(self.balanced)
        self.assertEqual(result["unresolved"],0)
        self.assertEqual(len(result["shafts"]),1)
        self.assertEqual([r["shaft"] for r in result["rooms"]],["G1"]*3)
        opening = box(*result["shafts"][0]["box"])
        self.assertEqual(opening.area,90000)
        for floor in self.balanced:
            wet = next(c for c in floor["cells"] if c["role"]=="bath")
            self.assertTrue(Polygon(wet["polygon"]).covers(opening))
            self.assertTrue(all(Polygon(o["polygon"]).distance(opening)>=50 for o in floor["objects"]))
            self.assertTrue(all(Polygon(o["swing"]).distance(opening)>=50
                                for o in floor["openings"] if o["swing"]))
        damaged = deepcopy(self.balanced)
        wet = next(c for c in damaged[1]["cells"] if c["role"]=="bath")
        damaged[1]["objects"].append(dict(cell=wet["number"],kind="beam",polygon=wet["polygon"]))
        self.assertEqual(site_review.services(damaged)["unresolved"],3)

    def test_mirrored_service_and_plot(self):
        reversed_text = self.text.replace("Entrée au nord. Séjour au sud.","Entrée au sud. Séjour au nord.")
        floors = level_edits.generate(reversed_text,optimize=True)["floors"]
        self.assertEqual(site_review.services(floors)["unresolved"],0)
        errors, notes = site_review.assess(floors,{"street":"south","parking":1},"en")
        self.assertFalse(errors)
        self.assertIn("1 space",str(notes))
        self.assertEqual(site_review.furniture(floors)["bed_side_mm"],460)
        errors, _ = site_review.assess(floors,{"street":"north","party":["south"]},"en")
        self.assertEqual({e["id"] for e in errors},{"SITE_STREET","SITE_SOUTH"})

    def test_site_errors_before_any_drawings_or_tokens(self):
        test_space_program.Studies.setUp(self)
        url = "p/design/levels/"
        for bad in [{"party":["west","west"]},{"office":True},{"depth":-2},{"west":1.1},{"room":3}]:
            self.assertEqual(self.c.post(url+"review",json={"text":self.text,"site":bad}).status_code,422)
        site=dict(width=10600,west=1,depth=8799,north=0,party=["south"],
                  street="south",office=2,kitchen="closed",wc=1)
        response=self.c.post(url+"review",json={"text":self.text,"site":site}).json()
        self.assertFalse(response["feasible"])
        self.assertIsNone(response["token"])
        self.assertFalse(response["floors"])
        self.assertEqual({e["id"] for e in response["issues"]},
                         {"SITE_WIDTH","SITE_DEPTH","SITE_SOUTH","SITE_STREET","SITE_OFFICE","SITE_KITCHEN","SITE_WC"})

    def test_scope_and_history(self):
        test_space_program.Studies.setUp(self)
        url = "p/design/levels/"
        site=dict(width=10600,depth=11800,north=3000,south=0,east=0,west=0,street="north",
                  party=["west"],office=3,living=2,bedroom=4,dressing=1,wc=0,kitchen="open",parking=0)
        brief=dict(text=self.text,site=site,optimize=True)
        review=self.c.post(url+"review",json=brief).json()
        self.assertTrue(review["feasible"])
        self.assertNotIn("shafts",review)
        self.assertIn("eaux pluviales",str(review["checks"]))
        approved=dict(brief,token=review["token"],confirmed=True)
        for patch in (None,dict(site,width=10700)):
            self.assertEqual(self.c.post(url+"preview",json=dict(approved,site=patch)).status_code,409)
        preview=self.c.post(url+"preview",json=approved).json()
        self.assertEqual(preview["access"]["doors"],[6,6,5])
        self.assertEqual(preview["access"]["reachable"],19)
        self.assertEqual(preview["services"]["unresolved"],0)
        # Match the checked 2D furniture on both sheets, without baking the
        # presentation-only group into the underlying approved level.
        import studio_sheets
        meal=preview["scene"]["meal"]
        self.assertEqual([o["kind"] for o in meal],["dining_table"]+["dining_chair"]*6)
        self.assertTrue(all(o["cell"]==2 for o in meal))
        ground=self.balanced[0]
        self.assertFalse(any(o["kind"].startswith("dining_") for o in preview["floors"][0]["objects"]))
        for style in ("presentation","technique"):
            sheet=studio_sheets.scene(ground,"fr",style).plan
            expected=[{k:o[k] for k in ("kind","cell","polygon")} for o in sheet["objects"]
                      if o["kind"] in ("dining_table","dining_chair")]
            self.assertEqual(meal,json.loads(json.dumps(expected)))
        key=self.c.post(url+"save",json=approved).json()["id"]
        restored=self.c.get("p/design/history/"+key).json()
        self.assertEqual(restored["study"]["site"],site)
        self.assertEqual(restored["plan"]["scene"]["meal"],meal)
        for field in ("metrics","access","services"):
            self.assertEqual(restored["plan"][field],preview[field])

    def test_coordination_sheet(self):
        from io import BytesIO
        from pypdf import PdfReader
        pdf = site_review.coordination_pdf(self.balanced)
        doc = PdfReader(BytesIO(pdf))
        self.assertEqual(len(doc.pages),1)
        txt = doc.pages[0].extract_text()
        self.assertIn("19/19",txt)
        self.assertIn("X 8326",txt)
        self.assertEqual(txt.count("Extraction G1"),3)
