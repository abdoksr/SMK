"""Compare physical solids against the measured guided drawings, in mm."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from shapely import Polygon, box, union_all

from guide_construction import construction_model
from guide_service import Choice, serve
from tests.test_stepped_levels import study


def of_kind(floor, *kinds):
    return [e for e in floor["elements"] if e["kind"] in kinds]


def footprint(elements):
    return union_all([Polygon(e["polygon"]) for e in elements])


class Construction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = study(heights=(2.8,)*3, bedrooms=2)["variants"][0]["floors"]

    def test_all_variants_both_modes_and_sides(self):
        for balanced in (False, True):
            for side in ("left", "right"):
                report = study(heights=(2.8,)*3, bedrooms=2, balanced=balanced, side=side)
                self.assertEqual(len(report["variants"]), 3)
                for variant in report["variants"]:
                    with self.subTest(balanced=balanced, side=side, variant=variant["id"]):
                        source = variant["floors"]
                        model = construction_model(source)
                        self.assertEqual((model["schema"], model["unit"]), ("smk.construction.1", "mm"))
                        self.assertEqual(len(model["floors"]), 4)
                        json.dumps(model, allow_nan=False)
                        for index, (plan, floor) in enumerate(zip(source, model["floors"])):
                            self.assertEqual(floor["elevation_mm"], index*2800)
                            self.assertEqual(floor["height_mm"], 2800)
                            self.assertEqual(floor["objects"], [dict(kind=o["kind"], polygon=o["polygon"])
                                                                for o in plan["objects"]])
                            self.assertEqual(len(of_kind(floor, "court")), int(index == 0))
                            self.assertEqual(len(of_kind(floor, "roof")), int(index == 3))
                            for e in floor["elements"]:
                                shape = Polygon(e["polygon"])
                                self.assertTrue(shape.is_valid and shape.area and not shape.interiors)
                                self.assertGreater(e["height"], 0)
                            # A horizontal cut at 1.5 m passes through every door and window.
                            z = floor["elevation_mm"] + 1500
                            cut = footprint(e for e in of_kind(floor, "wall", "partition", "parapet")
                                            if e["z"] <= z < e["z"]+e["height"])
                            if index < 3:
                                expected = union_all([Polygon(p) for k in ("walls", "partitions")
                                                      for p in plan["geometry"][k]])
                                self.assertTrue(expected.equals(cut))
                            for kind in ("door", "window"):
                                panels = of_kind(floor, kind)
                                holes = [box(*op["box"]) for op in plan["openings"] if op["kind"] == kind]
                                self.assertEqual(len(panels), len(holes))
                                for hole in holes:
                                    self.assertEqual(cut.intersection(hole).area, 0)
                                    matches = [p for p in panels if hole.covers(Polygon(p["polygon"]))]
                                    self.assertEqual(len(matches), 1)
                                    panel = Polygon(matches[0]["polygon"])
                                    self.assertTrue(panel.centroid.equals(hole.centroid))
                                    self.assertEqual(matches[0]["z"]+matches[0]["height"], 2800*index+2100)
                            stairs = of_kind(floor, "stair")
                            self.assertEqual(len(stairs), 14 if index < 3 else 0)
                            self.assertEqual(len(of_kind(floor, "landing")), int(index < 3))
                            if stairs:
                                self.assertEqual(Polygon(stairs[0]["polygon"]).centroid.x,
                                                 7300 if side == "left" else 700)

    def test_terrace_court_and_stair_voids(self):
        before = deepcopy(self.home)
        floors = construction_model(self.home)["floors"]
        self.assertEqual(before, self.home)
        court = box(0, 6000, 3000, 10000)
        self.assertTrue(footprint(of_kind(floors[0], "court")).equals(court))
        for i, floor in enumerate(floors):
            slab = footprint(of_kind(floor, "slab"))
            expected = box(0, 0, 8000, 10000).difference(court)
            if i:
                expected = expected.difference(box(5700, 5900, 7800, 9800))
            self.assertTrue(slab.equals(expected))
            self.assertFalse(footprint(of_kind(floor, "roof", "wall", "slab")).intersection(court).area)
        roof = footprint(of_kind(floors[-1], "roof"))
        terrace = Polygon(next(c["polygon"] for c in floors[-1]["cells"] if c["role"] == "terrace"))
        self.assertAlmostEqual(roof.area/1e6, self.home[-1]["covered_area"])
        self.assertFalse(roof.intersection(terrace).area)
        self.assertTrue(roof.covers(footprint(of_kind(floors[-1], "wall", "partition"))))
        self.assertEqual({e["height"] for e in of_kind(floors[-1], "parapet")}, {1000})

    def test_commercial_ground_floor_and_upper_court(self):
        mixed = study(commercial=True, start=1, side="right", heights=(5.2, 2.5, 2.5))
        for variant in mixed["variants"]:
            floors = construction_model(variant["floors"])["floors"]
            self.assertEqual(len(of_kind(floors[0], "landing")), 3)
            self.assertEqual(len(of_kind(floors[0], "stair")), 28)
            self.assertFalse(of_kind(floors[0], "court"))
            self.assertEqual(of_kind(floors[1], "court")[0]["z"], 5000)
            self.assertEqual(footprint(of_kind(floors[0], "slab")).area, 80_000_000)

    def test_preview_requires_approval_and_unsupported_view_falls_back(self):
        from tests.test_guide import Guided
        Guided.setUpClass()
        guided = Guided()
        data, review, variants = guided.play()
        self.assertNotIn("construction_model", review)
        choice = Choice(**data, token=review["token"], confirmed=True, index=0)
        for key, value in (("confirmed", False), ("token", "0"*64)):
            with self.assertRaises(HTTPException):
                serve(choice.model_copy(update={key:value}), guided.secret, guided.scope, "preview")
        result = serve(choice, guided.secret, guided.scope, "preview")
        self.assertEqual(result["construction_model"], construction_model(variants[0]))
        self.assertNotIn("receipt", json.dumps(result["construction_model"]))
        with patch("guide_service.construction_model", return_value=None):
            preview = serve(choice, guided.secret, guided.scope, "preview")
            self.assertTrue(preview["space_model"] and preview["floors"][0]["svg"])
            self.assertIsNone(preview["construction_model"])
        self.assertIsNone(construction_model(self.home[:-1]))
        broken = deepcopy(self.home)
        broken[-1]["level"]["stairs"]["box"][0] += 30
        self.assertIsNone(construction_model(broken))
