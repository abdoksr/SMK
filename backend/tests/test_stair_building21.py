"""Floor integration, locks, recovery and the real study/export API."""
from copy import deepcopy
from io import BytesIO, StringIO
import json
import unittest
from zipfile import ZipFile

import ezdxf
from fastapi import HTTPException
from shapely import box
import corner_stair as corner
import guide_service as gs
from stepped_levels import propose
from verify_building21 import study, inspect
import test_stair_service as web


class Integrated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proposal=study(False,stair_kind="l")
        cls.report,cls.plans=gs.evaluate(cls.proposal,"local",{"project_id":"p21"})
        cls.stack=cls.plans[0]

    def test_levels(self):
        self.assertEqual(3,len(self.plans))
        for stack in self.plans:
            inspect(stack)
            self.assertFalse(corner.coordinate(stack,"fr")["beams_checked"])

    def test_other_corner_and_more_flights(self):
        for floors in [3,4]:
            result=propose(width=8,depth=10,court_width=3,court_depth=4,side="left",
                           heights=(3,)*floors,storeys=floors,stair_kind="l",bedrooms=floors,
                           profile=dict(reception="modern",kitchen="open",privacy=False))
            self.assertTrue(result["feasible"],str(result)[:300])
            stack=result["variants"][0]["floors"]
            self.assertEqual(stack[0]["level"]["stairs"]["turn"],"left")
            self.assertEqual(corner.coordinate(stack,"fr")["flights"],2*floors)

    def test_invalid_elevation_opening_and_walking_line(self):
        for edit in ("elevation","opening","walk","z","exit"):
            stack=deepcopy(self.stack)
            p=stack[1]
            s=p["level"]["stairs"]
            if edit=="elevation":
                p["elevation_mm"]+=10
            elif edit=="opening":
                s["opening_polygon"]=list(box(*s["box"]).exterior.coords)
            elif edit=="walk":
                s["steps"][0]["walk"][0]=(0,0)
            elif edit=="z":
                s["steps"][9]["z"]+=5
            else:
                s["exit"][0]=(0,0)
            with self.assertRaises(ValueError):
                corner.coordinate(stack,"fr")

    def test_hall_has_to_connect_both_thresholds(self):
        p=deepcopy(self.stack[1])
        p["objects"].append(dict(kind="storage",polygon=list(box(1200,7800,4100,8100).exterior.coords)))
        self.assertFalse(corner.verify_core(p))

    def test_beams(self):
        beam=dict(level=1,x=430,y=6300,right=740,top=6500,drop=360)
        for changes in ({},dict(level=4),dict(top=17000),dict(x=1400,right=1900,drop=1300)):
            request=study(True,stair_kind="l",beams=[{**beam,**changes}])
            with self.assertRaises(HTTPException) as error:
                gs.evaluate(request,"local",{})
            self.assertEqual(error.exception.status_code,422)
        allowed=study(True,stair_kind="l",beams=[dict(beam,x=1400,right=1900,drop=500)])
        result,plans=gs.evaluate(allowed,"local",{})
        self.assertEqual(len(plans),3)
        for c in result["choices"]:
            self.assertTrue(c["coordination"]["beams_checked"])
            self.assertEqual(c["coordination"]["clearance_mm"],2500)

    def test_lock_and_unsupported_do_not_fall_back_to_u(self):
        locked=study(False,stair_kind="l",adjustments={"lock_stair":"200,5800,2300,9800"})
        report,plans=gs.evaluate(locked,"local",{})
        self.assertFalse(plans)
        self.assertFalse(report.get("token"))
        self.assertIn("verrouill",str(report))
        for params in [dict(heights=(3,3.1,3)),dict(court_depth=2),dict(start=1)]:
            test=dict(width=8,depth=10,court_width=3,court_depth=4,stair_kind="l")
            self.assertFalse(propose(**{**test,**params})["feasible"])

    def test_section_dimensions(self):
        import vertical_section
        doc=ezdxf.read(StringIO(vertical_section.dxf(self.stack,"fr").decode()))
        self.assertFalse(doc.audit().errors)
        self.assertEqual(doc.units,4)
        dims=[round(d.get_measurement(),6) for d in doc.modelspace().query("DIMENSION")]
        self.assertEqual(dims.count(3000),3)
        self.assertTrue({2680,3800,11800,2800,1000,1680}.issubset(set(dims)))


class ExchangeRoutes(unittest.TestCase):
    setUpClass=classmethod(web.SheetRoutes.setUpClass.__func__)
    url="/api/org/projects/synthetic/design/guide/"

    def test_confirmation_and_package(self):
        query=study(False,stair_kind="l").model_dump()
        token=self.client.post(self.url+"review",json=query).json()["token"]
        payload=dict(query,index=0,token=token,confirmed=True)
        for mod in [dict(stair_kind="u"),dict(confirmed=False)]:
            r=self.client.post(self.url+"building/export",json={**payload,**mod})
            self.assertEqual(r.status_code,409)
        r=self.client.post(self.url+"building/export",json=payload)
        self.assertEqual(r.status_code,200,r.content[:100])
        self.assertIn("Coupe.dxf",ZipFile(BytesIO(r.content)).namelist())
        response=self.client.post(self.url+"building/check",data={"choice":json.dumps(payload)},
                                  files={"file":("D01.zip",r.content,"application/zip")})
        self.assertEqual(response.status_code,200,response.text[:160])
        self.assertTrue(response.json()["ok"])

    def test_block_before_render(self):
        for target in ("building/export","building/check"):
            url=(self.url+target).replace("synthetic","restricted")
            self.assertEqual(self.client.post(url,json={}).status_code,403)
        self.assertEqual(self.client.post(self.url+"building/check",json={}).status_code,415)
        self.assertEqual(self.client.post(self.url+"building/check",files={"file":("fake",b"")}).status_code,422)
