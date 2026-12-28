"""P20 parametric geometry, in millimetres. Synthetic cases only."""
from math import atan2, degrees, dist, pi
import unittest

from shapely import LineString, Point, Polygon, box

from stair_design import compare


BASE = dict(width=5800, depth=5800, height=3000, flight=1000, going=280,
            gap=100, slab=180, guard=1000, clearance=2100)


def study(**options):
    return {row["kind"]: row for row in compare({**BASE, **options})}


class StairDesign(unittest.TestCase):
    def test_replay_and_modes(self):
        standard = compare(BASE)
        for mode in ("standard", "balanced"):
            spec = dict(BASE, mode=mode)
            rows = compare(spec)
            self.assertEqual(spec, dict(BASE, mode=mode))
            self.assertEqual(rows, compare(spec))
            self.assertEqual({o["kind"] for o in rows}, {"straight", "l", "u", "winder", "spiral"})
            self.assertTrue(all(o["ok"] for o in rows))
            scores = [o["score"] for o in rows]
            self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertNotEqual(scores, [o["score"] for o in standard])

    def test_treads_and_developed_section(self):
        for mode in ("standard", "balanced"):
            for o in compare(dict(BASE, mode=mode)):
                with self.subTest(mode=mode, kind=o["kind"]):
                    n = o["risers"]
                    self.assertEqual(len(o["steps"]), n-1)
                    self.assertEqual(o["rise"], BASE["height"]/n)
                    self.assertEqual(o["going"], BASE["going"])
                    self.assertEqual(o["pitch"], degrees(atan2(o["rise"], o["going"])))
                    self.assertEqual(o["critical"], [0, 0])
                    self.assertEqual(o["clearance"], BASE["height"]-BASE["slab"])
                    self.assertEqual(o["opening"][:2], [0, 0])
                    self.assertAlmostEqual(o["opening"][2], o["width"], places=5)
                    self.assertAlmostEqual(o["opening"][3], o["depth"], places=5)
                    bounds = box(0, 0, o["width"], o["depth"])
                    polygons, developed = [], 0
                    for i, step in enumerate(o["steps"], 1):
                        self.assertEqual(step["number"], i)
                        self.assertAlmostEqual(step["z"], i*o["rise"])
                        shape = Polygon(step["polygon"])
                        self.assertTrue(shape.is_valid and shape.area > 0)
                        self.assertTrue(shape.contains(Point(step["label"])))
                        self.assertTrue(bounds.covers(shape))
                        self.assertTrue(all(shape.intersection(p).area < .001 for p in polygons))
                        polygons.append(shape)
                        walk = LineString(step["walk"])
                        self.assertLess(walk.difference(shape).length, .001)
                        nose = LineString(step["nose"])
                        self.assertGreaterEqual(nose.length, o["flight"]-.001)
                        self.assertLess(nose.distance(Point(step["walk"][0])), .001)
                        if i < n-1:
                            self.assertEqual(step["walk"][-1], o["steps"][i]["walk"][0])
                        else:
                            self.assertLess(LineString(o["exit"]).distance(Point(step["walk"][-1])), .001)
                        if not step["landing"]:
                            self.assertAlmostEqual(walk.length, BASE["going"], delta=.02)
                        developed += walk.length
                    self.assertAlmostEqual(developed, o["walk_length"])

    def test_photo_quarter_landing_at_half_height(self):
        o = study(width=3960, depth=3960, flight=1500, going=250, height=3150,
                  risers=18, landing=1960)["l"]
        self.assertEqual((o["width"], o["depth"], o["rise"]), (3960, 3960, 175))
        self.assertEqual([s["number"] for s in o["steps"] if s["landing"]], [9])
        self.assertEqual(o["steps"][8]["z"], 1575)
        self.assertEqual(o["steps"][8]["walk"], [(750, 2000), (750, 3210), (1960, 3210)])
        self.assertEqual(o["exit"], [(3960, 3960), (3960, 2460)])

    def test_asymmetric_reservation_changes_split_only(self):
        o = study(width=2680, depth=3800, risers=18)["l"]
        self.assertEqual([s["number"] for s in o["steps"] if s["landing"]], [11])
        self.assertEqual((o["risers"], o["going"], o["width"], o["depth"]),
                         (18, 280, 2680, 3800))

    def test_existing_dogleg_keeps_approach(self):
        o = study(width=2100, depth=4000, risers=18, landing=1660)["u"]
        self.assertEqual((o["width"], o["depth"]), (2100, 3900))
        self.assertEqual(o["steps"][0]["nose"], [(0, 0), (1000, 0)])
        self.assertEqual(o["exit"], [(2100, 0), (1100, 0)])
        odd = study(width=2100, depth=4000, risers=17, landing=1660)["u"]
        self.assertEqual(odd["exit"], o["exit"])
        self.assertEqual(odd["steps"][0]["nose"], [(0, 280), (1000, 280)])

    def test_no_implicit_rotation_or_going_reduction(self):
        self.assertEqual(study(depth=4760, risers=18)["straight"]["depth"], 4760)
        o = study(depth=4759, risers=18)["straight"]
        self.assertFalse(o["ok"])
        self.assertNotIn("steps", o)
        self.assertIn("4760", o["reasons"][0])

    def test_handedness_mirrors_all_geometry(self):
        right, left = study(turn="right"), study(turn="left")
        for kind, a in right.items():
            b = left[kind]
            self.assertEqual(a["width"], b["width"])
            def mirror(p, q):
                self.assertAlmostEqual(p[0]+q[0], a["width"], places=5)
                self.assertEqual(p[1], q[1])
            for s, t in zip(a["steps"], b["steps"]):
                mirror(s["label"], t["label"])
                for key in ("walk", "polygon", "nose"):
                    for p, q in zip(s[key], t[key]):
                        mirror(p, q)
            for p, q in zip(a["exit"], b["exit"]):
                mirror(p, q)

    def test_progressive_winder_starts_on_the_straight(self):
        o = study()["winder"]
        noses = [s["nose"] for s in o["steps"]]+[o["exit"]]
        angles = [degrees(atan2(a[1]-b[1], b[0]-a[0])) for a, b in noses]
        self.assertEqual((angles[0], angles[-1]), (0, 90))
        self.assertEqual(angles, sorted(angles))
        self.assertGreater(len(set(angles)), 5)
        self.assertTrue(any(a[0] == 0 and b[0] == o["flight"] and a[1] != b[1] for a, b in noses))
        self.assertTrue(all(dist(a[1], b[1]) > 0 for a, b in zip(noses, noses[1:])))
        self.assertTrue(any(len(s["walk"]) > 2 for s in o["steps"]))

    def test_spiral_diameter_and_sweep(self):
        for gap in (50, 1900):
            o = study(gap=gap)["spiral"]
            self.assertGreaterEqual(o["gap"], gap)
            self.assertEqual(o["width"], o["depth"])
            self.assertAlmostEqual(o["gap"]+2*o["flight"], o["width"])
            radius = (o["gap"]+o["flight"])/2
            self.assertLess((o["risers"]-1)*o["going"]/radius, 2*pi)
            self.assertGreaterEqual(o["going"]*o["gap"]/(2*radius), 70-.001)

    def test_opening_extent_and_approach(self):
        o = study(risers=18, opening_width=999, opening_depth=4760)["straight"]
        self.assertFalse(o["ok"])
        self.assertIn("17", o["reasons"][0])
        o = study(risers=18, opening_width=1020, opening_depth=4800)["straight"]
        self.assertEqual(o["opening"], [0, 0, 1000, 4760])
        self.assertTrue(any("Raccord" in s for s in o["notes"]))
        self.assertFalse(study(clearance=2821)["straight"]["ok"])
        self.assertTrue(study(clearance=2820)["straight"]["ok"])

    def test_partial_spiral_opening_measured_off_axis(self):
        # The opening misses the outer tip of exactly the first tread.
        kw = dict(height=2500, flight=1500, going=250, gap=2000, risers=14,
                  opening_width=5000, opening_depth=5100)
        o = study(**kw, clearance=2141)["spiral"]
        self.assertAlmostEqual(o["clearance"], 2500-180-2500/14, places=5)
        self.assertEqual(o["critical"], [0, 2500/14])
        self.assertFalse(study(**kw, clearance=2142)["spiral"]["ok"])

    def test_explained_refusals(self):
        for changes in (dict(risers=10), dict(risers=42), dict(width=800, depth=800),
                        dict(opening_depth=1500), dict(opening_width=6000, opening_depth=5000)):
            for o in compare(dict(BASE, **changes)):
                self.assertFalse(o["ok"])
                self.assertTrue(o["reasons"])
                self.assertNotIn("steps", o)
        self.assertIn("Riser", study(risers=10, lang="en")["straight"]["reasons"][0])
