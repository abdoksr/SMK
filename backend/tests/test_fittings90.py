"""Re-read the physical strokes after each studio preference is applied."""
from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from shapely import Polygon, box

import audit_openings
import bim_geometry
import fittings90
import level_edits
import site_review
from studio_plan import rect


class StudioFittings(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.brief = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.original = level_edits.generate(cls.brief, optimize=True)["floors"]

    def setUp(self):
        self.floors = deepcopy(self.original)

    def test_heads_and_wardrobes_are_measured_and_drawn(self):
        before = [fittings90.assess(p) for p in self.floors]
        self.assertEqual(self.floors, self.original)
        self.assertEqual([o["gap_mm"] for a in before for o in a["beds"]], [30]*4)
        for p in self.floors:
            fittings90.apply(p)
            snapshot = deepcopy(p)
            self.assertFalse(any(fittings90.apply(p).values()))
            self.assertEqual(snapshot, p)
            for obj in p["objects"]:
                if obj["kind"] in ("wardrobe","bed"):
                    self.assertTrue(any(len(s)==5 and Polygon(s).equals(Polygon(obj["polygon"]))
                        for s in p["geometry"]["fixtures"]))
        level_edits._validate(self.floors, level_edits._scope(self.brief,"fr"),"fr",range(3))
        rows = [fittings90.assess(p) for p in self.floors]
        beds = [o for a in rows for o in a["beds"]]
        self.assertEqual(len(beds),4)
        self.assertTrue(all(o["solid"] and o["gap_mm"] == 0 for o in beds))
        self.assertCountEqual([o["depth_mm"] for a in rows for o in a["wardrobes"]],
                              [550,550,600,600,600])
        furniture = site_review.furniture(self.floors)
        self.assertGreaterEqual(furniture["closet_gap_mm"],800)
        self.assertEqual(furniture["swing_conflicts"],0)
        self.assertTrue(audit_openings.review(self.floors)["ok"])

    def test_door_faces_basin_without_changing_the_opening(self):
        p = self.floors[1]
        # Model a basin near the jamb. The current open leaf hides its centre.
        basin = next(o for o in p["objects"] if o["kind"]=="basin")
        basin["polygon"] = rect(8326,6220,8756,6770)
        before = fittings90.assess(p)["doors"][-1]
        self.assertFalse(before["basin_visible"])
        self.assertEqual(before["hinge"],"left")
        self.assertEqual(fittings90.apply(p)["flipped"],["N1-P06"])
        row = fittings90.assess(p)["doors"][-1]
        self.assertEqual((row["hinge"],row["width_mm"],row["clear_mm"]),("right",900,800))
        self.assertTrue(row["basin_visible"])
        self.assertEqual(row["conflicts"],0)
        self.assertEqual([o["box"] for o in p["openings"]],
                         [o["box"] for o in self.original[1]["openings"]])
        report = audit_openings.require(self.floors)
        audit_openings.compare_scene(report,bim_geometry.scene(self.floors)["elements"])

    def test_close_wall_yields_to_obstructed_swing(self):
        p = self.floors[0]
        # The corner next to the pivot is swept by the old leaf only.
        p["objects"].append(dict(cell=4,kind="table",polygon=rect(4200,5800,4290,5920)))
        self.assertEqual(fittings90.assess(p)["doors"][4]["conflicts"],1)
        self.assertIn("N0-P05",fittings90.apply(p)["flipped"])
        row = fittings90.assess(p)["doors"][4]
        self.assertEqual((row["conflicts"],row["alternatives"]),(0,1))
        self.assertTrue(audit_openings.review(self.floors)["ok"])

    def test_a_wall_must_support_the_entire_headboard(self):
        p = self.floors[1]
        fittings90.apply(p)
        item = next(o for o in p["objects"] if o["kind"]=="bed")
        x,y,r,t = Polygon(item["polygon"]).bounds
        # A partial missing wall cannot count as solid, even at zero distance.
        region = box(r-1,y+20,r+250,y+130)
        for name in ("partitions","walls"):
            p["geometry"][name] = [path for path in p["geometry"][name]
                                    if not region.intersects(Polygon(path))]
        head = fittings90.assess(p)["beds"][0]
        self.assertEqual(head["gap_mm"],0)
        self.assertFalse(head["solid"])

    def test_mirrored_hinge_direction_is_read_in_pushing_direction(self):
        from plan_geometry import reflect
        p = self.floors[0]
        old = fittings90.assess(p)["doors"]
        reflect(p,south=True)
        for a,b in zip(old,fittings90.assess(p)["doors"]):
            self.assertNotEqual(a["hinge"],b["hinge"])
            self.assertEqual(a["wall_mm"],b["wall_mm"])
            self.assertEqual(a["clear_mm"],b["clear_mm"])

    def test_return_inside_an_l_room_uses_the_local_entry_width(self):
        from verify_levels35 import corpus
        brief = next(t for n,_,t in corpus() if n=="separate-wc")
        p = level_edits.generate(brief,optimize=True)["floors"][1]
        row = fittings90.assess(p)["doors"][-1]
        self.assertEqual(row["tag"],"N1-P07")
        self.assertEqual(row["wall_mm"],161)
        self.assertEqual(row["approach_mm"],400)
