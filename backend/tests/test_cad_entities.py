"""Re-open independent DXF documents and audit geometry, layers and safety."""
from base64 import b64decode, b64encode
from io import StringIO
import unittest

import ezdxf

import cad_input
from architecture_files import dxf
from test_plan_revision import source
import test_space_program


def _bytes(doc):
    buffer = StringIO()
    doc.write(buffer)
    return buffer.getvalue().encode("utf8")


def _model(*, invalid=False):
    doc = ezdxf.new("R2013",units=6)
    model = doc.modelspace()
    for layer in ("A-ROOM", "A-DOOR", "A-WALL", "A-MOBILIER", "A-DIM", "A-SANITAIRES"):
        doc.layers.add(layer)
    for x in (0,3):
        model.add_lwpolyline([(x,0),(x+3,0),(x+3,4),(x,4)], close=True, dxfattribs={"layer":"A-ROOM"})
    model.add_line((0,0),(0,4),dxfattribs={"layer":"A-WALL"})
    model.add_arc((.3,.2),.9,15,105,dxfattribs={"layer":"A-DOOR"})
    model.add_circle((.7,3),.35,dxfattribs={"layer":"A-SANITAIRES"})
    dim=model.add_linear_dim((0,-.2),(0,0),(6,0),dxfattribs={"layer":"A-DIM"})
    dim.render()
    shape=doc.blocks.new("TABLE-01",base_point=(.1,.1))
    shape.add_line((.1,.1),(.5,.1))
    shape.add_circle((.3,.3),.2)
    model.add_blockref("TABLE-01",(4,.5),dxfattribs={"layer":"A-MOBILIER","rotation":90,
                                                    "xscale":2,"yscale":2})
    if invalid:
        private = doc.blocks.new("PRIVATE-LINK")
        private.add_line((0,0),(.4,.3))
        private.block.dxf.flags=4
        private.block.dxf.xref_path="NEVER-LOAD.dxf"
        annotation=doc.blocks.new("PRIVATE-TEXT")
        annotation.add_text("DO-NOT-COPY")
        nested=doc.blocks.new("NESTED")
        nested.add_blockref("TABLE-01",(0,0))
        for name in ("PRIVATE-LINK","PRIVATE-TEXT","NESTED"):
            model.add_blockref(name,(1,1),dxfattribs={"layer":"A-MOBILIER"})
        model.add_text("%%uHidden",dxfattribs={"layer":"A-MOBILIER"})
        model.add_lwpolyline([(0,0,1),(1,1,0)],format="xyb",dxfattribs={"layer":"A-MOBILIER"})
        model.add_line((0,0,100),(0,1,100),dxfattribs={"layer":"A-MOBILIER"})
        override=model.add_linear_dim((0,-1),(0,0),(6,0),dxfattribs={"layer":"A-DIM"})
        override.dimension.dxf.text="DO-NOT-TRUST"
        override.render()
    return doc


class CadEntities(unittest.TestCase):
    def setUp(self):
        test_space_program.Studies.setUp(self)

    def transfer(self,raw,changes=(),*,archive=False):
        base="p/design/"
        body=dict(file_b64=b64encode(raw).decode("ascii"),changes=list(changes))
        review=self.c.post(base+"cad/review",json=body)
        self.assertEqual(review.status_code,200,review.text[:100])
        report=review.json()
        self.assertTrue(report["feasible"])
        result=self.c.post(base+"cad/"+("save" if archive else "export"),
                           json=dict(body,confirmed=True,token=report["token"]))
        self.assertEqual(result.status_code,200,result.content[:120])
        if archive:
            key=result.json()["id"]
            data=self.c.get(base+"history/"+key).json()
            self.assertNotIn("file_b64",str(data))
            copy=b64decode(data["drawing"])
        else:
            copy=result.content
        loaded=ezdxf.read(StringIO(copy.decode("utf8")))
        review=loaded.audit()
        self.assertFalse(review.errors or review.fixes)
        self.assertEqual(loaded.units,4)
        return report,copy,loaded.modelspace()

    def test_scaled_block_transforms_arcs_native_dimensions_and_layers_saved(self):
        report,copy,model=self.transfer(_bytes(_model()), archive=True)
        self.assertEqual(report["units"],"m")
        self.assertEqual(len(model.query('LWPOLYLINE[layer=="A-ROOM"]')),2)
        self.assertEqual(len(model.query('LINE[layer=="A-WALL"]')),1)
        arc,=model.query('ARC[layer=="A-DOOR"]')
        self.assertEqual(tuple(arc.dxf.center),(300,200,0))
        self.assertEqual((arc.dxf.radius,arc.dxf.start_angle,arc.dxf.end_angle),(900,15,105))
        circle,=model.query('CIRCLE[layer=="A-SANITAIRES"]')
        self.assertEqual(circle.dxf.radius,350)
        dim,=model.query('DIMENSION[layer=="A-DIM"]')
        self.assertAlmostEqual(dim.get_measurement(),6000)
        ref,=model.query('INSERT[layer=="A-MOBILIER"]')
        self.assertEqual(ref.dxf.name,"TABLE-01")
        line,circle=ref.virtual_entities()
        self.assertTrue(line.dxf.start.isclose((4000,500,0)))
        self.assertTrue(line.dxf.end.isclose((4000,1300,0)))
        self.assertAlmostEqual(circle.dxf.radius,400)
        self.assertEqual([[4000,500],[4000,1300]],report["geometry"]["fixtures"][1])
        self.assertEqual(cad_input.read(copy,"en")["counts"]["inserts"],1)

    def test_unsupported_symbols_and_text_are_filtered_before_save(self):
        raw=_bytes(_model(invalid=True))
        report,copy,model=self.transfer(raw, archive=True)
        self.assertEqual(len(model.query("INSERT")),1)
        self.assertEqual(len(model.query("DIMENSION")),1)
        self.assertEqual(len(model.query('LWPOLYLINE[layer=="A-MOBILIER"]')),0)
        self.assertEqual(len(model.query('LINE[layer=="A-MOBILIER"]')),0)
        for value in (b"DO-NOT-COPY",b"DO-NOT-TRUST",b"PRIVATE-LINK",b"NEVER-LOAD",b"PRIVATE-TEXT",
                      b"NESTED",b"%%uHidden"):
            self.assertIn(value,raw)
            self.assertNotIn(value,copy)
            self.assertNotIn(value.decode(),str(report["extras"]))
        self.assertTrue(any("non reprises" in msg for msg in report["checks"]))

    def test_distinguish_name_change_from_moved_geometry_and_check_swept_space(self):
        doc=_model()
        report,_,model=self.transfer(_bytes(doc),[{"number":2,"name":"Chambre"}])
        self.assertEqual(len(model.query("DIMENSION")),1)
        motion=[{"number":1,"edge":"east","offset_mm":100}]
        report,_,model=self.transfer(_bytes(doc),motion)
        self.assertEqual(len(model.query("DIMENSION")),0)
        self.assertTrue(any("Cotes d’origine écartées" in m for m in report["checks"]))
        self.assertEqual(len(model.query("INSERT")),1)
        doc.modelspace().add_blockref("TABLE-01",(3.05,.5),dxfattribs={"layer":"A-MOBILIER"})
        req=dict(file_b64=b64encode(_bytes(doc)).decode("ascii"),changes=motion)
        self.assertEqual(self.c.post("p/design/cad/review",json=req).status_code,422)

    def test_limit_on_exploded_symbol_cost_and_dimension_count(self):
        doc=_model()
        for _ in range(480):
            doc.modelspace().add_blockref("TABLE-01", (4,1), dxfattribs={"layer":"A-MOBILIER"})
        req=dict(file_b64=b64encode(_bytes(doc)).decode("ascii"))
        self.assertEqual(self.c.post("p/design/cad/review",json=req).status_code,422)
        doc=_model()
        for i in range(96):
            doc.modelspace().add_linear_dim((i,-.1),(0,0),(4,0),dxfattribs={"layer":"A-DIM"}).render()
        data=cad_input.read(_bytes(doc),"fr")
        self.assertEqual(len(data["extras"]["dimensions"]),96)
        self.assertEqual(data["counts"]["ignored"],1)

    def test_actual_smk_export_keeps_native_dimensions_furniture_and_sanitary_inserts(self):
        plan,_=source("appartement_b")
        raw=dxf(plan)
        source_model=ezdxf.read(StringIO(raw.decode())).modelspace()
        report,_,model=self.transfer(raw)
        self.assertTrue(report["geometry"]["fixtures"])
        for layer in ("SMK-MOBILIER","SMK-SANITAIRES"):
            query=f'INSERT[layer=="{layer}"]'
            before=[i.dxf.name for i in source_model.query(query)]
            self.assertTrue(before)
            self.assertEqual(before,[i.dxf.name for i in model.query(query)])
        self.assertEqual([round(d.get_measurement(),4) for d in source_model.query("DIMENSION")],
                         [round(d.get_measurement(),4) for d in model.query("DIMENSION")])
