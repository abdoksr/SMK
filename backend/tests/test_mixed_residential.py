"""Independent checks on synthetic mixed-house studies and actual CAD objects."""
from copy import deepcopy
from io import StringIO
from types import SimpleNamespace
import unittest

import ezdxf
from ezdxf.disassemble import recursive_decompose
from shapely import Polygon, box, union_all

from dining import dining_valid
import guide_files
from mixed_residential import _parking, _units, propose
from plan_quality import audit


def sketch(**options):
    inputs = dict(width=11,depth=11,court_width=3,court_depth=4,
                  profile=dict(reception="modern", kitchen="closed", privacy=True))
    return propose(**{**inputs, **options})


def reachable(plan, start):
    """Walk all interior openings except the locked dwelling entrances."""
    seen = {start}
    while True:
        count = len(seen)
        for o in plan["openings"]:
            if o["kind"] != "window" and not o.get("unit_access") and o["b"]:
                ends = {o["a"],o["b"]}
                if seen & ends:
                    seen.update(ends)
        if len(seen) == count:
            return seen


class MixedHomes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.two = sketch(width=8,depth=10,garage=2,start=1,
                         profile=dict(reception="moroccan",kitchen="courtyard"))
        cls.flats = sketch(units="flats")
        cls.duplex = sketch(units="duplex",side="right",balanced=True)

    def stacks(self, result):
        self.assertEqual(len(result["variants"]),3,result["issues"])
        for variant in result["variants"]:
            plans = variant["floors"]
            self.assertEqual(len(plans),4)
            self.assertEqual(len({tuple(p["level"]["stairs"]["box"]) for p in plans}),1)
            for p in plans:
                self.assertFalse([i for i in audit(p) if i["severity"]=="critical"])
                if any(c["role"]=="living" for c in p["cells"]):
                    self.assertTrue(dining_valid(p))
                parts = [Polygon(c["polygon"]) for c in p["cells"]]
                parts += [Polygon(w) for key in ("walls","partitions") for w in p["geometry"][key]]
                parts += [box(*o["box"]) for o in p["openings"] if o["kind"] != "open"]
                self.assertEqual(sum(z.area for z in parts),union_all(parts).area)
                self.assertEqual(union_all(parts).area,p["footprint_area"]*1e6)
            yield plans

    def test_single_and_double_straight_approach(self):
        for num,report in [(2,self.two),(1,sketch(start=1,garage=1,bedrooms=1,side="right",balanced=True))]:
            for ground,day,night,_ in self.stacks(report):
                street = [o for o in ground["openings"] if o["kind"]=="door" and o["box"][1]==0]
                ids = {c["role"]:c["number"] for c in ground["cells"]}
                self.assertEqual({o["a"] for o in street},{ids["garage"],ids["entry"]})
                self.assertNotIn(ids["garage"],reachable(ground,ids["entry"]))
                self.assertIn(ids["stairs"],reachable(ground,ids["entry"]))
                gate = next(o for o in street if o.get("vehicle_access"))
                cars = [Polygon(o["polygon"]) for o in ground["objects"] if o["kind"]=="car"]
                self.assertEqual(len(cars),num)
                self.assertGreaterEqual(gate["clear"],2600*num)
                self.assertEqual(gate["clear"],gate["box"][2]-gate["box"][0]-100)
                for i,car in enumerate(cars):
                    l,b,r,t = car.bounds
                    self.assertEqual((r-l,t-b),(1800,4200))
                    self.assertGreaterEqual(l-300,gate["box"][0]+50)
                    self.assertLessEqual(r+300,gate["box"][2]-50)
                    for j,other in enumerate(cars):
                        if i!=j:
                            self.assertLessEqual(box(l-300,0,r+300,t).intersection(other).area,0)
                self.assertTrue(any(c["role"]=="kitchen" for c in day["cells"]))
                self.assertTrue(any(c["role"]=="bedroom" for c in night["cells"]))

    def test_parking_does_not_trust_gate_metadata_or_ignore_obstacle(self):
        ground = deepcopy(self.two["variants"][0]["floors"][0])
        gate = next(o for o in ground["openings"] if o.get("vehicle_access"))
        gate["clear"] += 100
        with self.assertRaisesRegex(ValueError,"garage"):
            _parking(ground,2)
        gate["clear"] -= 100
        car = next(o for o in ground["objects"] if o["kind"]=="car")
        x = Polygon(car["polygon"]).centroid.x
        ground["objects"].append(dict(kind="storage",cell=car["cell"],polygon=list(box(x,250,x+80,450).exterior.coords)))
        with self.assertRaisesRegex(ValueError,"garage"):
            _parking(ground,2)

    def test_side_access_is_measured_even_when_vehicle_route_is_clear(self):
        p = deepcopy(self.two["variants"][0]["floors"][0])
        vehicle = next(o for o in p["objects"] if o["kind"]=="car")
        x,y,r,t = Polygon(vehicle["polygon"]).bounds
        # Both obstacles remain outside the 300 mm vehicle margins.
        # One is planned in the shared aisle, the other on the wall side.
        for a in (x-400,r+350):
            p["objects"].append(dict(kind="storage",cell=vehicle["cell"],
                                     polygon=list(box(a,y+2000,a+50,y+2200).exterior.coords)))
        with self.assertRaisesRegex(ValueError,"garage"):
            _parking(p,2)

    def test_no_gate_label_can_convert_a_window_into_a_vehicle_entrance(self):
        p = deepcopy(self.two["variants"][0]["floors"][0])
        gate = next(o for o in p["openings"] if o.get("vehicle_access"))
        gate["kind"] = "window"
        with self.assertRaisesRegex(ValueError,"garage"):
            _parking(p,2)

    def test_flats_never_share_habitable_rooms_or_bath(self):
        for report,skip in [(self.flats,0),
                            (sketch(units="flats",start=1,commercial=True,heights=(5.2,2.8,2.8)),1),
                            (sketch(units="flats",start=1,garage=1,side="right",balanced=True),1)]:
            for plans in self.stacks(report):
                self.assertEqual(len({p["quality"]["unit_id"] for p in plans[skip:3]}),3-skip)
                for p in plans[skip:3]:
                    doors = [o for o in p["openings"] if o.get("unit_access")]
                    self.assertEqual(len(doors),1)
                    inside = reachable(p,doors[0]["a"])
                    self.assertNotIn(p["level"]["stairs"]["cell"],inside)
                    self.assertTrue({"wc","bedroom","kitchen","living"} <=
                                    {c["role"] for c in p["cells"] if c["number"] in inside})
                    self.assertTrue({"bed","fridge","toilet","shower","dining_table"} <=
                                    {o["kind"] for o in p["objects"] if o["cell"] in inside})

    def test_private_stair_duplex_and_independent_ground_flat(self):
        for plans in self.stacks(self.duplex):
            self.assertEqual([p["quality"]["unit_id"] for p in plans[:3]],["A","B","B"])
            p = plans[0]
            doors = {o["unit_id"]:o for o in p["openings"] if o.get("unit_access")}
            self.assertEqual(set(doors),{"A","B"})
            public = reachable(p,next(c["number"] for c in p["cells"] if c["role"]=="entry"))
            self.assertIn(doors["A"]["b"],public)
            self.assertIn(doors["B"]["a"],public)
            self.assertNotIn(p["level"]["stairs"]["cell"],public)
            self.assertNotIn(p["level"]["stairs"]["cell"],reachable(p,doors["A"]["a"]))
            self.assertIn(p["level"]["stairs"]["cell"],reachable(p,doors["B"]["b"]))
            self.assertFalse(any(o.get("unit_access") for floor in plans[1:] for o in floor["openings"]))

    def test_bypass_private_door_is_rejected(self):
        floors = deepcopy(self.flats["variants"][0]["floors"])
        d = next(o for o in floors[1]["openings"] if o.get("unit_access"))
        floors[1]["openings"].append(dict(kind="open",a=d["a"],b=d["b"],clear=1200))
        with self.assertRaisesRegex(ValueError,"access"):
            _units(SimpleNamespace(units="flats",commercial=False),floors)

    def test_unsupported_combinations_never_drop_a_request(self):
        for request in [dict(garage=1,commercial=True,start=1),dict(garage=1,start=0),
                        dict(units="flats",bedrooms=2),dict(units="duplex",garage=1,start=1),
                        dict(units="flats",profile=dict(kitchen="courtyard")),
                        dict(garage=2,width=7.7,start=1),dict(garage=3,start=1)]:
            report = sketch(**request)
            self.assertFalse(report["feasible"],request)
            self.assertTrue(report["issues"],request)
            self.assertFalse(report["variants"],request)

    def test_large_wet_cores_gain_real_accessible_storage(self):
        for study in (sketch(width=9,depth=11,start=1,garage=1),
                      sketch(width=12,depth=12,start=1,commercial=True,units="flats",side="right"),
                      sketch(width=13,depth=12,units="flats",balanced=True)):
            for floors in self.stacks(study):
                wet = []
                for p in floors[:3]:
                    wc = next(c for c in p["cells"] if c["role"]=="wc")
                    wet.append(Polygon(wc["polygon"]))
                    self.assertEqual(wet[-1].area,5940000)
                    self.assertEqual(p["quality"]["wet_room_m2"],5.94)
                    if p["court_mm"]:
                        self.assertTrue(any(o["a"]==wc["number"] and o["kind"]=="window" for o in p["openings"]))
                    stores = [c["number"] for c in p["cells"] if c["role"]=="storage"]
                    self.assertTrue(stores)
                    for n in stores:
                        self.assertTrue(any(o["cell"]==n and o["kind"] in ("storage","wardrobe") for o in p["objects"]))
                        self.assertTrue(any(o["a"]==n and o["kind"]=="door" and o["clear"]>=800 for o in p["openings"]))
                self.assertTrue(wet[0].equals(wet[1]) and wet[0].equals(wet[2]))
                laundry = next(c for c in floors[-1]["cells"] if c["role"]=="laundry")
                self.assertGreater(Polygon(laundry["polygon"]).intersection(wet[0]).area,0)
                self.assertAlmostEqual(laundry["area"],9,places=2)

    def test_narrow_frontage_independent_units_explained(self):
        report = sketch(width=8,units="flats")
        self.assertFalse(report["feasible"])
        self.assertIn("indépendants",report["issues"][0])
        self.assertIn("10.7",report["issues"][0])

    def test_vehicles_export_as_drawn_not_just_counts(self):
        floor = self.two["variants"][0]["floors"][0]
        drawing = ezdxf.read(StringIO(guide_files.dxf(floor).decode("utf-8")))
        self.assertFalse(drawing.audit().errors)
        self.assertEqual(drawing.header["$INSUNITS"],4)
        parts = recursive_decompose(drawing.modelspace().query('*[layer=="SMK-MOBILIER"]'))
        contours = [Polygon(e.get_points("xy")) for e in parts if e.dxftype()=="LWPOLYLINE" and len(e)>=4]
        for car in [o for o in floor["objects"] if o["kind"]=="car"]:
            self.assertTrue(any(Polygon(car["polygon"]).equals(region) for region in contours))
        self.assertTrue(guide_files.pdf(floor).startswith(b"%PDF"))
        self.assertIn("<svg",guide_files.svg(floor))
