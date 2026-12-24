"""Measured import, privacy, copy-on-write, origin and project isolation."""
from base64 import b64encode
from io import StringIO
import unittest

import ezdxf

import cad_input
from architecture_files import dxf
from test_plan_revision import source
import test_space_program


def fixture(units=4, *, overlap=False, opening=False):
    doc = ezdxf.new("R2010", units=units)
    factor = {4:1,5:10,6:1000}.get(units,1)
    model = doc.modelspace()
    for layer in ("A-ROOM", "A-WALL", "A-DOOR", "A-GLAZ", "IGNORED"):
        doc.layers.add(layer)
    def zone(x,y):
        model.add_lwpolyline([(a/factor,b/factor) for a,b in ((x,0),(x+3000,0),(x+3000,y),(x,y))],
                             close=True, dxfattribs={"layer":"A-ROOM"})
    zone(0,4000)
    zone(2500 if overlap else 3000,4000)
    model.add_line((0,0),(0,4000/factor),dxfattribs={"layer":"A-WALL"})
    if opening:
        model.add_line((3000/factor,2000/factor),(3000/factor,3000/factor),dxfattribs={"layer":"A-DOOR"})
    model.add_text("not-for-export", dxfattribs={"layer":"IGNORED"})
    stream = StringIO()
    doc.write(stream)
    return stream.getvalue().encode()


class Import(unittest.TestCase):
    def setUp(self):
        test_space_program.Studies.setUp(self)
        self.raw = self.c.get("p/design/cad/example").content
        self.change = dict(number=1, name="Séjour", edge="east", offset_mm=100)

    def request(self, file=None, **args):
        return dict(file_b64=b64encode(file if file is not None else self.raw).decode(), **args)

    def check(self, data, status=200, route="review", project="p"):
        r = self.c.post(project+"/design/cad/"+route, json=data)
        self.assertEqual(r.status_code, status, r.text[:130] if r.status_code != 200 else "")
        return r.json() if route == "review" else r.content

    def test_move_partition_rename_roundtrip_and_original_immutable(self):
        data = self.request(changes=[self.change])
        info = self.check(data)
        self.assertEqual([c["area"] for c in info["cells"]], [16,15.2])
        self.assertEqual([c["original_area"] for c in info["cells"]], [15.6,15.6])
        revised = self.check(dict(data,confirmed=True,token=info["token"]),route="export")
        reread = self.check(self.request(revised))
        self.assertEqual(reread["cells"][0]["name"],"Séjour")
        self.assertEqual(reread["cells"][0]["original_area"],16)
        self.assertEqual(reread["geometry"],info["geometry"])
        self.assertEqual(self.check(self.request())["cells"][0]["area"],15.6)
        self.assertFalse(self.c.get("p/design/history").json()["items"])

    def test_edit_guard_and_consent_bind_to_project_bytes_and_locks(self):
        data = self.request(changes=[self.change])
        accepted = dict(data,confirmed=True,token=self.check(data)["token"])
        for locks in ([1],[2],[8],[True]):
            self.check(dict(data,locked_rooms=locks),422)
        for change in (dict(self.change,offset_mm=300),dict(self.change,edge="north"),
                       dict(self.change,name="%%x"),dict(self.change,offset_mm=0)):
            self.check(self.request(changes=[change]),422)
        self.check(self.request(fixture(opening=True),changes=[self.change]),422)
        self.check(dict(accepted,confirmed=False),422,"export")
        self.check(accepted,409,"export","second")
        self.check(accepted,404,"export","private")
        self.check(dict(accepted,changes=[]),409,"export")
        self.check(dict(accepted,file_b64=self.request(fixture())["file_b64"]),409,"export")

    def test_scaled_ascii_model_and_untrusted_entities(self):
        for unit in (4,5,6):
            data = self.request(fixture(unit),changes=[self.change])
            info = self.check(data)
            self.assertEqual([c["area"] for c in info["cells"]], [12.4,11.6])
            doc = self.check(dict(data,confirmed=True,token=info["token"]),route="export")
            self.assertNotIn(b"not-for-export", doc)
            self.assertEqual(cad_input.read(doc,"fr")["units"],"mm")

    def test_ambiguous_or_unsafe_files_are_rejected(self):
        for raw in (fixture(0),fixture(overlap=True),b"binary\0file",b"bad-pairs",b"x"*(2**21+1)):
            self.check(self.request(raw),422)
        self.check(dict(file_b64="this-is-not-base64"),422)
        self.assertEqual(self.c.post("p/design/cad/review",content=b"x"*2820001).status_code,413)
        only_walls = fixture().replace(b"A-ROOM",b"IGNORED")
        report = self.check(self.request(only_walls))
        self.assertFalse(report["feasible"])
        self.assertIsNone(report["token"])

    def test_original_smk_dxf_measurements_and_labels(self):
        plan, _ = source("appartement_b")
        raw = dxf(plan)
        body = self.request(raw,changes=[dict(number=1,name="Hall rénové")])
        result = self.check(body)
        self.assertEqual(len(result["cells"]),9)
        self.assertEqual([c["original_name"] for c in result["cells"]],[c["name"] for c in plan["cells"]])
        for c,p in zip(result["cells"],plan["cells"],strict=True):
            self.assertAlmostEqual(c["area"],p["area_mm2"]/1e6,places=5)
        copy = self.check(dict(body,token=result["token"],confirmed=True),route="export")
        self.assertIn("Hall rénové",copy.decode())
