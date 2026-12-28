"""Safety and consistency at the conversation boundary. Only synthetic projects."""
from io import StringIO
import secrets
import unittest

import ezdxf
from fastapi import HTTPException
from reportlab.lib.units import mm
from export_validator import _pdf_text, _stream
from shapely import Polygon
import guide
import guide_service as api
from guide_rules import norm
import housing_intent

PLOT = ("Maison marocaine R+2 à Marrakech, terrain 9 × 11 m, façade sur rue de 9 m, "
        "façade sur rue orientée à l’ouest, cour 3 × 4 m au fond à droite, "
        "séjour moderne, cuisine fermée, entrée protégée, 2 chambres, ")


class HousingGuide(unittest.TestCase):
    def setUp(self):
        self.secret = secrets.token_hex(32)
        self.scope = {"project_id":"synthetic","owner_id":"test"}

    def test_capacity_question_and_precise_refusals(self):
        reply, plans = guide.Conversation(PLOT+"garage",[],None,"fr",False).run()
        self.assertFalse(plans)
        self.assertEqual("garage",reply["question"]["key"])
        for item, reason in [("garage en sous-sol","sous-sol"),("garage simple et commerce au RDC","commerce"),
                             ("garage double, cour au RDC","cour"), ("garage pour 4 véhicules","deux places"),
                             ("garage et sans garage","choix"), ("garage triple","deux places"),
                             ("un appartement indépendant par étage","chambres")]:
            with self.subTest(item=item):
                r,p = guide.Conversation(PLOT+item,[],None,"fr",True).run()
                self.assertFalse(p or r["question"] or r["ready"] or r["token"])
                self.assertIn(reason," ".join(r["warnings"]).lower())

    def test_revise_and_verify_plate_in_cad(self):
        data = dict(text=PLOT+"un garage simple", answers=[dict(key="section",value="yes")])
        old,_ = api.evaluate(api.Review(**data),self.secret,self.scope)
        self.assertTrue(old["ready"])
        changed = api.revise(api.Revision(**data,change="Un garage double"),self.secret,self.scope)
        self.assertEqual(changed["adjustments"],{"garage":"2"})
        self.assertEqual(changed["report"]["question"]["key"],"section")
        self.assertFalse(changed["report"]["ready"] or changed["answers"])
        data.update(adjustments=changed["adjustments"])
        r,plans = api.evaluate(api.Review(**data),self.secret,self.scope)
        self.assertEqual(len(plans),3)
        self.assertNotEqual(old["token"], r["token"])
        c = r["choices"][0]
        self.assertEqual((2,5200),(c["residential"]["garage_spaces"],c["residential"]["garage_clear_mm"]))
        from verify_p14 import links
        self.assertEqual(len({links(stack[0]) for stack in plans}),3)
        self.assertEqual([item["ground"]["count"] for item in r["choices"]],[3,3,3])
        self.assertEqual(c["climate"]["frontage"],"west")
        self.assertEqual([p["quality"]["wet_room_m2"] for p in plans[0][:3]], [5.94]*3)
        def get(token,fmt):
            return api.serve(api.Choice(**data,token=token,index=0,confirmed=True),self.secret,self.scope,fmt)
        with self.assertRaises(HTTPException) as stale:
            get(old["token"],"preview")
        self.assertEqual(stale.exception.status_code,409)
        self.assertIn("Garage",get(r["token"],"preview")["floors"][0]["svg"])
        drawing = ezdxf.read(StringIO(get(r["token"],"dxf").decode("utf-8")))
        self.assertEqual(drawing.header["$INSUNITS"],4)
        audit = drawing.audit()
        self.assertFalse(audit.errors or audit.fixes)
        self.assertIn("SMK-FENETRES",drawing.layers)
        self.assertEqual(bool(drawing.modelspace().query('*[layer=="SMK-FENETRES"]')),
                         any(o["kind"]=="window" for o in plans[0][0]["openings"]))
        cells = {c["name"]:Polygon(c["polygon"]) for c in plans[0][0]["cells"]}
        for poly in drawing.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]'):
            self.assertTrue(poly.closed)
            self.assertTrue(cells.pop(poly.get_xdata("SMK")[0].value).equals(Polygon(poly.get_points("xy"))))
        self.assertFalse(cells)
        pdf = get(r["token"],"pdf")
        self.assertTrue(pdf.startswith(b"%PDF"))
        marks = _pdf_text(_stream(pdf)[1])
        rows = [float(point.split()[1])/mm for label, point, _ in marks
                if label.startswith("Points à revoir dans SMK")]
        self.assertEqual(len(rows),1)
        self.assertGreaterEqual(rows[0],26.99)

    def test_duplex_summary_matches_actual_rooms(self):
        text = PLOT.replace("9 × 11","12 × 12").replace("de 9 m","de 12 m").replace("2 chambres","3 chambres")
        text += "un duplex et un appartement indépendant"
        r,p = guide.Conversation(text,[dict(key="section",value="yes")],None,"fr",False).run()
        self.assertEqual(len(p),3)
        self.assertIn("deux chambres au R+2"," ".join(r["summary"]))
        self.assertNotIn("escalier commun"," ".join(r["warnings"]))
        for opt, stack in zip(r["choices"], p):
            self.assertEqual([(u["levels"],u["bedrooms"]) for u in opt["residential"]["dwellings"]],
                             [([0],1),([1,2],2)])
            self.assertEqual([sum(c["role"]=="bedroom" for c in level["cells"]) for level in stack],[1,0,2,0])

    def test_only_ground_use_is_consumed(self):
        text = norm("deux chambres, commerce au RDC et un appartement indépendant par étage")
        self.assertNotIn("rdc",housing_intent.remaining(text))
        self.assertIn("au rdc",housing_intent.remaining(norm("deux chambres au RDC, garage simple")))
