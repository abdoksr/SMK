"""Fresh proposals, actual door swings, exact area transfer and multi-format readback."""
from copy import deepcopy
from io import BytesIO, StringIO
from itertools import combinations
import json
from pathlib import Path
from unittest import TestCase

import ezdxf
from pypdf import PdfReader
from shapely import Polygon

import level_edits as edits
import levels
import plan_sheets
import spatial_ifc


def brief(stem="levels2"):
    return Path(__file__).with_name(stem+".txt").read_text(encoding="utf-8")


def shift(index, element, mm):
    return dict(index=index, id=element, offset_mm=mm)


def measured(floors):
    """Independent model reading. No use of the optimizer's serialized measures."""
    hall, usable, overlaps, offsets = 0, 0, 0, []
    for p in floors:
        level = p["level"]
        stairs = level["stairs"]
        origin = stairs["box"][2]-stairs["flight_width_mm"]/2
        sides = []
        by_number = {room["number"]: room for room in p["cells"]}
        for room in p["cells"]:
            area = Polygon(room["polygon"]).area
            if room["role"] == "corridor":
                hall += area
            if room["role"] != "stairs":
                usable += area
        for op in p["openings"]:
            if op["kind"] == "door" and op["b"] == level["landing_cell"]:
                x, y, r, _ = op["box"]
                center = (x+r)/2
                if by_number[op["a"]]["role"] == "entry":
                    origin = center
                sides.append((center-op["clear"]/2, center+op["clear"]/2, y, op["a"]))
        for (x, r, wall, _), (a, b, other, _) in combinations(sides, 2):
            if wall != other:
                overlaps += max(0, min(r, b)-max(x, a))
        offsets += [abs((x+r)/2-origin) for x, r, _, room in sides if by_number[room]["role"] != "entry"]
    return (round(hall/1e6, 2), round((usable-hall)/1e6, 2), overlaps,
            round(sum(offsets)/len(offsets)/1000, 3))


class LevelEdits(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = brief()
        cls.base = levels.generate(cls.src)["floors"]
        cls.balanced = edits.generate(cls.src, optimize=True)["floors"]
        cls.rules = edits._scope(cls.src, "fr")

    def test_comparison_uses_physical_geometry_not_rounded_totals(self):
        comparison = edits.options(self.src)
        for key, floors in [("standard", self.base), ("compact", levels.generate(self.src,compact=True)["floors"]),
                            ("balanced", self.balanced)]:
            measures = comparison[key]
            self.assertEqual(measures, edits.metrics(floors))
            self.assertEqual(measured(floors), tuple(measures[k] for k in
                             ("corridor_m2", "rooms_m2", "opposed_mm", "mean_path_m")))
        self.assertEqual(measured(self.base), (33.66, 192.77, 1073, 3.955))
        self.assertEqual(measured(self.balanced), (31.52, 194.90, 0, 3.848))
        self.assertEqual(comparison["balanced"]["landing_mm"], 1030)
        self.assertTrue(levels.aligned(self.balanced))
        for before, after in zip(self.base, self.balanced, strict=True):
            self.assertEqual(before["level"]["stairs"], after["level"]["stairs"])
            for c, d in zip(before["cells"], after["cells"], strict=True):
                if not c.get("automatic"):
                    self.assertEqual(c["requested"], d["requested"])
                    self.assertLessEqual(abs(Polygon(d["polygon"]).area/(c["requested"]*1e6)-1), .0200001)

    def test_mirrored_hall_sign_and_explicit_targets(self):
        origin = brief("levels1").replace("R+1 :", "- Dégagement 11 m²\n- Escalier 7 m²\nR+1 :")
        mirror = origin.replace("Entrée au nord. Séjour au sud.", "Entrée au sud. Séjour au nord.")
        normal = edits.generate(origin, optimize=True)["floors"]
        reflected = edits.generate(mirror, optimize=True)["floors"]
        self.assertEqual(measured(normal), measured(reflected))
        for src, plans, direction in [(origin, normal, 1), (mirror, reflected, -1)]:
            handles = edits.handles(plans[0], floors=plans)
            shared = next(h for h in handles if h["id"] == "hall")
            self.assertEqual(shared["axis"], "y")
            after = edits.generate(src, optimize=True, moves=[shift(0, "hall", 20*direction)])["floors"]
            self.assertTrue(levels.aligned(after))
            self.assertEqual(after[0]["level"]["landing_depth_mm"], plans[0]["level"]["landing_depth_mm"]-20)
            hall = next(c for c in after[0]["cells"] if c["role"] == "corridor")
            self.assertEqual(hall["requested"], 11)
            self.assertLess(measured(after)[0], measured(plans)[0])
            self.assertFalse(edits.generate(src, optimize=True, moves=[shift(0,"hall",40*direction)])["feasible"])

    def test_handles_and_ordered_batch(self):
        source = self.balanced
        snapshot = deepcopy(source)
        before = [{h["id"]:h for h in edits.handles(p, floors=source)} for p in source]
        self.assertEqual([len(h) for h in before], [11,14,11])
        self.assertNotIn("hall", before[1])
        moves = [shift(0,"p4-5",50), shift(0,"d1",100), shift(0,"w2",60), shift(0,"hall",20),
                 shift(1,"p1-2",15), shift(1,"w2",-400), shift(2,"d7",25)]
        changed = edits._direct(source, moves, self.rules, "fr")
        self.assertEqual(source, snapshot)
        self.assertEqual(changed, edits.generate(self.src,optimize=True,moves=moves[::-1])["floors"])
        self.assertTrue(levels.aligned(json.loads(json.dumps(changed,allow_nan=False))))
        for p in changed:
            self.assertEqual(p["level"]["landing_depth_mm"], 1010)
        for move in moves:
            i, key, delta = move["index"], move["id"], move["offset_mm"]
            prev = before[i][key]
            result = next(h for h in edits.handles(changed[i], floors=changed) if h["id"] == key)
            axis = prev["axis"]+"_mm"
            self.assertEqual(result[axis], prev[axis]+delta)
        old_door = source[0]["openings"][0]
        self.assertEqual(changed[0]["openings"][0]["swing"], [(x+100,y+20) for x,y in old_door["swing"]])
        self.assertEqual(changed[0]["openings"][1]["box"][0],source[0]["openings"][1]["box"][0]+60)
        original = {c["number"]: Polygon(c["polygon"]) for c in source[0]["cells"]}
        revised = {c["number"]: Polygon(c["polygon"]) for c in changed[0]["cells"]}
        height = original[4].bounds[3]-original[4].bounds[1]
        self.assertEqual(revised[4].area-original[4].area, height*50)
        self.assertEqual(revised[5].area-original[5].area, -height*50)

    def test_shelf_follows_both_ends_only_on_selected_floor(self):
        moves = [shift(1,"p3-6",40), shift(1,"p6-5",-30)]
        result = edits.generate(self.src, moves=moves)["floors"]
        self.assertTrue(levels.aligned(result))
        self.assertEqual(result[0], self.base[0])
        self.assertEqual(result[2], self.base[2])
        for p in (self.base[1],result[1]):
            room = next(c for c in p["cells"] if c["role"] == "storage")
            shelf = next(v for v in p["objects"] if v["cell"] == room["number"])
            west, _, east, _ = Polygon(room["polygon"]).bounds
            self.assertEqual(Polygon(shelf["polygon"]).bounds[::2], (west+40,east-40))

    def test_reject_invalid_handles_and_jointly_incompatible_shifts(self):
        for move in (shift(0,"hall",101), shift(1,"hall",1), shift(-1,"w2",10),
                     shift(0,"w1",5), shift(0,"d2",10), shift(0,"p7-6",15), shift(0,"d1",0),
                     shift(0,"w2",True), shift(0,"w2",10.0), shift(0,"w2",1001),
                     dict(shift(0,"d1",20),polygon=[])):
            with self.assertRaises(ValueError):
                edits._direct(self.base,[move], self.rules, "fr")
        a, b = shift(0,"p4-5",80), shift(0,"d9",-50)
        for valid in (a, b):
            self.assertTrue(edits.generate(self.src,moves=[valid])["feasible"])
        for moves in ([a,b],[a,a],[b]*13):
            result = edits.generate(self.src,moves=moves)
            self.assertFalse(result["feasible"])
            self.assertFalse(result["floors"])
            self.assertEqual(result["issues"][0]["severity"], "critical")
        # A prior door shift can also give the partition enough space.
        wall = shift(0,"p4-5",100)
        with self.assertRaises(ValueError):
            edits._direct(self.base, [wall], self.rules, "fr")
        valid = edits._direct(self.base, [wall, shift(0,"d9",50)], self.rules, "fr")
        self.assertTrue(levels.aligned(valid))
        self.assertEqual(edits.options("Maison 4 niveaux"), dict(standard=None,compact=None,balanced=None))

    def test_english_and_complex_bathroom(self):
        en = edits.generate(brief("levels2_en"), "en", optimize=True)
        self.assertEqual(measured(en["floors"]), measured(self.balanced))
        self.assertIn("Partition", edits.handles(en["floors"][0],"en")[0]["label"])
        body = (brief("levels1").replace("Salle de bain avec WC 6,7 m²", "Salle de bain 5,2 m²\n- WC 2 m²")
                .replace("Dressing 5 m²", "Dressing 4,2 m²").replace("Cuisine ouverte", "Cuisine fermée"))
        result = edits.generate(body, optimize=True)
        self.assertTrue(levels.aligned(result["floors"]))
        self.assertTrue(edits.handles(result["floors"][1], floors=result["floors"]))

    def test_edited_serialized_plans_export_the_changed_geometry(self):
        revised = edits.generate(self.src, optimize=True, moves=[shift(0,"p4-5",50), shift(0,"hall",20)])
        floors = json.loads(json.dumps(revised["floors"]))
        self.assertTrue(levels.aligned(floors))
        self.assertEqual(len(PdfReader(BytesIO(plan_sheets.dossier(floors,"fr"))).pages),6)
        self.assertEqual(spatial_ifc.export(floors).count(b"=IFCBUILDINGSTOREY("),3)
        data = plan_sheets.export(floors[0],"fr","technique","dxf")
        doc = ezdxf.read(StringIO(data.decode()))
        self.assertFalse(doc.audit().errors)
        polylines = doc.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]')
        for pl, cell in zip(polylines, floors[0]["cells"], strict=True):
            self.assertTrue(Polygon(pl.get_points("xy")).equals(Polygon(cell["polygon"])))
        dims = doc.modelspace().query('DIMENSION[layer=="SMK-COTES"]')
        for actual, expected in zip(dims, floors[0]["dimensions"], strict=True):
            self.assertAlmostEqual(actual.get_measurement(), expected[2]-expected[1])
