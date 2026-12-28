"""Compare the new lateral courtyard route against the previous plan generator."""
from unittest import TestCase

from shapely import Polygon, box, union_all

from corner_stair import QuarterPlate, CourtyardLivingPlate
from plan_circulation import walkable
from stepped_levels import Site, _option, propose


def day_area(plan):
    return sum(Polygon(c["polygon"]).area for c in plan["cells"]
               if c["role"] in {"living", "kitchen"}) / 1e6


def cabinet_area(plan):
    return sum(Polygon(o["polygon"]).area for o in plan["objects"] if o["kind"] == "storage")


class SideAccessTest(TestCase):
    def test_transfer_is_measured_and_preserves_access_in_both_modes(self):
        profile = dict(reception="modern", kitchen="open", privacy=False)
        for balanced, previous, hall in [(False, QuarterPlate, 1100), (True, CourtyardLivingPlate, 1000)]:
            # The same lot in both hands. No customer or project document needed.
            site = Site(8000, 10000, 3000, 4000, 200, 100, (2560,) * 3, 2800,
                        9000000, balanced, 0, False, 3, True, **profile)
            study = propose(width=8, depth=10, court_width=3, court_depth=4,
                            heights=(2.56,)*3, bedrooms=3, side="left" if balanced else "right",
                            stair_kind="l", profile=profile, balanced=balanced)
            self.assertEqual(len(study["variants"]), 3)
            for i, option in enumerate(study["variants"]):
                baseline, _ = _option(site, i, hall, "fr", True, False, plate_cls=previous,
                                      alternate_route=(i == 2))
                before, after = baseline["floors"][0], option["floors"][0]
                self.assertTrue(after.get("side_court"))
                self.assertGreater(day_area(after) - day_area(before), 4 if i == 0 else 2.5)
                self.assertLess(after["quality"]["landing_m2"], before["quality"]["landing_m2"])
                self.assertEqual(cabinet_area(after), cabinet_area(before))
                self.assertGreater(cabinet_area(after), 0)
                self.assertEqual(walkable(before) - {("corridor", "storage")}, walkable(after))
                self.assertEqual(before["court_mm"], after["court_mm"])
                door, = [o for o in after["openings"] if o.get("court_access")]
                self.assertEqual(door["a"], after["level"]["landing_cell"])
                self.assertEqual(door["clear"], 900)
                self.assertTrue(door["sliding"])
                self.assertEqual(box(*door["box"]).intersection(box(*after["court_mm"])).length, 1000)
                # The independent route through entry and hall must reach the
                # lateral slider, even with the salon and kitchen both closed.
                spaces = [Polygon(c["polygon"]) for c in after["cells"]
                          if c["role"] in {"entry", "corridor"}]
                furniture = union_all([Polygon(o["polygon"]) for o in after["objects"]])
                centres = union_all(spaces).difference(furniture).buffer(-399.99)
                self.assertEqual(centres.geom_type, "Polygon")
                entry = next(o for o in after["openings"] if o["kind"] == "door"
                             and not o["b"] and o["box"][1] == 0)
                for opening in (entry,door):
                    self.assertLessEqual(centres.distance(box(*opening["box"]).centroid), 500)
                self.assertGreaterEqual(sum(len(p["dimensions"]) for p in option["floors"]),90)
                self.assertTrue(any("Placard intégré" in w for w in option["warnings"]))
                self.check_slider_on_sheets(after,door)

    def check_slider_on_sheets(self, p, door):
        """The clear cut, vertical slider, jambs and arrow are real vector strokes."""
        from shapely import LineString
        from studio_sheets import scene

        x,y,r,t = door["box"]
        opening = box(x,y,r,t)
        solids = union_all([Polygon(q) for q in p["geometry"]["walls"]])
        self.assertEqual(opening.intersection(solids).area, 0)
        self.assertEqual(t-y, door["clear"]+100)
        approach = box(x-900,y,r+900,t)
        for style in ("presentation", "technique"):
            d = scene(p,"fr",style)
            leaves = [LineString(points) for points,layer,*_ in d.paths
                      if layer=="PORTES" and opening.covers(LineString(points))]
            self.assertTrue(any(line.is_closed and line.bounds[3]-line.bounds[1]==door["clear"]
                                for line in leaves))
            self.assertEqual(sum(line.is_closed and line.bounds[3]-line.bounds[1]==50
                                 for line in leaves),2)
            for points,layer,*_ in d.paths:
                if layer=="VEGETATION":
                    self.assertTrue(LineString(points).disjoint(approach))
