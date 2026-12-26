"""Independent measurements of hypothetical stepped houses. No lot records."""
from copy import deepcopy
from io import StringIO
import json
import unittest

import ezdxf
from shapely import Polygon, box, union_all

import architecture_files
from dining import dining_valid
from plan_quality import audit
from stepped_levels import propose


def study(**settings):
    options = dict(width=8, depth=10, court_width=3, court_depth=4, heights=(2.55, 2.55, 2.55))
    return propose(**{**options, **settings})


class SteppedLevels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = study()
        cls.mixed = study(commercial=True, start=1, side="right", heights=(5.2, 2.5, 2.5), balanced=True)

    def assert_stack(self, report, court, start, elevations, count):
        self.assertTrue(report["feasible"], report["issues"])
        self.assertEqual([v["id"] for v in report["variants"]], ["A", "B", "C"])
        self.assertEqual(len({json.dumps([f["cells"] for f in v["floors"]]) for v in report["variants"]}), 3)
        for variant in report["variants"]:
            floors = variant["floors"]
            self.assertEqual([p["elevation_mm"] for p in floors], elevations)
            self.assertEqual(sum(c["role"] == "bedroom" for p in floors for c in p["cells"]), count)
            self.assertEqual(sum(c["role"] == "living" for p in floors for c in p["cells"]), 1)
            core = None
            for i, p in enumerate(floors):
                self.assertEqual(audit(p), [])
                self.assertEqual(p["court_mm"], court if i >= start else None)
                self.assertEqual(p["level"]["index"], i)
                self.assertEqual(sum(bool(o.get("court_access")) for o in p["openings"]), int(i == start))
                self.assertTrue(all(o["clear"] >= 800 for o in p["openings"] if o["kind"] == "door"))
                street = [o for o in p["openings"] if o["kind"] == "door" and o["box"][1] == 0]
                self.assertEqual(len(street), (2 if start else 1) if i == 0 else 0)
                cells = [Polygon(c["polygon"]) for c in p["cells"]]
                walls = [Polygon(points) for k in ("walls", "partitions") for points in p["geometry"][k]]
                cuts = [box(*o["box"]) for o in p["openings"] if o["kind"] != "open"]
                outer = box(0, 0, p["width"]*1000, p["depth"]*1000)
                if i >= start:
                    outer = outer.difference(box(*court))
                self.assertTrue(outer.equals(union_all(cells+walls+cuts)))
                self.assertEqual(outer.area/1e6, p["footprint_area"])
                for c, shape in zip(p["cells"], cells):
                    self.assertEqual(c["area_mm2"], shape.area)
                    self.assertEqual(c["automatic"], c["role"] != "laundry")
                    if c["role"] == "stairs":
                        core = shape if core is None else core
                        self.assertTrue(core.equals(shape))
                    if c["role"] == "living":
                        self.assertTrue(dining_valid(p))
                    if c["role"] == "laundry":
                        self.assertEqual(c["area"], 9)
                        self.assertEqual(c["requested"], 9)
                if i == 3:
                    self.assertLess(p["covered_area"], p["footprint_area"])
                    self.assertGreater(p["outdoor"], 0)
                    self.assertTrue(any(c["role"] == "terrace" for c in p["cells"]))
                else:
                    self.assertEqual(p["wc_clearance_mm"], 800)
                    self.assertTrue(any(o["kind"] == "toilet" for o in p["objects"]))
                    stair = p["level"]["stairs"]
                    self.assertAlmostEqual(stair["rise_mm"]*stair["risers"], p["height_mm"], delta=.03)
                    self.assertGreaterEqual(stair["landing_mm"], 1000)
                    self.assertEqual(stair["flight_width_mm"], 1000)

    def test_home_rear_left_at_grade(self):
        self.assert_stack(self.home, [0, 6000, 3000, 10000], 0, [0, 2550, 5100, 7650], 3)

    def test_separate_shop_access_double_height_and_void_from_level_one(self):
        self.assert_stack(self.mixed, [5000, 6000, 8000, 10000], 1, [0, 5200, 7700, 10200], 2)
        for variant in self.mixed["variants"]:
            self.assertTrue(any("Mezzanine" in w for w in variant["warnings"]))
            ground = variant["floors"][0]
            roles = {c["number"]: c["role"] for c in ground["cells"]}
            self.assertEqual(ground["level"]["stairs"]["flight_count"], 4)
            self.assertEqual(ground["level"]["stairs"]["intermediate_landing_mm"], 2600)
            for op in ground["openings"]:
                if op["b"] and roles[op["a"]] == "retail":
                    self.assertNotIn(roles[op["b"]], ("entry", "corridor", "stairs"))

    def test_reproducible_other_dimensions_and_compact_mode(self):
        self.assertEqual(json.loads(json.dumps(self.home, allow_nan=False)), json.loads(json.dumps(study())))
        self.assert_stack(study(width=8.5, depth=11, court_width=3.4, court_depth=4.4, bedrooms=4,
                                balanced=True, lang="en"), [0, 6600, 3400, 11000], 0, [0, 2550, 5100, 7650], 4)
        compact = study(balanced=True)
        self.assertGreater(compact["variants"][0]["usable_area"], 0)
        self.assertLess(compact["variants"][0]["floors"][0]["level"]["landing_depth_mm"],
                        self.home["variants"][0]["floors"][0]["level"]["landing_depth_mm"])

    def test_distinct_kitchen_routes_not_just_split_ratios(self):
        for report, day_level in ((self.home, 0), (self.mixed, 1)):
            routes = set()
            for v in report["variants"]:
                level = v["floors"][day_level]
                role = {c["number"]: c["role"] for c in level["cells"]}
                links = set()
                for op in level["openings"]:
                    if op["a"] and op["b"]:
                        ends = {role[op["a"]], role[op["b"]]}
                        if "kitchen" in ends:
                            links.add((next(iter(ends-{"kitchen"})), op["kind"]))
                self.assertIn(("living", "open"), links)
                routes.add(frozenset(links))
            self.assertEqual(len(routes), 3)

    def test_landing_reaches_short_court_without_shortening_the_stair(self):
        report = study(court_depth=3, heights=(2.85, 2.7, 3.1), side="right")
        self.assert_stack(report, [5000, 7000, 8000, 10000], 0, [0, 2850, 5550, 8650], 3)
        p = report["variants"][0]["floors"][0]
        self.assertEqual(next(o["box"][3] for o in p["openings"] if o.get("court_access")), 7000)
        self.assertLess(p["level"]["stairs"]["box"][1], 7000-200)

    def test_bad_dimensions_or_partial_fit_never_return_a_floor(self):
        for invalid in (dict(width=6), dict(court_depth=9), dict(court_width=8),
                        dict(wall="20 cm"), dict(partition=float("nan")), dict(start=2),
                        dict(bedrooms=5), dict(commercial=True, start=0), dict(side="unknown"),
                        dict(laundry=45), dict(heights=[3, 3]), dict(heights=[3, 8, 3])):
            with self.subTest(invalid=invalid):
                report = study(**invalid)
                self.assertFalse(report["feasible"])
                self.assertTrue(report["issues"])
                self.assertEqual(report["variants"], [])

    def test_no_false_access_from_the_court_or_roof(self):
        home = deepcopy(self.home["variants"][0]["floors"][0])
        home["openings"] = [o for o in home["openings"] if o["box"][1] != 0 or o["kind"] != "door"]
        self.assertIn("NO_ENTRANCE", [i["id"] for i in audit(home)])
        roof = deepcopy(self.mixed["variants"][0]["floors"][3])
        roof["level"]["stairs"]["down"] = False
        self.assertIn("INVALID_MODEL", [i["id"] for i in audit(roof)])
        level = deepcopy(self.mixed["variants"][0]["floors"][1])
        del level["court_mm"]
        self.assertIn("INVALID_MODEL", [i["id"] for i in audit(level)])

    def test_pdf_and_dxf_round_trip_including_roof(self):
        for floor in self.home["variants"][0]["floors"]:
            self.assertTrue(architecture_files.pdf(floor, "fr").startswith(b"%PDF"))
            data = architecture_files.dxf(floor, "fr")
            drawing = ezdxf.read(StringIO(data.decode("utf-8")))
            self.assertEqual(drawing.header["$INSUNITS"], 4)
            contours = list(drawing.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]'))
            self.assertEqual(len(contours), len(floor["cells"]))
            self.assertTrue(all(s.closed for s in contours))
            self.assertEqual(sorted(Polygon(s.get_points("xy")).area for s in contours),
                             sorted(c["area_mm2"] for c in floor["cells"]))

    def test_p12_reclaimed_circulation_and_wet_core_real_geometry(self):
        """Do not count fictitious areas: check the underlying room polygons."""
        for balanced in (False,True):
            report = study(balanced=balanced)
            self.assert_stack(report, [0,6000,3000,10000],0,[0,2550,5100,7650],3)
            for index,variant in enumerate(report["variants"]):
                gained = 0
                for i,plan in enumerate(variant["floors"][:3]):
                    cells = {c["number"]:c for c in plan["cells"]}
                    wet = sum(Polygon(c["polygon"]).area/1e6 for c in cells.values() if c["role"]=="wc")
                    storage = sum(Polygon(c["polygon"]).area/1e6 for c in cells.values() if c["role"]=="storage")
                    landing = sum(Polygon(c["polygon"]).area/1e6 for c in cells.values() if c["role"]=="corridor")
                    self.assertLess(wet,7.0)
                    self.assertGreater(storage,2.0)
                    self.assertAlmostEqual(plan["quality"]["wet_room_m2"],wet,delta=.00501)
                    self.assertAlmostEqual(plan["quality"]["storage_m2"],storage,delta=.00501)
                    self.assertAlmostEqual(plan["quality"]["landing_m2"],landing,delta=.00501)
                    self.assertEqual(plan["quality"]["court_window_rooms"].count("Salle d’eau + WC"),1)
                    windows=[o for o in plan["openings"] if o["kind"]=="window" and o["box"][3]==6000
                             and 0<=o["box"][0]<o["box"][2]<=3000]
                    if not (index==2 and i==0):
                        self.assertLess(landing,7)
                        self.assertEqual(len(windows),1)
                    for o in windows:
                        gained += 1
                        self.assertIn(cells[o["a"]]["role"],("living","kitchen","bedroom","family","office"))
                        x,y,r,_=o["box"]
                        zone=box((x+r)/2-400,y-800,(x+r)/2+400,y)
                        self.assertTrue(Polygon(cells[o["a"]]["polygon"]).covers(zone))
                        self.assertFalse(any(zone.intersection(Polygon(obj["polygon"])).area>1
                                             for obj in plan["objects"]))
                self.assertGreaterEqual(gained,2)

    def test_p12_section_height_chain_uses_confirmed_stair_dimensions(self):
        for report in (self.home,self.mixed):
            for v in report["variants"]:
                section=v["section"]
                self.assertEqual(len(section),4)
                self.assertEqual(section[0]["base_mm"],0)
                for i,(p,s) in enumerate(zip(v["floors"],section)):
                    self.assertEqual(s["top_mm"]-s["base_mm"],p["height_mm"])
                    self.assertEqual(s["base_mm"],p["elevation_mm"])
                    self.assertEqual(s["court_open"],bool(p["court_mm"]))
                    if i<3:
                        self.assertEqual(s["top_mm"],section[i+1]["base_mm"])
                        self.assertAlmostEqual(s["rise_mm"]*s["risers"],p["height_mm"],delta=.03)
                    else:
                        self.assertEqual(s["risers"],0)
                        self.assertIsNone(s["rise_mm"])
