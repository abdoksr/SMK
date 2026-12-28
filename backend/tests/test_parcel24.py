"""P24. Check the actual lot at both ends, independently of the P16 benchmark."""
from copy import deepcopy
import unittest

from shapely import Polygon, box, union_all

from parcel_geometry import shell
from residential_climate import assess
from tests.test_parcel17 import parts, study
from verify_p16 import CASES


class RearCourt(unittest.TestCase):
    def test_taper_on_both_sides_and_both_modes(self):
        for left in (False, True):
            case = CASES[-2].text
            if left:
                case = case.replace("droite", "gauche")
            lot = Polygon([(0, 0), (11000, 0), (11000, 12000), (2000, 12000)]) if left else Polygon(
                [(0, 0), (11000, 0), (9000, 12000), (0, 12000)])
            x = 2000 if left else 6000
            target = box(x, 8000, x + 3000, 12000)
            old_x = 0 if left else 8000
            wrongly_anchored = box(old_x, 8000, old_x + 3000, 12000)
            self.assertAlmostEqual(lot.intersection(wrongly_anchored).area / 1e6, 16/3)
            for balanced in (False, True):
                with self.subTest(left=left, balanced=balanced):
                    report, stacks = study(case + " Terrain de 120 m².", width=11, balanced=balanced)
                    self.assertTrue(report["ready"], report["warnings"])
                    self.assertEqual(len(stacks), 3)
                    for choice, stack in zip(report["choices"], stacks, strict=True):
                        self.assertEqual(choice["climate"]["site_m2"], 120)
                        self.assertEqual(choice["climate"]["court_m2"], 12)
                        self.assertEqual(len(stack), 4)
                        for plan in stack:
                            self.assertTrue(Polygon(plan["plot_mm"]).equals(lot))
                            self.assertTrue(box(*plan["court_mm"]).equals(target))
                            sheets = parts(plan)
                            drawn = union_all(sheets)
                            self.assertEqual(drawn.area, sum(g.area for g in sheets))
                            self.assertTrue(lot.covers(drawn))
                            self.assertEqual(drawn.intersection(target).area, 0)
                            self.assertEqual(lot.difference(drawn.union(target)).area, 5_880_000)
                    for orientation in ("est", "ouest"):
                        report = assess(stacks[0], phrase=f"Marrakech, façade sur rue vers l'{orientation}", rules=[])
                        self.assertEqual(report["solar"]["court_shade_pct"] is not None,
                                         orientation == ("ouest" if left else "est"))
                    # A smaller or shifted void entirely within the site used
                    # to pass the envelope check when the corner was wrong.
                    for dx in (-100 if not left else 100, 0):
                        plan = deepcopy(stacks[0][0])
                        plan["court_mm"][0] += dx
                        plan["court_mm"][2] += dx
                        if not dx:
                            plan["court_mm"][1] += 10
                        self.assertTrue(lot.covers(box(*plan["court_mm"])))
                        with self.assertRaisesRegex(ValueError, "court position"):
                            shell(plan)
                    bad, stacks = study(case + " Terrain de 132 m².", width=11, balanced=balanced)
                    self.assertFalse(stacks)
                    self.assertIn("120 m²", bad["warnings"][-1])

    def test_recess_and_chamfer_remove_different_areas(self):
        for profile, area in (("décroché", 150), ("pan coupé", 153)):
            brief = (f"Maison marocaine R+2, terrain 12 × 13 m, {profile} avant droit de 2 × 3 m, "
                     f"cour 3 × 4 m au fond à gauche, 3 chambres, séjour moderne, cuisine fermée.")
            report, stacks = study(brief + f" Terrain de {area} m².")
            self.assertTrue(stacks, report["warnings"])
            self.assertEqual(report["choices"][0]["climate"]["site_m2"], area)
            bad, stacks = study(brief + " Terrain de 156 m².")
            self.assertFalse(stacks)
            self.assertIn(f"{area} m²", bad["warnings"][-1])
