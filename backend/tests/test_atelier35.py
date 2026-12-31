"""Approved before and after revision, identical on restore; never trust client geometry."""
from io import BytesIO
import json
from pathlib import Path
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

import test_space_program
from pypdf import PdfReader


class Atelier(unittest.TestCase):
    def setUp(self):
        test_space_program.Studies.setUp(self)
        self.brief={"text":Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")}
        self.adjust=dict(self.brief,optimize=True,moves=[dict(index=0,id="p4-5",offset_mm=20)])

    def post(self,action,body,code=200,*,project="p",raw=None):
        url=project+"/design/levels/"+action
        params={"json":body} if raw is None else {
            "files":{"file":("test.zip",raw,"application/zip")},"data":{"choice":json.dumps(body)}}
        res=self.c.post(url,**params)
        self.assertEqual(res.status_code,code,(action,res.content[:250]))
        return res

    def choice(self,source):
        review=self.post("review",source).json()
        self.assertTrue(review["feasible"],review["issues"])
        self.assertNotIn("geometry",str(review["floors"]))
        return dict(source,confirmed=True,token=review["token"])

    def test_edit_scope_validation_and_history(self):
        options=self.post("compare",self.brief).json()
        self.assertEqual(options["balanced"]["opposed_mm"],0)
        self.assertGreater(options["balanced"]["rooms_m2"],options["standard"]["rooms_m2"])
        self.assertLess(options["balanced"]["max_error_pct"],options["compact"]["max_error_pct"])
        self.assertNotIn("token",options)
        self.assertNotIn("polygon",str(options))
        before=self.choice(dict(self.brief,optimize=True))
        after=self.choice(self.adjust)
        self.assertNotEqual(before["token"],after["token"])
        self.post("preview",dict(self.adjust,token=before["token"],confirmed=True),409)
        self.post("preview",after,409,project="second")
        self.post("preview",dict(after,confirmed=False),422)
        revised=self.post("preview",after).json()
        self.assertGreater(len(revised["floors"][0]["workspace"]["handles"]),3)
        key=self.post("save",after).json()["id"]
        snap=self.c.get("p/design/history/"+key).json()
        self.assertEqual(snap["study"]["moves"],self.adjust["moves"])
        self.assertTrue(snap["study"]["optimize"])
        self.assertEqual(snap["plan"]["floors"],revised["floors"])
        self.assertEqual(snap["plan"]["metrics"],revised["metrics"])
        self.assertTrue(snap["plan"]["scene"]["quantities"]["doors"]>0)

    def test_bad_inputs_never_change_a_study(self):
        m=self.adjust["moves"][0]
        for patch in (dict(compact=True),dict(moves=[m,m]),dict(moves=[dict(m,offset_mm=True)]),
                      dict(moves=[dict(m,index=3)]),dict(moves=[dict(m,id="hall",index=1)]),
                      dict(moves=[dict(m,offset_mm=1001)]),dict(geometry=[])):
            self.post("review",dict(self.adjust,**patch),422)
        for mid in ("p4-999","not-a-door"):
            rejected=self.post("review",dict(self.adjust,moves=[dict(m,id=mid)])).json()
            self.assertFalse(rejected["feasible"])
            self.assertFalse(rejected["floors"])
            self.assertFalse(rejected["token"])
        self.post("compare",self.brief,404,project="private")
        self.assertEqual(self.c.get("p/design/history").json()["items"],[])
        self.user["role"]="viewer"
        self.post("compare",self.brief,403)

    def test_transfer_and_return(self):
        choice=self.choice(self.adjust)
        payload=dict(choice,index=0)
        self.post("export/zip",dict(payload,confirmed=False),422)
        self.post("export/zip?sheet_style=both",payload,422)
        res=self.post("export/zip",payload)
        self.assertIn("no-store",res.headers["cache-control"])
        with ZipFile(BytesIO(res.content)) as archive:
            self.assertIsNone(archive.testzip())
            meta=json.loads(archive.read("Manifeste.json"))
            paths=[v["file"] for v in meta["levels"]]
            self.assertEqual(len(paths),3)
            self.assertEqual(archive.read("Maquette.ifc").count(b"=IFCBUILDINGSTOREY("),3)
            self.assertEqual(len(PdfReader(BytesIO(archive.read("Planches.pdf"))).pages),6)
            self.assertIn(b"Surface",archive.read("Surfaces.csv"))
            harder=BytesIO()
            with ZipFile(harder,"w",ZIP_DEFLATED) as z:
                z.writestr(paths[0],archive.read(paths[0]))
                z.writestr(paths[1],archive.read(paths[2]))
        key=self.post("save",choice).json()["id"]
        history="history/"+key+"/check"
        receipt=dict(lang="fr",index=0,confirmed=True)
        self.post(history,receipt,404,raw=res.content,project="second")
        self.post(history,dict(receipt,confirmed=False),409,raw=res.content)
        ok=self.post(history,receipt,raw=res.content).json()
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["revision"],meta["revision"])
        ko=self.post("check",payload,raw=harder.getvalue()).json()
        self.assertEqual([v["ok"] for v in ko["levels"]],[True,False,False])
        self.assertFalse(ko["ok"])
        self.post("check",payload,422,raw=b"invalid")
        self.post("check",dict(payload,token="0"*64),409,raw=res.content)
