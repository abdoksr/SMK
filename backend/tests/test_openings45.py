"""Model, logical access, visual strokes and DXF/IFC identity on the P44 brief."""
from copy import deepcopy
from io import StringIO
from pathlib import Path
import unittest

import ezdxf

import audit_openings as audit
import bim_geometry
from building_readback import compare, signature
import levels
import spatial_ifc
import studio_cad


class OpeningControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.floors = levels.generate(text)["floors"]

    def test_graph_routes_and_issued_products(self):
        before = deepcopy(self.floors)
        r = audit.require(self.floors)
        self.assertEqual((r["doors"], r["windows"]), ([6,6,5], [3,4,3]))
        self.assertEqual((r["reachable"], r["spaces"]), (19,19))
        for room in ("2-1", "2-5"):
            self.assertEqual(r["routes"][room][0], "0-0")
            self.assertEqual(r["routes"][room][-2:], ["2-6", room])
        model = spatial_ifc.export(self.floors).decode("ascii")
        assigned = [s for s in model.splitlines() if "=IFCDOOR(" in s]
        self.assertEqual(len(assigned),17)
        self.assertTrue(all(".SINGLE_SWING_" in s for s in assigned))
        for obj in r["openings"]:
            self.assertEqual(model.count(",'"+obj["tag"]+"',"),1)
        self.assertEqual(self.floors,before)

    def test_missing_door_duplicate_opening_and_phantom_route(self):
        for room in (1,5):
            floors = deepcopy(self.floors)
            doors = floors[2]["openings"]
            doors.remove(next(o for o in doors if o["kind"]=="door" and o["a"]==room))
            r = audit.review(floors)
            self.assertFalse(r["ok"])
            self.assertEqual(r["reachable"],18)
            self.assertIn(f"UNREACHABLE_2-{room}",r["errors"])
            with self.assertRaises(ValueError):
                spatial_ifc.export(floors)
        floors = deepcopy(self.floors)
        ops = floors[2]["openings"]
        ops.append(deepcopy(ops[0]))
        with self.assertRaisesRegex(ValueError,"DUPLICATE"):
            audit.require(floors)
        floors = deepcopy(self.floors)
        next(o for o in floors[0]["openings"] if o["kind"]=="door")["a"]=5
        with self.assertRaisesRegex(ValueError,"HOST"):
            audit.require(floors)
        floors = deepcopy(self.floors)
        floors[1]["level"]["stairs"]["down"] = False
        with self.assertRaisesRegex(ValueError,"STAIRS"):
            audit.require(floors)

    def test_missing_leaf_and_reversed_swing(self):
        floors = deepcopy(self.floors)
        p = floors[2]
        o = next(o for o in p["openings"] if o["kind"]=="door")
        paths = p["geometry"]["doors"]
        paths.remove(next(s for s in paths if tuple(map(tuple,s)) == audit.stroke(o)))
        with self.assertRaisesRegex(ValueError,"SYMBOL"):
            audit.require(floors)
        floors = deepcopy(self.floors)
        o = next(o for o in floors[2]["openings"] if o["kind"]=="door")
        o["swing"] = o["swing"][::-1]
        with self.assertRaises(ValueError):
            audit.require(floors)

    def test_mirrored_local_axes(self):
        for closed, end, side, axis in [
            ((800,0),(0,800),"LEFT",(0,1)), ((800,0),(0,-800),"RIGHT",(0,-1)),
            ((0,800),(800,0),"RIGHT",(1,0)), ((0,800),(-800,0),"LEFT",(-1,0)),
            ((-800,0),(0,-800),"LEFT",(0,-1)), ((0,-800),(800,0),"LEFT",(1,0)),
        ]:
            op = dict(kind="door",clear=800,swing=[(0,0),closed,end])
            self.assertEqual(audit.operation(op),("SINGLE_SWING_"+side,axis))

    def test_missing_duplicate_displaced_or_wrong_floor_panel(self):
        report = audit.require(self.floors)
        panels = [p for p in bim_geometry.scene(self.floors)["elements"] if p["kind"] in ("window","door")]
        audit.compare_scene(report, panels)
        bad = deepcopy(panels[0])
        bad["polygon"] = [[x+11,y] for x,y in bad["polygon"]]
        for tampered in (panels[1:], panels+[panels[0]], [bad]+panels[1:],
                         [dict(panels[0],z=panels[0]["z"]+11)]+panels[1:],
                         [dict(panels[0],operation="WRONG")]+panels[1:],
                         [dict(panels[0],index=2)]+panels[1:]):
            with self.assertRaises(ValueError):
                audit.compare_scene(report,tampered)

    def test_dxf_measured_and_visible_identity(self):
        p = self.floors[2]
        for style in ("technique","presentation"):
            raw = studio_cad.dxf(p,"fr",style)
            expected = signature(raw, visible=True)
            self.assertFalse(compare(expected,raw,True,visible=True))
            self.assertTrue(compare(expected,raw.replace(b"N2-P01",b"N2-P02"),True,visible=True))
            doc = ezdxf.read(StringIO(raw.decode("utf-8-sig")))
            tagged = [e for e in doc.modelspace() if e.has_xdata("SMK")
                      and e.dxf.layer.endswith(("-PORTES","-FENETRES"))]
            self.assertEqual(len(tagged),16)
            audit.mark_dxf(p,doc,verify=True)
            tagged[0].discard_xdata("SMK")
            with self.assertRaisesRegex(ValueError,"Missing DXF"):
                audit.mark_dxf(p,doc,verify=True)
