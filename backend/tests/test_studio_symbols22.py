"""Real P21 floors and deterministic vector symbol checks. No external I/O."""
import copy
from unittest import TestCase

from shapely import LineString, Point, Polygon, box
from stepped_levels import propose
from studio_symbols import draw


def _commands(plan):
    paths, words = [], []
    def path(points, layer, **style):
        paths.append((points, layer, style))
    def text(pt, word, **formatting):
        words.append((pt, word, formatting))
    draw(plan, path, text)
    return paths, words


def _room(items):
    return dict(cells=[dict(number=1, polygon=list(box(0,0,4000,4000).exterior.coords))],
                objects=[dict(cell=1, kind=name, polygon=list(box(*bounds).exterior.coords))
                         for name,bounds in items])


class StudioSymbols(TestCase):
    def test_real_house_all_floors_no_added_furniture_or_geometry_drift(self):
        for side,balanced in (("right", False), ("left", True)):
            options = propose(stair_kind="l", width=8, depth=10, court_width=3, court_depth=4,
                              side=side, balanced=balanced, heights=(3,3,3),
                              profile=dict(reception="modern",kitchen="open",privacy=False))
            self.assertEqual(len(options["variants"]),3)
            for variant in options["variants"]:
                for plan in variant["floors"]:
                    before = copy.deepcopy(plan)
                    paths, words = _commands(plan)
                    self.assertEqual(plan,before)
                    self.assertEqual((paths,words),_commands(plan))
                    shapes=[Polygon(o["polygon"]) for o in plan["objects"] if o["kind"]!="guardrail"]
                    for points,layer,style in paths:
                        self.assertIn(layer,("SANITAIRES-DETAIL","MOBILIER-DETAIL"))
                        if style["fill"]:
                            self.assertEqual(points[0], points[-1])
                            self.assertTrue(Polygon(points).is_valid)
                        stroke=LineString(points)
                        self.assertGreater(stroke.length,0)
                        self.assertTrue(any(shape.covers(stroke) for shape in shapes))
                    for pt,_,_ in words:
                        self.assertTrue(any(shape.contains(Point(pt)) for shape in shapes))

    def test_real_kitchen_uses_confirmed_sink_and_burner_positions(self):
        result = propose(stair_kind="l", width=8, depth=10, court_width=3, court_depth=4,
                         side="left", heights=(3,3,3),
                         profile=dict(reception="modern",kitchen="open",privacy=False))
        floor=result["variants"][0]["floors"][0]
        floor["objects"]=[o for o in floor["objects"] if o["kind"] in ("fridge","counter")]
        paths,words=_commands(floor)
        self.assertEqual([s for _,s,_ in words],["R"])
        rings=[LineString(p).bounds for p,_,_ in paths if len(p)==25]
        self.assertEqual(len(rings),6)  # four burners, two drains
        burners={LineString(p).bounds for p in floor["geometry"]["fixtures"] if len(p)==33}
        self.assertEqual(len(set(rings) & burners),4)
        floor["geometry"]["fixtures"]=[]
        self.assertFalse(any(len(p)==25 for p,_,_ in _commands(floor)[0]))

    def test_wc_cistern_and_basin_are_distinct(self):
        wc,_=_commands(_room([("toilet",(500,3345,890,4000))]))
        basin,_=_commands(_room([("basin",(3590,100,4000,650))]))
        self.assertEqual(len(wc),4)
        self.assertEqual(len(basin),5)
        self.assertEqual(LineString(wc[2][0]).bounds[3],4000)
        self.assertGreater(LineString(basin[3][0]).bounds[0],3750)
        self.assertEqual({layer for _,layer,_ in wc+basin},{"SANITAIRES-DETAIL"})

    def test_chair_faces_nearest_edge_even_for_six_seats_and_rotations(self):
        table=(1100,1600,2900,2350)
        for bounds in [(1185,1125,1615,1555),(2385,2395,2815,2825)]:
            for horizontal in (True,False):
                def axis(rect):
                    x,y,r,t=rect
                    return rect if horizontal else (y,x,t,r)
                p=_room([("dining_table",axis(table)),("dining_chair",axis(bounds))])
                paths,_=_commands(p)
                top,seat,back=[Polygon(stroke) for stroke,_,_ in paths]
                self.assertGreater(top.distance(back),top.distance(seat))

    def test_sedari_and_modern_sofa_differ_with_identical_footprint(self):
        p=_room([("sofa",(0,0,700,2600))])
        modern,_=_commands(p)
        p["objects"][0]["style"]="sedari"
        sedari,_=_commands(p)
        self.assertNotEqual(modern,sedari)
        self.assertEqual(LineString(modern[0][0]).bounds,LineString(sedari[0][0]).bounds)

    def test_double_bed_pillows_are_toward_wall_on_both_sides(self):
        for x in (30,2020):
            p=_room([("bed",(x,200,x+1950,1600))])
            paths,_=_commands(p)
            for index in (2,4):
                a=Polygon(paths[index][0])
                self.assertTrue(a.is_valid)
                self.assertLess(min(a.centroid.x,4000-a.centroid.x),500)
