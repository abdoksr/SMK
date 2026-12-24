"""Independent synthetic footprints: tests inject errors, never use stored data."""
from copy import deepcopy
import json
import unittest

from plan_quality import audit


def rect(x, y, right, top):
    return [(x, y), (right, y), (right, top), (x, top)]


def fixture():
    return {
        "width": 6.3, "depth": 3.5, "area": 17.98,
        "envelope": dict(width=6.3, depth=3.5, wall=.2, partition=.1, min_door=.8),
        "cells": [
            dict(number=1, role="entry", name="Entrée", requested=9.3, area_mm2=9300000,
                 polygon=rect(200, 200, 3200, 3300)),
            dict(number=2, role="bedroom", name="Chambre", requested=8.68, area_mm2=8680000,
                 polygon=rect(3300, 200, 6100, 3300)),
        ],
        "geometry": dict(
            walls=[rect(0, 0, 6300, 200), rect(0, 200, 200, 3300), rect(6100, 200, 6300, 1200),
                   rect(6100, 2300, 6300, 3300), rect(0, 3300, 1200, 3500), rect(2200, 3300, 6300, 3500)],
            partitions=[rect(3200, 200, 3300, 1300), rect(3200, 2200, 3300, 3300)]),
        "openings": [
            dict(kind="door", a=0, b=1, box=[1200, 3300, 2200, 3500], clear=900,
                 sliding=False, swing=[(1250, 3300), (1250, 2400), (2150, 3300)]),
            dict(kind="door", a=1, b=2, box=[3200, 1300, 3300, 2200], clear=800, sliding=True, swing=[]),
            dict(kind="window", a=2, b=0, box=[6100, 1200, 6300, 2300], clear=1100),
        ],
        "objects": [dict(cell=2, kind="bed", polygon=rect(4500, 200, 5900, 2100))],
    }


class GeometryAudit(unittest.TestCase):
    def setUp(self):
        self.p = fixture()

    def check(self, code):
        issues = audit(self.p)
        for issue in issues:
            self.assertEqual(set(issue), {"id", "severity", "location", "message", "suggestion"})
            self.assertTrue(all(issue.values()))
        self.assertIn(code, {f["id"] for f in issues if f["severity"] == "critical"}, issues)

    def test_valid_plan_exactly_800_no_mutation(self):
        original = deepcopy(self.p)
        self.assertEqual(audit(self.p), [])
        self.assertEqual(original, self.p)
        self.assertEqual(audit(json.loads(json.dumps(self.p)), "en"), [])

    def test_five_percent_inclusive_without_rounding(self):
        self.p["cells"][1]["requested"] = 8.68 / .95
        self.assertEqual(audit(self.p), [])
        self.p["cells"][1]["requested"] += .000001
        self.check("AREA_TOLERANCE")

    def test_reported_area_is_not_trusted(self):
        self.p["cells"][0]["area_mm2"] -= 1
        self.check("AREA_MISMATCH")
        self.p["area"] = 18
        self.check("TOTAL_AREA")

    def test_invalid_geometry_is_critical(self):
        for polygon in ([], [(0, 0), (1, 1), (1, 0), (0, 1)], [(1, 1)]*3):
            self.p["cells"][0]["polygon"] = polygon
            self.check("INVALID_POLYGON")
        for invalid in (float("nan"), float("inf"), None, 0, -1, 6300):
            self.p["width"] = invalid
            self.check("INVALID_MODEL")

    def test_inject_overflow_and_room_overlap(self):
        self.p["cells"][0]["polygon"] = rect(-10, 200, 3450, 3300)
        self.check("OVERLAP")
        self.check("OUTSIDE")
        self.check("COVERAGE")

    def test_wall_duplicate_and_gap(self):
        walls = self.p["geometry"]["walls"]
        walls.append(list(reversed(walls[2])))
        self.check("DUPLICATE_WALL")
        walls.pop()
        walls.pop()
        self.check("COVERAGE")

    def test_partition_thickness(self):
        self.p["geometry"]["partitions"][0] = rect(3200, 200, 3299, 1300)
        self.check("PARTITION_THICKNESS")

    def test_forged_clearance_after_door_frame_deduction(self):
        self.p["openings"][1]["box"][3] -= 1
        self.check("DOOR_WIDTH")
        self.check("UNREACHABLE")
        self.p = fixture()
        self.p["envelope"]["min_door"] = .9
        self.check("DOOR_WIDTH")

    def test_misplaced_aperture_does_not_connect_rooms(self):
        self.p["openings"][1]["box"] = [3210, 1300, 3310, 2200]
        self.check("OPENING_POSITION")
        self.check("UNREACHABLE")
        self.p["openings"][2]["a"] = 1
        self.check("NIGHT_WINDOW")

    def test_entry_missing_and_furniture_across_swing(self):
        self.p["objects"].append(dict(cell=1, kind="wardrobe", polygon=rect(1100, 2500, 1500, 3200)))
        self.check("SWING_COLLISION")
        self.p["openings"].pop(0)
        self.check("NO_ENTRANCE")

    def test_clear_graph_but_narrow_physical_route(self):
        # Keep the doors and all adjacencies intact. Only the 799 mm path is too narrow.
        self.p["objects"].append(dict(cell=1, kind="wardrobe", polygon=rect(2220, 999, 2300, 3300)))
        self.check("UNREACHABLE")
        self.p["objects"][-1]["polygon"] = rect(2220, 1000, 2300, 3300)
        self.assertEqual(audit(self.p), [])

    def test_furniture_collision_and_room_ownership(self):
        self.p["objects"].append(dict(cell=2, kind="basin", polygon=rect(5000, 1600, 5400, 2000)))
        self.check("COLLISION")
        self.p["objects"][-1]["cell"] = 1
        self.check("OBJECT_OUTSIDE")

    def test_undeclared_shared_edge_and_short_open_segments(self):
        self.p["cells"][1].update(polygon=rect(3200, 200, 6100, 3300), requested=8.99, area_mm2=8990000)
        self.p["area"] = 18.29
        self.p["geometry"]["partitions"] = []
        self.p["openings"].pop(1)
        self.check("MISSING_BOUNDARY")
        for lo, hi in ((200, 350), (350, 3300)):
            self.p["openings"].append(dict(kind="open", a=1, b=2, box=[3200, lo, 3200, hi]))
        self.assertEqual(audit(self.p), [])

        self.p["openings"].append(dict(kind="open", a=2, b=1, box=[3200, 250, 3200, 500]))
        self.check("DUPLICATE_BOUNDARY")

    def test_sleeping_area_needs_a_nearby_exterior_window(self):
        self.p["cells"][1]["role"] = "living"
        self.p["objects"][0]["polygon"] = rect(3350, 200, 3550, 1050)
        self.check("BED_WINDOW")
        self.p["openings"].pop()
        self.check("NIGHT_WINDOW")

    def test_shower_against_window_and_near_window_warning(self):
        self.p["cells"][1]["role"] = "bath"
        self.p["objects"] = [dict(cell=2, kind="shower", polygon=rect(5200, 1300, 6100, 2200))]
        self.check("SHOWER_WINDOW")
        self.p["objects"][0]["polygon"] = rect(5100, 1300, 6000, 2200)
        issues = audit(self.p, lang="en")
        self.assertEqual([i["severity"] for i in issues], ["warning"])
        self.assertIn("window", issues[0]["message"])
