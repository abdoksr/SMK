"""Synthetic site and documentary checks against actual generated geometry."""
from copy import deepcopy
import unittest

from guide_rules import public
from residential_climate import assess
from stepped_levels import propose


class ResidentialClimate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.floors = propose(width=8, depth=10, court_width=3, court_depth=4, bedrooms=3,
                             side="right", profile=dict(reception="moroccan", kitchen="courtyard",
                                                        privacy=True))["variants"][0]["floors"]

    def test_actual_widths_without_doors(self):
        before = deepcopy(self.floors)
        report = assess(self.floors, phrase="Façade sur rue à l'ouest", rules=[])
        windows = [o["box"] for p in self.floors for o in p["openings"] if o["kind"] == "window"]
        street = sum(r-x for x,y,r,u in windows if y == 0)
        court = sum(max(r-x, u-y) for x,y,r,u in windows if y > 0)
        self.assertGreater(min(street, court), 0)
        self.assertEqual((report["street_mm"], report["court_mm"], report["west_mm"]),
                         (street, court, street))
        self.assertEqual(report["boundary_openings"], 0)
        self.assertEqual(self.floors, before)

    def test_ventilation_rechecked_after_change(self):
        self.assertTrue(assess(self.floors, phrase="", rules=[])["dual_aspect_rooms"])
        changed = deepcopy(self.floors)
        for p in changed:
            p["openings"] = [o for o in p["openings"] if o["kind"] != "window" or not o["box"][1]]
        bad = next(o for o in changed[0]["openings"] if o["kind"] == "window")
        changed[0]["openings"].append(dict(bad, box=[0, 2000, 200, 2600]))
        report = assess(changed, phrase="", rules=[])
        self.assertEqual(report["boundary_openings"], 1)
        self.assertEqual(report["court_mm"], 0)
        self.assertFalse(report["dual_aspect_rooms"])

    def test_solar_noon_uses_main_volume(self):
        report = assess(self.floors, phrase="Marrakech, façade sur rue au sud", rules=[])
        self.assertEqual((report["site_m2"], report["court_m2"], report["height_mm"]), (80,12,11800))
        solar = report["solar"]
        self.assertEqual(solar["wall_mm"], 9000)
        self.assertEqual(solar["shadow_noon_mm"], {"summer":1291, "winter":12872})
        self.assertEqual(solar["court_shade_pct"], {"summer":32.3, "winter":100})

    def test_right_court_east_west_rotation(self):
        east = assess(self.floors, phrase="Marrakesh street frontage east", rules=[], lang="en")
        west = assess(self.floors, phrase="Marrakesh street frontage west", rules=[], lang="en")
        self.assertEqual(east["solar"]["court_shade_pct"]["summer"], 43)
        self.assertIsNone(west["solar"]["court_shade_pct"])
        self.assertIn("No thermal simulation", " ".join(west["lines"]))

    def test_unknown_or_inconsistent_context(self):
        for phrase in ["", "hors Marrakech", "Fès, façade sur rue de 8 m", "Façade sur rue nord, façade principale sud"]:
            report = assess(self.floors, phrase=phrase, rules=[])
            for field in ["frontage", "west_mm", "solar", "road_m", "height_margin_mm"]:
                self.assertIsNone(report[field])
        self.assertIsNone(assess(self.floors, phrase="Marrakech", rules=[])["solar"]["court_shade_pct"])

    def test_court_starts_above_shop(self):
        floors = propose(width=8, depth=10, court_width=3, court_depth=4, commercial=True,
                         start=1, bedrooms=1, heights=(5.2, 2.6, 2.6), profile=dict(
                             reception="both", kitchen="courtyard", privacy=True))["variants"][0]["floors"]
        report = assess(floors, phrase="Marrakech, façade sur rue ouest", rules=[])
        self.assertEqual(report["solar"]["wall_mm"], 5200)
        self.assertEqual(report["height_mm"], 13200)
        self.assertEqual(report["solar"]["court_shade_pct"]["summer"], 24.9)
        self.assertIn("R+1", report["lines"][0])

    def test_document_references_filtered_to_confirmed_lot(self):
        raw = [dict(code="maximum", kind=k, source=k, value=k, number=h, label="Plafond", page=2)
               for k,h in (("R+2",12), ("R+2 C",15))]
        raw.append(dict(code="road", kind="", source="extrait", value="8 m", number=[8,0.8,1.2],
                        label="Saillie", page=3))
        rules = public(raw, "fr", "R+2")
        rules.insert(0, dict(label="Lot 21 · Tranche 1 · 80 m² · R+2", page=1, value="80 m²", status="review", source="tableau"))
        report = assess(self.floors, phrase="voie de 12 m", rules=rules, raw_rules=raw)
        self.assertIn("Lot 21 · Tranche 1 · 80 m² · R+2 · p. 1", report["lines"])
        self.assertEqual([r["page"] for r in report["sources"]], [1,2,3])
        self.assertEqual((report["height_margin_mm"], report["reference_projection_m"]), (200,1.2))
        self.assertIn("Aucune conformité certifiée", report["lines"][-1])
        rules[1]["status"] = "blocked"
        blocked = assess(self.floors, phrase="rue de 8 m et voie de 12 m", rules=rules, raw_rules=raw)
        self.assertIsNone(blocked["height_margin_mm"])
        self.assertIsNone(blocked["reference_projection_m"])
