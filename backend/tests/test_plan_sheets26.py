"""Read back the two plates of the regular R+2 in both languages."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from pypdf import PdfReader
from shapely import Polygon, box

from brief_interpreter import analyse
from dining import dining_valid
from levels import generate
from plan_sheets import previews, dossier, export
from studio_plan import generate as studio
from studio_sheets import scene, STYLES


def brief(name):
    return Path(__file__).with_name(name+".txt").read_text(encoding="utf-8")


class PlateChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.floors = generate(brief("levels2"))["floors"]

    def test_styled_overlays_leave_approved_model_intact(self):
        original = deepcopy(self.floors)
        for plan in self.floors:
            colour, technical = [scene(plan, "fr", style) for style in STYLES]
            self.assertEqual((colour.ox, colour.oy), (technical.ox, technical.oy))
            self.assertEqual(len(colour.visible_dims), 2)
            self.assertEqual(len(technical.visible_dims), len(plan["dimensions"]))
            for drawing in (colour, technical):
                self.assertEqual(drawing.scale, 50)
                self.assertFalse(drawing.callouts)
                self.assertEqual(drawing.plan["geometry"], plan["geometry"])
                self.assertEqual(drawing.plan["openings"], plan["openings"])
                for key, layer in (("partitions","CLOISONS"),("walls","MURS")):
                    outlines = [points for points,name,*_ in drawing.paths if name == layer]
                    self.assertEqual(outlines,plan["geometry"][key])
                for x,y,_,_,w,h,_ in drawing.labels:
                    label = box(x-w/2, y-h/2, x+w/2, y+h/2)
                    self.assertTrue(any(room.covers(label) for _,room in drawing.rooms))
                    self.assertTrue(all(label.disjoint(Polygon(obj["polygon"])) for obj in drawing.plan["objects"]))
                for (v,a,b,axis,ref), source in zip(drawing.dims,plan["dimensions"],strict=True):
                    self.assertEqual((v,a,b,ref),(*source[:3],source[4]))
                    self.assertFalse(0 <= axis <= (drawing.w if v else drawing.h))
                if plan["level"]["index"] == 0:
                    self.assertTrue(dining_valid(drawing.plan))
        self.assertEqual(original,self.floors)

    def test_bilingual_print_preview_and_booklet_order(self):
        for lang, floors, expected in [
                ("fr",self.floors,("PLAN MEUBLÉ","PLAN COTÉ")),
                ("en",generate(brief("levels2_en"),"en")["floors"],("FURNISHED PLAN","DIMENSIONED PLAN"))]:
            pages = PdfReader(BytesIO(dossier(floors,lang))).pages
            self.assertEqual(len(pages),6)
            for idx, plan in enumerate(floors):
                views = previews(plan, lang)
                for j,style in enumerate(STYLES):
                    xml = ET.fromstring(views[style])
                    words = set(xml.itertext())
                    page = pages[3*j+idx]
                    self.assertAlmostEqual(float(page.mediabox.width)*25.4/72,420,places=2)
                    self.assertAlmostEqual(float(page.mediabox.height)*25.4/72,297,places=2)
                    text = page.extract_text()
                    number = f"{plan['usable_area']:.2f}"
                    for item in (expected[j],"1/50",(number.replace(".",",") if lang=="fr" else number)+" m²"):
                        self.assertIn(item,words)
                        self.assertIn(item,text)
                    self.assertTrue(set(map(str,range(1,19))) <= words)
                    self.assertNotIn("<script",views[style])

    def test_rejects_reordered_floors_and_unknown_studio_geometry(self):
        with self.assertRaises(ValueError):
            dossier(self.floors[::-1],"fr")
        source = analyse(brief("studio"))
        plan = studio(source["rooms"],source["envelope"])
        self.assertIsNotNone(previews(plan,"fr"))
        plan["geometry"]["doors"].pop()
        self.assertIsNone(previews(plan,"fr"))
        with self.assertRaises(ValueError):
            export(plan,"fr","technique","pdf")
