"""Check the actual U-stair projections and their export, including reflected plans."""
from io import StringIO
from pathlib import Path
import unittest

import ezdxf
from shapely import LineString, Point, Polygon, box

import architecture_cad
import architecture_files
from archicad_reference import drawing_reference
from levels import generate
from sheet_annotations import presentation
from stepped_levels import propose


class StairDrawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.north = generate(text)["floors"]
        cls.south = generate(text.replace("Entrée au nord. Séjour au sud.",
                                          "Entrée au sud. Séjour au nord."))["floors"]

    def check_projection(self, plan, mirrored=False):
        s = plan["level"]["stairs"]
        x, y, r, u = s["box"]
        g = plan["geometry"]
        treads = g["stair_treads"]
        path, dot, arrow = g["stair_route"]
        self.assertEqual(len(path), 4)
        self.assertEqual(len(treads), 2*s["risers"]//s.get("flight_count", 2))
        self.assertTrue(all(LineString(t).length == s["flight_width_mm"] for t in treads))
        axes = sorted({t[0][1] for t in treads})
        self.assertEqual(axes[-1]-axes[0], s["run_mm"])
        self.assertTrue(all(b-a == s["going_mm"] for a, b in zip(axes, axes[1:])))
        self.assertEqual(dot[0], dot[-1])
        self.assertEqual(arrow[0], arrow[-1])
        self.assertEqual(len(arrow), 4)
        self.assertTrue(Polygon(dot).contains(Point(path[0])))
        self.assertTrue(Polygon(arrow).covers(Point(path[-1])))
        self.assertEqual(path[1][1], path[2][1])
        self.assertEqual(path[0][0] < path[-1][0], bool(s["up"]) != mirrored)
        self.assertLess((arrow[0][1]-path[-1][1])*(path[1][1]-path[0][1]), 0)
        self.assertFalse(axes[0] <= path[1][1] <= axes[-1])
        self.assertTrue(box(x, y, r, u).covers(LineString(path)))
        for mark in map(Polygon, (dot, arrow)):
            self.assertTrue(mark.is_valid and box(x, y, r, u).contains(mark))
            self.assertTrue(all(mark.disjoint(LineString(t)) for t in treads))

    def test_landings_and_width_dimensions_clear_both_markers(self):
        for floors in (self.north, self.south):
            self.assertEqual(len(floors), 3)
            for plan in floors:
                self.check_projection(plan)
                route, *marks = plan["geometry"]["stair_route"]
                for vertical, a, b, axis, _ in plan["dimensions"][2:]:
                    line = LineString([(axis,a),(axis,b)] if vertical else [(a,axis),(b,axis)])
                    self.assertTrue(all(line.disjoint(Polygon(m)) for m in marks))
                stair = next(c for c in presentation(plan,"fr")["cells"] if c["role"]=="stairs")
                self.assertTrue(box(*stair["annotation"]["bounds"]).disjoint(LineString(route)))
        self.assertNotEqual(self.north[0]["level"]["stairs"]["box"],self.south[0]["level"]["stairs"]["box"])

    def test_reflections_and_superposed_shop_flights(self):
        for left, shop in ((True,False), (False,True)):
            study = propose(width=8, depth=10, court_width=3, court_depth=4,
                            side="left" if left else "right", commercial=shop, start=int(shop),
                            heights=(5.2,2.5,2.5) if shop else (2.55,2.55,2.55), balanced=shop)
            self.assertEqual(len(study["variants"]), 3)
            for variant in study["variants"]:
                for plan in variant["floors"]:
                    self.check_projection(plan, left)

    def test_export_readback_rejects_missing_route_or_fill(self):
        plan = self.north[1]
        cad = drawing_reference(plan)
        self.assertEqual(cad["geometry"]["stair_route"], plan["geometry"]["stair_route"])
        self.assertTrue(architecture_files.pdf(plan).startswith(b"%PDF"))
        raw = architecture_files.dxf(plan).decode()
        for layer in ("SMK-MARCHES", "SMK-GARDE-CORPS", "SMK-SENS-ESCALIER", "SMK-REPERES-ESCALIER"):
            doc = ezdxf.read(StringIO(raw))
            space = doc.modelspace()
            entities = space.groupby("layer")[layer]
            if layer == "SMK-REPERES-ESCALIER":
                self.assertEqual(len(entities), 2)
            self.assertTrue(architecture_cad._matches(doc, plan))
            space.delete_entity(entities[0])
            self.assertFalse(architecture_cad._matches(doc, plan))
