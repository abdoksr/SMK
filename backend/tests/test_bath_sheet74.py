"""Interior plates coordinate actual fixture positions, never rewriting an ESQ."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from pypdf import PdfReader
from shapely import Polygon, box

import audit_openings
import bath_sheet74 as sheets
import level_edits
import level_exchange
from verify_levels35 import corpus


class BathPlate(TestCase):
    @classmethod
    def setUpClass(cls):
        text = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.floors = level_edits.generate(text, optimize=True)["floors"]
        cls.access = audit_openings.require(cls.floors)
        wc = next(t for n, _, t in corpus() if n == "separate-wc")
        cls.wc = level_edits.generate(wc, optimize=True)["floors"]

    def test_two_views_use_fixture_footprints_and_ceiling(self):
        page = next(sheets.details(self.floors, self.access))
        self.assertEqual(page["height"], 2800)
        a, b = [page["faces"][kind] for kind in ("basin", "shower")]
        self.assertEqual((a["face"], a["width"], a["depth"], a["axis"]), ("W", 550, 430, 1965))
        self.assertEqual((b["face"], b["width"], b["depth"], b["axis"]), ("N", 850, 850, 1649))
        x, u, _ = page["gap"]
        self.assertEqual(u-x, 1234)

    def test_do_not_dimension_a_crossing_obstacle(self):
        data = next(sheets.details(self.floors, self.access))
        room = Polygon(data["cell"]["polygon"])
        x, r, y = data["gap"]
        obstacle = list(box(x+50, y-180, r-50, y+180).exterior.coords)[:-1]
        objects = data["items"] + [{"polygon": obstacle, "kind": "storage"}]
        self.assertIsNone(sheets.measured_gap(room, objects, data["openings"]))
        self.assertIsNone(sheets.measured_gap(room, data["items"], [{"swing": obstacle}]))

    def test_missing_support_omits_face_and_opening_removes_clearance(self):
        data = next(sheets.details(self.floors, self.access))
        room = Polygon(data["cell"]["polygon"])
        bowl = next(o for o in data["items"] if o["kind"] == "basin")
        self.assertIsNone(sheets.mounting(room, bowl, [{"box": [8226, 7100, 8326, 7950]}]))
        detached = dict(bowl, polygon=list(box(8700, 7050, 9130, 7600).exterior.coords)[:-1])
        self.assertIsNone(sheets.mounting(room, detached, []))
        # Reversing the polygon order must not reverse the projection.
        other = Polygon(list(reversed(room.exterior.coords)))
        self.assertEqual(sheets.mounting(other, bowl, []), sheets.mounting(room, bowl, []))

    def test_stepped_room_uses_real_wall_segments(self):
        data = list(sheets.details(self.wc, audit_openings.require(self.wc)))[1]
        room = Polygon(data["cell"]["polygon"])
        self.assertGreater(room.envelope.area, room.area)
        self.assertIsNone(data["gap"])
        self.assertEqual(data["faces"]["basin"]["axis"], 325)
        self.assertEqual(data["faces"]["shower"]["axis"], 1897)
        # One wall of the notch can support an object. The extrapolated outer edge cannot.
        for x, expected in ((9278, "W"), (8078, None)):
            test = dict(kind="basin", polygon=list(box(x,5580,x+430,6130).exterior.coords)[:-1])
            face = sheets.mounting(room, test, [])
            self.assertEqual(face["face"] if face else None, expected)

    def test_vector_interiors_are_bilingual_and_preserve_roundtrip(self):
        original = deepcopy(self.floors)
        raw = level_exchange.exchange(self.floors, "fr")
        self.assertTrue(level_exchange.exchange(self.floors, "fr", raw)["ok"])
        with ZipFile(BytesIO(raw)) as z:
            fr = z.read("Interieurs.pdf")
        en = sheets.pdf(self.floors, "en", self.access)
        for doc, word in ((fr, "Vasque"), (en, "Vanity")):
            pages = PdfReader(BytesIO(doc)).pages
            self.assertEqual(len(pages), 3)
            for page in pages:
                self.assertAlmostEqual(float(page.mediabox.width)*25.4/72, 420, places=2)
                text = page.extract_text()
                for s in (word, "1/25", "1/20", "550 × 430", "850 × 850", "1234", "2800"):
                    self.assertIn(s, text)
        self.assertEqual(self.floors, original)
