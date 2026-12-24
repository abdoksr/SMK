"""Exercise approval, scope, per-floor exports, unsupported files and tampering."""
from copy import deepcopy
from unittest import TestCase

import test_space_program
from test_plan_revision import brief
from test_levels import brief as stack_text
import levels
import spatial_ifc


class Exchange(TestCase):
    def setUp(self):
        test_space_program.Studies.setUp(self)

    def test_no_geometry_before_confirmation_and_no_cross_project_replay(self):
        path = "p/design/levels/"
        request = dict(text=stack_text("levels1"))
        report = self.c.post(path+"review", json=request).json()
        self.assertTrue(report["feasible"])
        self.assertTrue(all("geometry" not in floor and "level" not in floor for floor in report["floors"]))
        self.assertTrue(all("polygon" not in c for f in report["floors"] for c in f["cells"]))
        approved = dict(request, token=report["token"], confirmed=True)
        for url, kw in (("preview",{}),("export/dxf",{"index":0}),("export/ifc",{"index":1})):
            body = dict(approved, **kw)
            for edit,fail in ((dict(confirmed=False),422), (dict(token="0"*64),409),
                              (dict(lang="en"),409),(dict(geometry={}),422)):
                self.assertEqual(self.c.post(path+url, json=dict(body,**edit)).status_code,fail)
            self.assertEqual(self.c.post("second/design/levels/"+url,json=body).status_code,409)
            self.assertEqual(self.c.post("private/design/levels/"+url,json=body).status_code,404)
        self.assertEqual(self.c.post(path+"export/pdf",json=dict(approved,index=2)).status_code,422)
        self.assertEqual(self.c.post(path+"export/png",json=dict(approved,index=True)).status_code,422)
        self.assertEqual(self.c.get("p/design/history").json()["items"],[])

    def test_incomplete_does_not_draw(self):
        review = self.c.post("p/design/levels/review",json={"text":"Maison R+2 avec un séjour."}).json()
        self.assertFalse(review["feasible"])
        self.assertTrue(review["issues"])
        self.assertFalse(review["floors"])
        self.assertIsNone(review["token"])

    def test_spatial_export_per_storey_and_counts(self):
        for name,n in (("levels1",2),("levels2_en",3)):
            payload = dict(lang="en" if n==3 else "fr",text=stack_text(name))
            base = "p/design/levels/"
            check = self.c.post(base+"review",json=payload).json()
            approved = dict(payload,token=check["token"],confirmed=True)
            result = self.c.post(base+"preview",json=approved).json()
            self.assertTrue(levels.aligned(result["floors"]))
            for ext,signature in (("png",b"\x89PNG"),("pdf",b"%PDF"),("dxf",b"SECTION"),("ifc",b"ISO-10303-21;")):
                response = self.c.post(base+"export/"+ext,json=dict(approved,index=n-1))
                self.assertEqual(response.status_code,200)
                self.assertIn(signature,response.content[:256])
                self.assertIn("no-store",response.headers["cache-control"])
            self.assertEqual(response.content.count(b"=IFCBUILDINGSTOREY("),n)
            self.assertEqual(response.content.count(b"=IFCSPACE("),sum(len(f["cells"])-1 for f in result["floors"]))
            self.assertIn(b"IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.)",response.content)
            broken = deepcopy(result["floors"])
            broken[1]["level"]["stairs"]["box"][0] += 100
            with self.assertRaises(ValueError):
                spatial_ifc.export(broken)
            with self.assertRaises(ValueError):
                spatial_ifc.export(result["floors"][:1])

    def test_ifc_reprint_is_project_scoped(self):
        req = brief("studio")
        check = self.c.post("p/design/feasibility",json=req).json()
        req.update(token=check["token"], confirmed=True, variant=check["variants"][0]["id"])
        response = self.c.post("p/design/export/ifc",json=req)
        self.assertEqual(response.content.count(b"=IFCSPACE("),4)
        self.assertNotIn(b"studio@",response.content)
        identifier = self.c.post("p/design/save",json=req).json()["id"]
        for project,status in (("p",200),("private",404),("second",404)):
            saved = self.c.post(f"{project}/design/history/{identifier}/export/ifc",json=dict(confirmed=True))
            self.assertEqual(saved.status_code,status)
        self.assertEqual(self.c.post("p/design/export/ifc",json=test_space_program.study()).status_code,422)
