"""DXF release checks against an unmodified synthetic P21 level."""
from copy import deepcopy
from io import StringIO
from unittest import TestCase

import ezdxf
from ezdxf.lldxf.const import VSF_LOCK_ZOOM
from shapely import Polygon

import guide_files
import studio_cad
from building_readback import signature
from stepped_levels import propose
from studio_sheets import scene


class StudioCAD(TestCase):
    @classmethod
    def setUpClass(cls):
        study = propose(width=8,depth=10,court_width=3,court_depth=4,side="right",
                        stair_kind="l",bedrooms=3,
                        profile=dict(reception="modern",kitchen="open",privacy=False))
        cls.plan = study["variants"][0]["floors"][0]
        cls.previous = deepcopy(cls.plan)
        cls.original = guide_files.dxf(cls.plan)
        cls.files = {}
        for style in ("presentation","technique"):
            d = scene(cls.plan,"fr",style)
            data = studio_cad.dxf(cls.plan,"fr",style,drawing=d,source=cls.original)
            cls.files[style] = (d, data, ezdxf.read(StringIO(data.decode())))

    def test_reference_model_mm_xdata_and_locked_paper_scale(self):
        self.assertEqual(self.plan,self.previous)
        for d,data,doc in self.files.values():
            self.assertEqual(signature(self.original),signature(data))
            self.assertEqual(doc.units,4)
            self.assertFalse(doc.audit().errors)
            sheet = doc.layouts.get("SMK-A3")
            self.assertEqual((sheet.dxf.paper_width,sheet.dxf.paper_height),(420,297))
            vp, = (v for v in sheet.query("VIEWPORT") if v.dxf.id!=1)
            self.assertTrue(vp.dxf.flags & VSF_LOCK_ZOOM)
            self.assertAlmostEqual(vp.get_scale(),1/d.scale)
            rooms = doc.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]')
            for room,c in zip(rooms,self.plan["cells"],strict=True):
                self.assertTrue(room.closed)
                self.assertEqual(room.get_xdata("SMK")[0].value,c["name"])
                self.assertTrue(Polygon(room.get_points("xy")).equals(Polygon(c["polygon"])))

    def test_native_witnesses_and_strokes_never_cross_plan(self):
        for style,(d,_,doc) in self.files.items():
            technical = style=="technique"
            name = "SMK-COTES" if technical else "SMK-P22-ENVELOPPE"
            self.assertEqual(doc.layers.get("SMK-COTES").is_off(),not technical)
            dims = doc.modelspace().query(f'DIMENSION[layer=="{name}"]')
            self.assertEqual(len(dims),len(d.visible_dims))
            if technical:
                self.assertEqual(len(dims),len(self.plan["dimensions"]))
            else:
                self.assertLess(len(dims),len(self.plan["dimensions"]))
            for dim,i in zip(dims,sorted(d.visible_dims),strict=True):
                v,a,b,_,ref = self.plan["dimensions"][i]
                self.assertAlmostEqual(dim.get_measurement(),b-a)
                self.assertEqual(dim.dxf.text,"<>")
                self.assertEqual(tuple(dim.dxf.defpoint2)[:2],(ref,a) if v else (a,ref))
                self.assertEqual(tuple(dim.dxf.defpoint3)[:2],(ref,b) if v else (b,ref))
                for e in dim.virtual_entities():
                    if e.dxftype()=="LINE":
                        pts = [p[0 if v else 1] for p in (e.dxf.start,e.dxf.end)]
                        self.assertTrue(max(pts)<0 or min(pts)>(d.w if v else d.h))

    def test_visible_layers_and_annotated_stairs(self):
        for style,(d,_,doc) in self.files.items():
            model = doc.modelspace()
            for suffix in ("MOBILIER-DETAIL","SANITAIRES-DETAIL","ESCALIER","COUPE-ESCALIER",
                           "MURS","CLOISONS","PORTES","FENETRES","ANNOTATIONS"):
                layer = doc.layers.get("SMK-P22-"+suffix)
                self.assertFalse(layer.is_off())
                self.assertTrue(layer.dxf.plot)
            self.assertEqual("SMK-P22-SOLS" in doc.layers,style=="presentation")
            labels = model.query('TEXT[layer=="SMK-P22-ANNOTATIONS"]')
            self.assertTrue(any(e.dxf.text=="MONTÉE" and e.dxf.rotation==90 for e in labels))
            self.assertEqual(sum(e.dxf.text.isdigit() for e in labels),
                             self.plan["level"]["stairs"]["risers"])
            self.assertTrue(doc.layers.get("SMK-TEXTES").is_off())
            self.assertGreater(len(model.query('HATCH[layer=="SMK-P22-MURS"]')),0)

    def test_visible_wall_drift_rejected_even_if_reference_preserved(self):
        d = deepcopy(self.files["technique"][0])
        for points,suffix,*_ in d.paths:
            if suffix=="MURS":
                x,y = points[0]
                points[0] = (x+25,y+25)
                break
        with self.assertRaises(ValueError):
            studio_cad.dxf(self.plan,"fr","technique",drawing=d,source=self.original)
