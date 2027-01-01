"""Section and elevation regressions on the same approved multilevel solids."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from pypdf import PdfReader

import audit_openings
import bim_geometry
import level_edits
import level_exchange
import profiles84


class Profiles(TestCase):
    @classmethod
    def setUpClass(cls):
        text = Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.floors = level_edits.generate(text, optimize=True)["floors"]
        cls.scene = bim_geometry.scene(cls.floors)

    def test_section_a_cuts_one_flight_and_keeps_void(self):
        a = profiles84.project(self.floors, self.scene, "A")
        self.assertEqual((a["offset"], a["span"]), (700, 8800))
        self.assertEqual((a["arase"], a["roof"], a["crown"]), (8800, 9000, 9450))
        below = [f for f in a["faces"] if f["index"]==0 and f["kind"]=="stair"]
        self.assertEqual(sum(f["cut"] for f in below), 9)
        self.assertEqual(sum(not f["cut"] for f in below), 8)
        land = next(f for f in below if f["r"]-f["l"]==1000)
        self.assertEqual((land["l"], land["r"], land["z"]+land["h"]), (200, 1200, 1500))
        # At one metre from north, the upper floor has a stair opening.
        self.assertFalse(any(f["kind"]=="slab" and f["index"]==1 and f["cut"]
                             and f["l"]<1000<f["r"] for f in a["faces"]))

    def test_section_b_does_not_label_hidden_doors(self):
        b = profiles84.project(self.floors, self.scene, "B")
        self.assertEqual((b["offset"], b["span"]), (4400, 10600))
        self.assertEqual({f["tag"] for f in b["faces"] if f.get("exposed") and f["index"]==0},
                         {"N0-P04", "N0-P05", "N0-P06"})
        self.assertEqual([c["role"] for i,l,r,c in b["rooms"] if i==0], ["corridor"])

    def test_elevations_match_exterior_openings_and_read_from_correct_end(self):
        records = audit_openings.require(self.floors)["openings"]
        for orientation in ("N", "S"):
            north = orientation == "N"
            projected = profiles84.project(self.floors, self.scene, orientation)
            by_tag = {p["tag"]:p for p in projected["faces"]}
            for item in records:
                x,y,r,t = item["box"]
                on_face = (t==8800) if north else (y==0)
                self.assertEqual(item["tag"] in by_tag, on_face)
                if on_face:
                    face = by_tag[item["tag"]]
                    self.assertEqual((face["l"], face["r"]), (10600-r,10600-x) if north else (x,r))
                    self.assertEqual(face["z"]+face["h"], item["level"]*3000+2100)
            self.assertEqual(len(by_tag), 4 if north else 7)

    def test_reject_bounding_box_substitution(self):
        malformed = deepcopy(self.scene)
        malformed["elements"][0]["polygon"] = [[0,0],[1000,0],[0,900]]
        with self.assertRaises(ValueError):
            profiles84.project(self.floors, malformed, "B")

    def test_bilingual_booklet_and_unchanged_roundtrip(self):
        original = deepcopy(self.floors)
        raw = level_exchange.exchange(self.floors, "fr")
        self.assertTrue(level_exchange.exchange(self.floors, "fr", raw)["ok"])
        with ZipFile(BytesIO(raw)) as z:
            fr = z.read("Profils.pdf")
            self.assertIn("Interieurs.pdf", z.namelist())
            self.assertIn("Profils.pdf", z.read("Controle.txt").decode())
        en = profiles84.pdf(self.floors, "en", self.scene)
        for doc, term in ((fr,"Coupe"), (en,"Section")):
            pages = PdfReader(BytesIO(doc)).pages
            self.assertEqual(len(pages), 4)
            texts = [p.extract_text() for p in pages]
            for p, text in zip(pages, texts):
                self.assertAlmostEqual(float(p.mediabox.width)*25.4/72, 420, places=2)
                self.assertAlmostEqual(float(p.mediabox.height)*25.4/72, 297, places=2)
                for label in ("1/50", "+9450", "+9000", "+8800", "+6000", "+3000"):
                    self.assertIn(label, text)
            for label in (term, "700 mm", "+1500", "+4500", "2800"):
                self.assertIn(label, texts[0])
            self.assertIn("4400 mm", texts[1])
            self.assertEqual(texts[2].count("N0-P03"), 2)
            self.assertNotIn("N0-P03", texts[3])
        self.assertEqual(self.floors, original)
