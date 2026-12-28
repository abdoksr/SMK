"""Rendered views must follow the accepted geometry, including opposing courtyards."""
from copy import deepcopy
from io import StringIO
from unittest import TestCase
from xml.etree import ElementTree as ET

import ezdxf
from shapely import Polygon

import building_views as views
from export_validator import _pdf_text, _stream
from stepped_levels import propose


class BuildingViews(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.designs = []
        for side, balanced in (("right", False), ("left", True)):
            study = propose(width=8, depth=10, court_width=3, court_depth=4,
                            heights=(2.56,)*3, side=side, stair_kind="l", balanced=balanced)
            cls.designs.append(study["variants"][0]["floors"])

    def test_street_projection_uses_only_visible_openings(self):
        for stack in self.designs:
            before = deepcopy(stack)
            scene = views.Building(stack)
            first = stack[0]["level"]["stairs"]["steps"][0]
            self.assertEqual(scene.x, Polygon(first["polygon"]).centroid.x)
            actual = [(a[0][0][0],a[0][1][0],a[0][0][1],a[0][2][1])
                      for view,op,a in scene.items
                      if view=="street" and op=="path" and a[1] in ("BAIES-FENETRES","BAIES-PORTES")
                      and a[0][0][1]<stack[-1]["elevation_mm"]]
            expected = []
            for p in stack[:-1]:
                z=p["elevation_mm"]
                for o in p["openings"]:
                    x,y,r,t=o["box"]
                    if y==0 and o["kind"] in ("door","window"):
                        expected.append((x,r,z+(900 if o["kind"]=="window" else 0),z+2100))
            self.assertEqual(sorted(actual),sorted(expected))
            self.assertEqual(before,stack)
        self.assertEqual(sum(views.Building(stack).x for stack in self.designs),8000)

    def test_pdf_svg_and_dxf_share_levels_units_and_voids(self):
        for stack,lang in zip(self.designs, ("fr","en")):
            _, content = _stream(views.pdf(stack,lang))
            printed = {text for text,_,_ in _pdf_text(content)}
            xml = set(ET.fromstring(views.svg(stack,lang)).itertext())
            cad = ezdxf.read(StringIO(views.dxf(stack,lang).decode("utf-8")))
            audit = cad.audit()
            self.assertFalse(audit.errors or audit.fixes)
            self.assertEqual(cad.units,4)
            model = cad.modelspace()
            tags = {o.dxf.text for o in model.query("TEXT")}
            self.assertIn("+10,480" if lang=="fr" else "+10.480", tags & xml & printed)
            values=[round(o.get_measurement()) for o in model.query("DIMENSION")]
            self.assertCountEqual(values, [10480,8000,10000,2800]+[2560,2380]*3)
            slabs = model.query('LWPOLYLINE[layer=="SMK-DALLES"]')
            # The first flight cuts a positive-width hole from every upper slab.
            base = min(x for p in slabs for x,y in p.get_points("xy"))
            stair = stack[0]["level"]["stairs"]
            first_y = min(y for x,y in stair["steps"][0]["polygon"])
            crossing = base+first_y+100
            for p in slabs:
                pts = p.get_points("xy")
                if min(y for x,y in pts)>0:
                    self.assertFalse(min(x for x,y in pts)<crossing<max(x for x,y in pts))
            self.assertEqual(len(model.query('LWPOLYLINE[layer=="SMK-REPOS"]')),3)

    def test_stale_section_cannot_be_drawn(self):
        corrupted=deepcopy(self.designs[0])
        corrupted[1]["elevation_mm"]+=5
        with self.assertRaises(ValueError):
            views.pdf(corrupted)
        corrupted=deepcopy(self.designs[1])
        corrupted[1]["level"]["stairs"]["opening_polygon"]=[]
        with self.assertRaises(ValueError):
            views.dxf(corrupted)
        self.assertFalse(views.supports([]))

    def test_shifted_street_opening_rejected(self):
        corrupted=deepcopy(self.designs[1])
        op=next(o for o in corrupted[0]["openings"] if o["kind"]=="window" and o["box"][1]==0)
        op["box"]=[value+(5 if j%2==0 else 0) for j,value in enumerate(op["box"])]
        with self.assertRaises(ValueError):
            views.svg(corrupted)

    def test_changed_slab_and_beam_crossing_only(self):
        study=deepcopy(self.designs[0])
        for p in study:
            p["level"]["stairs"]["slab_mm"]=200
        study[0]["level"]["beams"]=[
            dict(level=1,x=200,y=2000,right=1300,top=2300,drop=350),
            dict(level=1,x=2300,y=2100,right=3000,top=2500,drop=400)]
        scene=views.Building(study)
        beams=[a[0] for _,op,a in scene.items if op=="path" and a[1]=="POUTRES"]
        self.assertEqual(len(beams),1)
        self.assertEqual(Polygon(beams[0]).bounds, (2000,2210,2300,2560))
        dims=[a[1]-a[0] for _,op,a in scene.items if op=="dimension"]
        self.assertEqual(dims.count(2360),3)
