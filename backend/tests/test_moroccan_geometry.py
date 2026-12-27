"""Physical checks on anonymous guided homes, including reflected layouts."""
from copy import deepcopy
from io import StringIO
import unittest

import ezdxf
from shapely import Polygon, box, union_all

import guide_files
from ezdxf.disassemble import recursive_decompose
from dining import dining_valid
from plan_quality import audit
from residential_geometry import _screened
from stepped_levels import propose


def study(reception="both", kitchen="courtyard", **opts):
    settings = dict(width=8, depth=10, court_width=3, court_depth=4,
                    profile=dict(reception=reception, kitchen=kitchen, privacy=True))
    return propose(**{**settings, **opts})


class MoroccanStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = study()

    def test_side_and_level_stack(self):
        for result, xmin in ((self.home, 0), (study(side="right", balanced=True), 5000)):
            self.assertEqual(len(result["variants"]), 3, result["issues"])
            for option in result["variants"]:
                ground, first, second, roof = option["floors"]
                self.assertTrue(option["residential"]["entrance_screened"])
                self.assertTrue(option["residential"]["family_room"])
                self.assertTrue(dining_valid(ground))
                self.assertEqual(sum(c["role"] == "family" for f in (first, second)
                                     for c in f["cells"]), 1)
                for floor in (ground, first, second, roof):
                    self.assertFalse([f for f in audit(floor) if f["severity"] == "critical"])
                    self.assertEqual(floor["court_mm"], [xmin, 6000, xmin+3000, 10000])
                    if floor is not ground:
                        self.assertFalse(any(o.get("court_access") for o in floor["openings"]))
                ids = {c["role"]: c["number"] for c in ground["cells"]}
                direct = [o for o in ground["openings"] if o.get("court_access")]
                self.assertEqual({o["a"] for o in direct}, {ids["kitchen"], ids["corridor"]})
                self.assertTrue(all(o["b"] == 0 and o["kind"] == "door" and o["clear"] >= 800
                                    and o["box"][3] == 6000 for o in direct))
                shapes = {c["role"]: Polygon(c["polygon"]) for c in ground["cells"]}
                self.assertEqual(shapes["kitchen"].distance(shapes["living"]), 100)
                self.assertTrue(any(o["kind"] == "door" and o["a"] == ids["kitchen"]
                                    and o["b"] == ids["corridor"] for o in ground["openings"]))

    def test_readback_rejects_missing_entry_screen(self):
        p = deepcopy(self.home["variants"][0]["floors"][0])
        self.assertTrue(_screened(p))
        p["geometry"]["partitions"] = []
        self.assertFalse(_screened(p))

    def test_export_contains_seating_in_the_same_position(self):
        ground = self.home["variants"][0]["floors"][0]
        seats = [Polygon(o["polygon"]) for o in ground["objects"] if o["kind"] == "sofa"]
        self.assertEqual(len(seats), 2)
        self.assertEqual(seats[0].intersection(seats[1]).length, 700)
        self.assertEqual(union_all(seats).area / 700,
                         self.home["variants"][0]["residential"]["sedari_length_mm"])
        self.assertFalse(any(s.intersects(box(*o["box"])) for s in seats for o in ground["openings"]))
        dxf = ezdxf.read(StringIO(guide_files.dxf(ground).decode("utf-8")))
        self.assertFalse(dxf.audit().errors)
        self.assertEqual(dxf.header["$INSUNITS"], 4)
        strokes = recursive_decompose(dxf.modelspace().query('*[layer=="SMK-MOBILIER"]'))
        furniture = [Polygon(e.get_points("xy")) for e in strokes
                     if e.dxftype() == "LWPOLYLINE" and len(e) >= 4]
        for seat in seats:
            self.assertTrue(any(seat.equals(region) for region in furniture))
        self.assertTrue(guide_files.pdf(ground).startswith(b"%PDF"))
        self.assertIn("Salon marocain", guide_files.svg(ground))

    def test_open_and_closed_draw_different_boundaries(self):
        for kitchen in ("closed", "open"):
            result = study("modern", kitchen, bedrooms=4)
            self.assertEqual(len(result["variants"]), 3, result["issues"])
            for variant in result["variants"]:
                data = variant["residential"]
                self.assertEqual(data["sedari_length_mm"], 0)
                self.assertEqual(data["kitchen_closed"], kitchen == "closed")
                self.assertFalse(data["kitchen_court_door"])
                p = variant["floors"][0]
                nodes = {c["number"] for c in p["cells"] if c["role"] in ("living", "kitchen")}
                self.assertEqual(any(o["kind"] == "open" and {o["a"], o["b"]} == nodes
                                     for o in p["openings"]), kitchen == "open")

    def test_partial_kitchen_partition_has_a_clear_passage_between_two_walls(self):
        for balanced in (True, False):
            result = study(kitchen="semi", balanced=balanced)
            self.assertEqual(len(result["variants"]), 3, result["issues"])
            spans = []
            hall_routes = set()
            for option in result["variants"]:
                details = option["residential"]
                self.assertFalse(details["kitchen_closed"])
                self.assertEqual(details["kitchen"], "semi")
                p = option["floors"][0]
                rooms = {c["role"]: Polygon(c["polygon"]) for c in p["cells"]}
                kitchen, day = rooms["kitchen"], rooms["living"]
                roles = {c["number"]: c["role"] for c in p["cells"]}
                hall_routes.add(tuple(o["kind"] for o in p["openings"]
                                      if {roles.get(o["a"]), roles.get(o["b"])} == {"kitchen","corridor"}))
                gap = kitchen.boundary.intersection(day.boundary)
                spans.append(gap.length)
                self.assertEqual(gap.length, details["kitchen_opening_mm"])
                # Check the actual two wall segments, independent of metadata.
                shared = [Polygon(w) for w in p["geometry"]["partitions"]
                          if Polygon(w).intersection(day.boundary).length > 500 and
                          Polygon(w).intersection(kitchen.boundary).length > 500]
                self.assertEqual(len(shared), 2)
                self.assertEqual(shared[0].distance(shared[1]), gap.length)
                self.assertTrue(dining_valid(p))
                self.assertFalse([f for f in audit(p) if f["severity"] == "critical"])
            self.assertEqual(sorted(spans), [1000, 1200, 1500])
            self.assertEqual(hall_routes, {(), ("door",), ("open",)})

    def test_mixed_uses_keep_separate_street_doors(self):
        report = study(commercial=True, start=1, bedrooms=1, heights=(5.2, 2.6, 2.6), lang="en")
        self.assertEqual(len(report["variants"]), 3, report["issues"])
        for option in report["variants"]:
            self.assertTrue(option["residential"]["shop_independent_entry"])
            self.assertTrue(option["residential"]["kitchen_court_door"])
            self.assertTrue(any(o.get("court_access") for o in option["floors"][1]["openings"]))

    def test_refuse_without_sacrificing_rooms_or_access(self):
        for bad, reason in (({"bedrooms": 4}, "familial"), ({"start": 1}, "niveau"),
                            ({"court_width": 2.2}, "deux accès"), ({"kitchen": "other"}, "choix"),
                            ({"profile": {"privacy": "no"}}, "choix")):
            result = study(**bad)
            self.assertEqual(result["variants"], [])
            self.assertIn(reason, result["issues"][0])


if __name__ == "__main__":
    unittest.main()
