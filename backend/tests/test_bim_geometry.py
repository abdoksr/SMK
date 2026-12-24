"""No CAD installation, network or deployment dependencies."""
import json
from copy import deepcopy
from itertools import combinations
from pathlib import Path
from unittest import TestCase

from shapely import Polygon, box, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from levels import generate
from spatial_ifc import export, scene

HERE = Path(__file__).parent


def _study(text):
    program = interpret(text)
    return evaluate(text, program["rooms"], program["envelope"], balanced=True)[1][0]


class Construction(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studio = _study((HERE/"studio.txt").read_text(encoding="utf8"))
        cls.stack = generate((HERE/"levels2.txt").read_text(encoding="utf8"))["floors"]

    def test_relations_and_physical_products_not_only_spaces(self):
        for floors in ([self.studio], self.stack):
            before = deepcopy(floors)
            model = export(floors)
            view = scene(floors)
            q = view["quantities"]
            self.assertGreater(model.count(b"=IFCWALL("), 0)
            self.assertIn(b".PARTITIONING.", model)
            self.assertEqual(model.count(b"=IFCWALL("), q["walls"])
            self.assertEqual(model.count(b"=IFCSPACE("), q["spaces"])
            self.assertEqual(model.count(b"=IFCSLAB("), q["storeys"]+q["stairs"])
            self.assertEqual(model.count(b"=IFCSTAIR("), q["stairs"])
            self.assertEqual(model.count(b"=IFCSTAIRFLIGHT("), 2*q["stairs"])
            self.assertEqual(model.count(b"=IFCOPENINGELEMENT("), model.count(b"=IFCRELVOIDSELEMENT("))
            self.assertEqual(model.count(b"=IFCRELFILLSELEMENT("), q["doors"]+q["windows"])
            for kind in ("door", "window"):
                count = sum(o["kind"] == kind for p in floors for o in p["openings"])
                self.assertEqual(count, q[kind+"s"])
                self.assertEqual(count, model.count(b"=IFC"+kind.upper().encode()+b"("))
            self.assertEqual(floors, before)
            self.assertEqual(scene(json.loads(json.dumps(floors))), json.loads(json.dumps(view, allow_nan=False)))

    def test_net_quantities_and_no_solid_clashes(self):
        for floors in ([self.studio], self.stack):
            view = scene(floors)
            pieces = [(e, Polygon(e["polygon"])) for e in view["elements"]]
            for (a, u), (b, v) in combinations(pieces, 2):
                overlap = min(a["z"]+a["height"], b["z"]+b["height"])-max(a["z"], b["z"])
                if overlap > 1e-6 and u.intersects(v):
                    self.assertLess(u.intersection(v).area, 1e-5, (a, b))
            for kind in ("wall", "partition"):
                total = sum(p.area*e["height"] for e, p in pieces if e["kind"] == kind)/1e9
                self.assertAlmostEqual(view["quantities"][kind+"_m3"], total, places=5)
            total = sum(p.area for e, p in pieces if e["kind"] == "slab")/1e6
            self.assertAlmostEqual(view["quantities"]["slab_m2"], total, places=5)
            self.assertEqual(view["quantities"]["stairs"], len(floors)-1)

    def test_threshold_shaft_and_reversed_flights(self):
        text = (HERE/"levels1.txt").read_text(encoding="utf8").replace("10,60", "10,50")
        text = text.replace("3 m\nRDC", "2,80 m\nRDC").replace(
            "Entrée au nord. Séjour au sud.", "Entrée au sud. Séjour au nord.")
        for floors, sign in [(self.stack, 1), (generate(text)["floors"], -1)]:
            pieces = scene(floors)["elements"]
            s = floors[0]["level"]["stairs"]
            x, y, r, top = s["box"]
            thickness = floors[0]["envelope"]["partition"]*1000
            lip = y+thickness if sign == 1 else top-thickness
            hole = box(x, lip if sign == 1 else y, r, top if sign == 1 else lip)
            slab = union_all([Polygon(e["polygon"]) for e in pieces if e["index"] == 1 and e["kind"] == "slab"])
            self.assertEqual(slab.intersection(hole).area, 0)
            self.assertEqual(slab.intersection(box(*s["box"])).area, thickness*(r-x))
            steps = [e for e in pieces if not e["index"] and e["kind"] == "stair"]
            self.assertEqual(len(steps), s["risers"]-1)
            self.assertAlmostEqual(steps[-1]["z"]+steps[-1]["height"], s["floor_height_mm"]/2)
            self.assertTrue(all(hole.covers(Polygon(e["polygon"])) for e in steps))
            self.assertEqual(Polygon(steps[0]["polygon"]).centroid.y, lip+sign*s["going_mm"]/2)

    def test_no_slab_across_patio_or_notch(self):
        briefs = json.loads((HERE/"design29.json").read_text(encoding="utf8"))
        for case in ("patio", "U", "L"):
            plan = _study(briefs[case])
            view = scene([plan], "en")
            outer = plan["width"]*plan["depth"]
            if case == "patio":
                hole = next(c["area_mm2"] for c in plan["cells"] if c["role"] == "patio")/1e6
                self.assertIn(b"=IFCRELVOIDSELEMENT(", export([plan], "en"))
            else:
                shape = plan["footprint"]
                hole = shape["notch_width_mm"]*shape["notch_depth_mm"]/1e6
            self.assertAlmostEqual(view["quantities"]["slab_m2"], outer-hole, places=5)
            self.assertIn("Assumed storey", view["assumptions"][-1])

    def test_tampered_inputs_rejected_by_both_outputs(self):
        invalid = deepcopy(self.studio)
        invalid["openings"][0]["box"][0] += 8000
        for floors in ([invalid], self.stack[:1], self.stack[1:], []):
            for fn in (scene, export):
                with self.assertRaises(ValueError):
                    fn(floors)
