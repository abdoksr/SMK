"""Furniture on actual guided levels. No accounts or document data required."""
from copy import deepcopy
from unittest import TestCase

from shapely import LineString, Polygon, box, union_all

from comfort import review
from dining import dining_valid
from plan_quality import audit
from stepped_levels import propose
from studio_symbols import draw, enrich
from studio_sheets import scene, STYLES


def house(balanced=False, reception="modern", side="right"):
    return propose(stair_kind="l", width=8, depth=10, court_width=3, court_depth=4,
                   side=side, heights=(2.56,)*3, bedrooms=3, balanced=balanced,
                   profile=dict(reception=reception, kitchen="open", privacy=False))["variants"]


class StudioFurniture(TestCase):
    def test_both_modes_preserve_all_existing_geometry_and_clearances(self):
        for mode in (False, True):
            variants=house(mode)
            self.assertEqual(len(variants),3)
            for variant in variants:
                for original in variant["floors"]:
                    snapshot=deepcopy(original)
                    p=enrich(original)
                    self.assertEqual(snapshot, original)
                    self.assertEqual(p, enrich(p))
                    old=len(original["objects"])
                    self.assertEqual(p["objects"][:old], original["objects"])
                    self.assertEqual(p["geometry"],original["geometry"])
                    for issue in audit(p)+review(p):
                        self.assertNotEqual(issue["severity"], "critical")
                        self.assertNotIn(issue["id"], {"FITTING_ACCESS","APPROACH_SWING"})
                    if p.get("furnishing"):
                        self.assertTrue(dining_valid(p))
                    swings=[Polygon(o["swing"]) for o in p["openings"] if o.get("swing")]
                    obstacles=union_all(swings+[Polygon(o["polygon"]) for o in original["objects"]])
                    for added in p["objects"][old:]:
                        footprint=Polygon(added["polygon"])
                        self.assertFalse(obstacles.intersects(footprint))
                        obstacles=obstacles.union(footprint)
                    self.assertEqual(sum(o["kind"]=="coffee_table" for o in p["objects"]),
                                     int(p["level"]["index"]==0))
                    for bed in (o for o in p["objects"] if o["kind"]=="bed"):
                        self.assertTrue(any(o["kind"]=="nightstand" and o["cell"]==bed["cell"]
                                            for o in p["objects"]))

    def test_sheets_preserve_the_same_added_reservations_and_keep_labels_clear(self):
        for original in house(True)[0]["floors"][:3]:
            expected=enrich(original)["objects"]
            for style in STYLES:
                d=scene(original,"fr",style)
                self.assertEqual(d.plan["objects"],expected)
                self.assertFalse(d.callouts)
                obstacles=union_all([Polygon(o["polygon"]) for o in expected])
                for x,y,_,_,w,h,_ in d.labels:
                    label=box(x-w/2,y-h/2,x+w/2,y+h/2)
                    self.assertEqual(obstacles.intersection(label).area,0)

    def test_sedari_mirrored_including_both_runs_and_only_one_low_table(self):
        p=enrich(house(True,"moroccan","left")[0]["floors"][0])
        self.assertEqual(sum(o.get("style")=="sedari" for o in p["objects"]), 2)
        self.assertLessEqual(sum(o["kind"]=="coffee_table" for o in p["objects"]), 1)
        self.assertTrue(dining_valid(p))
        shapes=[Polygon(o["polygon"]) for o in p["objects"]]
        def stroke(pts, layer, **style):
            self.assertTrue(any(s.covers(LineString(pts)) for s in shapes))
            if style["fill"]:
                self.assertTrue(Polygon(pts).is_valid)
        draw(p,stroke,lambda *a, **k:None)

    def test_no_replacement_or_duplicate_if_room_already_served(self):
        family=next(p for p in house()[0]["floors"][1:] if
                    any(o["kind"]=="table" for o in p["objects"]))
        self.assertFalse(any(o["kind"]=="coffee_table" for o in enrich(family)["objects"]))

    def test_occupied_table_location_preserves_existing_objects(self):
        level=house()[0]["floors"][0]
        p=enrich(level)
        added=next(o for o in p["objects"] if o["kind"]=="coffee_table")
        blocker=dict(added,kind="storage")
        blocked=dict(level,objects=[*level["objects"],blocker])
        result=enrich(blocked)
        self.assertEqual(result["objects"][:len(blocked["objects"])],blocked["objects"])
        for item in result["objects"][len(blocked["objects"]):]:
            self.assertFalse(Polygon(blocker["polygon"]).intersects(Polygon(item["polygon"])))

    def test_all_added_symbols_remain_inside_their_footprints(self):
        for kind,w,h in (("nightstand",300,300),("coffee_table",490,490),("coffee_table",535,990)):
            room=box(0,0,4000,4000)
            shape=box(500,500,500+w,500+h)
            plan=dict(cells=[dict(number=1,polygon=list(room.exterior.coords))],
                      objects=[dict(kind=kind,cell=1,polygon=list(shape.exterior.coords))])
            strokes=[]
            draw(plan,lambda pts,layer,**style:strokes.append((pts,style)),lambda *a,**k:None)
            self.assertGreaterEqual(len(strokes),5)
            for points,style in strokes:
                self.assertTrue(shape.covers(LineString(points)))
                if style["fill"]:
                    self.assertTrue(Polygon(points).is_valid)
