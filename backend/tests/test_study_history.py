"""Preview vs explicit saving, project ownership and exact copy recovery."""
import asyncio
import base64
import unittest
from pathlib import Path

import cad_input
import test_space_program


class Snapshots(unittest.TestCase):
    def setUp(self):
        test_space_program.Studies.setUp(self)

    def test_read_only_geometry_and_sections(self):
        source = dict(text=Path(__file__).with_name("levels1.txt").read_text())
        review = self.c.post("p/design/levels/review", json=source).json()
        self.assertNotIn("scene", review)
        approved = dict(source, token=review["token"], confirmed=True)
        preview = self.c.post("p/design/levels/preview", json=approved).json()
        self.assertEqual(preview["scene"]["quantities"]["storeys"], 2)
        self.assertIn("comfort",preview["floors"][0]["workspace"])
        self.assertEqual(self.c.get("p/design/history").json()["items"],[])
        save = "p/design/levels/save"
        for patch, code in (({"confirmed":False},422),({"section":{"slab":"-1"}},422),
                            ({"token":"0"*64},409),({"scene":{}},422)):
            self.assertEqual(self.c.post(save, json=dict(approved,**patch)).status_code, code)
        body = dict(approved, section=dict(slab="200",target="2100"))
        key = self.c.post(save, json=body).json()["id"]
        self.assertEqual(self.c.post(save, json=body).json()["id"],key)
        item = self.c.get("p/design/history/"+key).json()
        self.assertEqual(item["study"]["section"], body["section"])
        self.assertNotIn("token", item["study"])
        self.assertEqual(item["plan"]["floors"], preview["floors"])
        route = "/design/levels/history/"+key+"/export/dxf"
        for pid, confirm, expected in (("p", True, 200),("p", False, 409),("second", True, 404),("private",True,404)):
            self.assertEqual(self.c.post(pid+route,json=dict(confirmed=confirm,index=1)).status_code,expected)
        self.assertEqual(len(self.c.get("p/design/history").json()["items"]),1)
        asyncio.run(self.db.design_studies.update_one({"id":key},{"$set":{"plan.area":0}}))
        self.assertEqual(self.c.get("p/design/history/"+key).status_code,409)
        self.assertEqual(self.c.post("p"+route,json=dict(confirmed=True,index=0)).status_code,409)

    def test_dxf_is_sanitized_locked_and_idempotent(self):
        sample = self.c.get("p/design/cad/example").content
        body = dict(file_b64=base64.b64encode(sample).decode("ascii"),
                    changes=[dict(number=1,name="Espace privatif")],locked_rooms=[2])
        checked = self.c.post("p/design/cad/review",json=body).json()
        save = "p/design/cad/save"
        request = dict(body, token=checked["token"],confirmed=True)
        self.assertEqual(self.c.post(save,json=dict(request,confirmed=False)).status_code,422)
        self.assertEqual(self.c.post("second/design/cad/save",json=request).status_code,409)
        key = self.c.post(save,json=request).json()["id"]
        self.assertEqual(key,self.c.post(save,json=request).json()["id"])
        item = self.c.get("p/design/history/"+key).json()
        self.assertEqual(item["study"]["locked_rooms"],[2])
        self.assertEqual(self.c.get("second/design/history/"+key).status_code,404)
        copy = base64.b64decode(item["drawing"])
        self.assertEqual(cad_input.read(copy,"fr")["cells"][0]["name"], "Espace privatif")
        doc = asyncio.run(self.db.design_studies.find_one({"id":key}))
        self.assertNotIn("file_b64",str(doc))
        self.assertNotIn("token",str(doc))
        self.assertNotIn("source_id",str(doc))
        asyncio.run(self.db.projects.update_one({"id":"p"},{"$set":{"status":"archive"}}))
        self.assertEqual(self.c.post(save,json=request).status_code,409)
        self.user["role"]="viewer"
        self.assertEqual(self.c.get("p/design/history/"+key).status_code,403)


    def test_signed_redimension_and_reprint(self):
        from io import StringIO
        import ezdxf
        source = self.c.get("p/design/cad/example").content
        data = dict(file_b64=base64.b64encode(source).decode("ascii"),dimension_rooms=True,
                    changes=[dict(number=1,edge="east",offset_mm=100)])
        checked=self.c.post("p/design/cad/review",json=data).json()
        request=dict(data,confirmed=True,token=checked["token"])
        self.assertEqual(self.c.post("p/design/cad/export",json=dict(request,dimension_rooms=False)).status_code,409)
        key = self.c.post("p/design/cad/save",json=request).json()["id"]
        result = self.c.get("p/design/history/"+key).json()
        drawing=ezdxf.read(StringIO(base64.b64decode(result["drawing"]).decode()))
        self.assertEqual(sorted(round(d.get_measurement()) for d in drawing.modelspace().query("DIMENSION")),
                         [3800,4000,4000,4000])
