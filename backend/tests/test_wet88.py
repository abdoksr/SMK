"""Measure fitted bathrooms, including the shared geometry behind plan exports."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest import TestCase

from pypdf import PdfReader
from shapely import Polygon, box

import audit_openings
import bath_sheet74
import level_edits
import site_review
import studio86
import wet88
from verify_levels35 import corpus


class WetRooms(TestCase):
    @classmethod
    def setUpClass(cls):
        brief = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.original = level_edits.generate(brief, optimize=True)["floors"]
        cls.study = studio86.generate(brief)["floors"]

    def test_supported_pan_and_real_line_of_sight(self):
        for before, after in zip(self.original, self.study):
            previous, = wet88.assess(before)
            self.assertIsNone(previous["wc_back"])
            self.assertEqual(previous["shower_mm"], [850, 850])
            row, = wet88.assess(after)
            self.assertTrue(row["ok"] and row["basin_first"] and row["basin_visible"])
            self.assertEqual((row["wc_back"], row["wc_front_mm"], row["gap_mm"]), ("E", 974, 974))
            self.assertEqual(row["shower_mm"], [2074, 900])
            self.assertTrue(row["shower_full"] and row["shower_rear"])
        self.assertEqual(site_review.furniture(self.study)["swing_conflicts"], 0)

    def test_backing_is_checked_independently_of_the_cell_outline(self):
        p = deepcopy(self.study[0])
        p["geometry"].update(walls=[], partitions=[])
        row, = wet88.assess(p)
        self.assertIsNone(row["wc_back"])
        self.assertFalse(row["shower_rear"])
        self.assertFalse(row["ok"])

    def test_unknown_furniture_preserves_the_entire_group(self):
        p = deepcopy(self.original[0])
        basin = next(o for o in p["objects"] if o["kind"] == "basin")
        p["objects"].append(dict(basin, kind="storage"))
        original = deepcopy(p)
        wet88.apply(p)
        self.assertEqual(p, original)

    def test_plate_and_vector_paths_agree_on_the_opening(self):
        access = audit_openings.require(self.study)
        data = next(bath_sheet74.details(self.study, access))
        self.assertTrue(data["screens"])
        shower = data["faces"]["shower"]
        self.assertEqual((shower["face"], shower["width"], shower["span"]), ("N", 2074, 2074))
        tray = next(o for o in data["items"] if o["kind"] == "shower")
        x, y, r, _ = Polygon(tray["polygon"]).bounds
        strokes = [Polygon(s) for s in self.study[0]["geometry"]["sanitary"] if len(s) == 5]
        for a,b in ((x,x+587), (r-587,r)):
            self.assertTrue(any(s.equals(box(a, y+2, b, y+22)) for s in strokes))
        raw = bath_sheet74.pdf(self.study, "fr", access)
        page = PdfReader(BytesIO(raw)).pages[0].extract_text()
        for word in ("2074 × 900", "passage central de 900 mm", "974", "1/25"):
            self.assertIn(word, page)

    def test_separate_wc_keeps_the_shaft_and_reports_the_compromise(self):
        text = next(t for n, _, t in corpus() if n == "separate-wc")
        floors = studio86.generate(text)["floors"]
        services = site_review.services(floors)
        self.assertEqual(services["unresolved"], 0)
        shaft, = services["shafts"]
        for p in floors:
            for o in p["objects"]:
                self.assertEqual(box(*shaft["box"]).intersection(Polygon(o["polygon"])).area, 0)
        rooms = {r["role"]:r for r in wet88.assess(floors[1])}
        self.assertEqual(rooms["bath"]["shower_mm"], [1200, 900])
        self.assertTrue(rooms["bath"]["ok"])
        self.assertFalse(rooms["bath"]["shower_full"])
        self.assertEqual(rooms["wc"]["wc_back"], "N")
        self.assertFalse(rooms["wc"]["ok"])
