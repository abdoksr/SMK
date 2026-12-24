"""Measured stacked studies. No database, client records, network or CAD session."""
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import unittest

import ezdxf
from shapely import Polygon, box

import architecture_files
from architecture_engine import digest
from levels import aligned, generate
from plan_quality import audit


def brief(name="levels2"):
    return Path(__file__).with_name(name+".txt").read_text(encoding="utf-8")


class StackedGeometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = brief()
        cls.result = generate(cls.text)
        cls.floors = cls.result["floors"]

    def test_three_levels_independent_area_and_shaft_measurements(self):
        self.assertTrue(self.result["feasible"], self.result["issues"])
        self.assertTrue(aligned(self.floors))
        self.assertEqual(len(self.floors), 3)
        wet = []
        stair = None
        for i, p in enumerate(self.floors):
            self.assertEqual(audit(p), [])
            self.assertEqual(p["level"]["index"], i)
            self.assertEqual(p["level"]["elevation_mm"], 3000*i)
            self.assertEqual(sum(o["kind"] == "door" and o["b"] == 0 for o in p["openings"]), int(i == 0))
            s = p["level"]["stairs"]
            self.assertEqual((s["up"], s["down"], s["opening"]), (i < 2, i > 0, i > 0))
            shape = Polygon(next(c for c in p["cells"] if c["role"] == "stairs")["polygon"])
            self.assertTrue(shape.equals(box(*s["box"])))
            if stair is not None:
                self.assertTrue(shape.equals(stair))
            stair = shape
            self.assertAlmostEqual(s["risers"]*s["rise_mm"], 3000, delta=.01)
            self.assertEqual(s["run_mm"], s["going_mm"]*(s["risers"]//2-1))
            self.assertEqual(s["box"][2]-s["box"][0], 2*s["flight_width_mm"]+s["rail_mm"])
            self.assertEqual(s["box"][3]-s["box"][1], 100+s["run_mm"]+s["landing_mm"])
            for c in p["cells"]:
                actual = Polygon(c["polygon"]).area
                self.assertEqual(actual, c["area_mm2"])
                self.assertLessEqual(abs(actual/1e6/c["requested"]-1), .0500001)
            actual = sum(Polygon(c["polygon"]).area for c in p["cells"] if c["role"] != "stairs")
            self.assertEqual(round(actual/1e6, 2), p["usable_area"])
            wet.append(Polygon(next(c for c in p["cells"] if c["role"] == "bath")["polygon"]))
            self.assertTrue({"toilet", "shower", "guardrail"} <= {obj["kind"] for obj in p["objects"]})
            self.assertTrue(all(o["clear"] >= 800 for o in p["openings"] if o["kind"] == "door"))
        self.assertGreater(wet[0].intersection(wet[1]).intersection(wet[2]).area, 6e6)

    def test_numeric_names_english_and_reproducible_json(self):
        en = generate(brief("levels2_en"), "en")
        self.assertTrue(en["feasible"], en["issues"])
        self.assertEqual(en["floors"][0]["level"]["label"], "Ground floor")
        self.assertEqual(en["usable_area"], self.result["usable_area"])
        self.assertEqual([c["name"] for c in en["floors"][1]["cells"]][1:3], ["Bedroom 2", "Bedroom 3"])
        self.assertEqual(digest(self.result), digest(generate(self.text)))
        self.assertTrue(aligned(json.loads(json.dumps(self.floors, allow_nan=False))))

    def test_recompute_rise_width_and_mirror_not_fixed_to_example(self):
        text = brief("levels1").replace("10,60", "10,50").replace("3 m\nRDC", "2,80 m\nRDC")
        text = text.replace("Entrée au nord. Séjour au sud.", "Entrée au sud. Séjour au nord.")
        result = generate(text)
        self.assertTrue(result["feasible"], result["issues"])
        self.assertEqual(len(result["floors"]), 2)
        ground, upper = result["floors"]
        self.assertEqual(upper["width"], 10.5)
        self.assertEqual(upper["level"]["elevation_mm"], 2800)
        self.assertEqual(upper["level"]["stairs"]["risers"], 16)
        self.assertTrue(aligned(result["floors"]))
        entry = next(o for o in ground["openings"] if o["kind"] == "door" and o["b"] == 0)
        self.assertEqual(entry["box"][1], 0)

    def test_requested_landing_and_stair_are_preserved(self):
        text = brief("levels1").replace("R+1 :", "- Dégagement 11 m²\n- Escalier 7 m²\nR+1 :")
        result = generate(text)
        self.assertTrue(result["feasible"], result["issues"])
        cells = result["floors"][0]["cells"]
        for role, area in (("stairs", 7), ("corridor", 11)):
            selected = [c for c in cells if c["role"] == role]
            self.assertEqual([c["requested"] for c in selected], [area])
        self.assertFalse(generate(text.replace("Escalier 7", "Escalier 2"))["feasible"])

    def test_independent_wc_branch_and_enclosed_kitchen(self):
        text = (brief("levels1").replace("Salle de bain avec WC 6,7 m²", "Salle de bain 5,2 m²\n- WC 2 m²")
                .replace("Dressing 5 m²", "Dressing 4,2 m²").replace("Cuisine ouverte", "Cuisine fermée"))
        result = generate(text)
        self.assertTrue(result["feasible"], result["issues"])
        ground, upper = result["floors"]
        self.assertTrue(aligned([ground, upper]))
        kitchen = next(c["number"] for c in ground["cells"] if c["role"] == "kitchen")
        self.assertFalse(any(o["kind"] == "open" and kitchen in (o["a"], o["b"]) for o in ground["openings"]))
        wc = next(c for c in upper["cells"] if c["role"] == "wc")
        self.assertAlmostEqual(wc["area"], 2, delta=.01)
        self.assertEqual({o["kind"] for o in upper["objects"] if o["cell"] == wc["number"]}, {"toilet", "basin"})
        links = [(o["kind"], o["b"]) for o in upper["openings"] if o["a"] == wc["number"]]
        self.assertEqual(links, [("door", upper["level"]["landing_cell"])])
        self.assertTrue(architecture_files.dxf(upper).startswith(b"  0"))

    def test_unverifiable_storey_never_yields_a_partial_drawing(self):
        for before, after in (("Hauteur d’étage 3 m", ""), ("Hauteur d’étage 3 m", "Hauteur d’étage 4,3 m"),
                              ("Maison R+2", "Maison R+1"), ("R+2 :", "R+1 :"), ("R+1 :", "R+3 :"),
                              ("Cloisons 10 cm.", "Cloisons 10 cm. Cloisons 15 cm."), ("8,80", "5,20"),
                              ("Salon 25 m²", "Salon 60 m²"), ("Salon 25 m²", "Salon"),
                              ("Rangement 5 m²", "Piscine 5 m²"), ("Entrée 5 m²", "Entrée avec parking 5 m²"),
                              ("Cuisine ouverte", "Cuisine fermée avec bar"),
                              ("Entrée au nord.", "Entrée au nord. Conserver les piliers."),
                              ("Séjour au sud.", "Séjour au nord."), ("Maison R+2", "Villa en L R+2")):
            with self.subTest(change=(before, after)):
                text = self.text.replace(before, after)
                self.assertNotEqual(text, self.text)
                bad = generate(text)
                self.assertFalse(bad["feasible"])
                self.assertEqual(bad["floors"], [])
                self.assertTrue(bad["issues"][0]["suggestion"])

    def test_shortage_is_quantified_and_identifies_the_floor(self):
        issue = generate(self.text.replace("Salon 25 m²", "Salon 60 m²"))["issues"][0]
        self.assertEqual((issue["id"], issue["location"]), ("LEVEL_CAPACITY", "R+2"))
        self.assertIn("m²", issue["message"])

    def test_damaged_stair_and_vertical_inconsistency_are_blocked(self):
        for key, value in (("risers", 17), ("down", False), ("box", [100, 200, 300, 400]),
                           ("landing_mm", 600), ("flight_width_mm", 720), ("rise_mm", 1)):
            floors = deepcopy(self.floors)
            floors[1]["level"]["stairs"][key] = value
            self.assertFalse(aligned(floors), key)
        floors = deepcopy(self.floors)
        floors[2]["level"]["elevation_mm"] += 60
        self.assertFalse(aligned(floors))
        self.assertFalse(aligned(self.floors[:2]))
        floors = deepcopy(self.floors)
        floors[1]["usable_area"] += 1
        self.assertFalse(aligned(floors))

    def test_native_dimensions_audited_cad_and_pdf_on_each_floor(self):
        for p in self.floors:
            data = architecture_files.dxf(p, "fr")
            doc = ezdxf.read(StringIO(data.decode("utf-8")))
            result = doc.audit()
            self.assertFalse(result.errors or result.fixes)
            self.assertEqual(doc.header["$INSUNITS"], 4)
            model = doc.modelspace()
            dimensions = {round(d.get_measurement()) for d in model.query("DIMENSION")}
            self.assertTrue({8800, 10600, 2100, 1000, p["level"]["stairs"]["run_mm"]} <= dimensions)
            surfaces = model.query('LWPOLYLINE[layer=="SMK-SURFACES"]')
            self.assertEqual(len(surfaces), len(p["cells"]))
            self.assertTrue(all(e.closed for e in surfaces))
            self.assertTrue(architecture_files.pdf(p, "fr").startswith(b"%PDF-"))
