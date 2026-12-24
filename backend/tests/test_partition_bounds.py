"""Independent checks on the two-band bound. No solver success inferred from a pass."""

import json
import unittest
from copy import deepcopy

from architecture_brief import interpret
from partition_bounds import _strip_max, two_band_excess
from plan_solver import expand
from plan_trials import SOURCE

TWO_BATHS = """Programme :
- Entrée : 5 m²
- Séjour : 26 m²
- Cuisine : 10 m²
- Chambre 1 : 13 m²
- Chambre 2 : 12 m²
- Salle de bain : 6 m²
- WC : 2 m²
- Dégagement : 7 m²
- Salle d'eau : 4 m²
"""
SIZE = (13000, 8000, 250, 100, 800)


class PartitionBounds(unittest.TestCase):
    def test_proof_for_both_kitchens_and_languages(self):
        rows = expand(interpret(TWO_BATHS)["rooms"])
        stored = deepcopy(rows)
        plain = two_band_excess(rows, SIZE)
        self.assertEqual(rows, stored)
        self.assertEqual(
            (plain.inside, plain.requested, plain.usable_max, plain.required),
            (93_750_000, 85_000_000, 89_250_000, 4_500_000),
        )
        closed = two_band_excess(
            expand(interpret(TWO_BATHS.replace("Cuisine", "Cuisine fermée"))["rooms"]), SIZE
        )
        self.assertEqual((plain.partition_max, plain.excess), (3_034_600, 1_465_400))
        self.assertEqual((closed.partition_max, closed.excess), (3_913_700, 586_300))
        for lang, family, punctuation in (("fr", "deux bandes", ","), ("en", "two-band", ".")):
            reason, correction = plain.explain(lang, closed_bound=closed)
            self.assertIn(family, reason)
            self.assertTrue(correction)
            for amount in ("93.75", "89.25", "4.50", "3.0346", "3.9137"):
                self.assertIn(amount.replace(".", punctuation), reason)

    def test_limit_is_strict_and_other_families_are_not_classified(self):
        rows = expand(interpret(TWO_BATHS)["rooms"])
        # 11 756 x 7 850 = 89 250 000 + 3 034 600 mm², exactly the upper bound.
        self.assertIsNone(two_band_excess(rows, (12256, 8350, *SIZE[2:])))
        self.assertEqual(two_band_excess(rows, (12257, 8350, *SIZE[2:])).excess, 7850)
        self.assertIsNone(two_band_excess(rows[:-1] + [dict(rows[-1], role="patio")], SIZE))
        self.assertIsNone(two_band_excess(rows, (*SIZE[:-1], 799)))
        # A different diagnostic should handle a room unable to fit the minimum bay.
        self.assertIsNone(two_band_excess(rows[:-1] + [dict(rows[-1], target=100_000)], SIZE))

    def test_upper_bound_covers_all_integer_depths_including_four_sided_wc(self):
        # For fixed depth, the widest admissible rectangle has the most wall area.
        # Compute areas independently from the outer and inner rectangles.
        for width, depth, area, wc, axial in (
            (2550, 2850, 13_650_000, False, False),
            (1460, 2100, 6_300_000, False, False),
            (1800, 1450, 10_500_000, False, False),
            (975, 1500, 2_101_549, True, False),
            (975, 1500, 2_101_549, True, True),
        ):
            for t in (60, 100, 250):
                ceiling = _strip_max(area, width, depth, t, wc=wc, axial=axial)
                for y in range(depth, area // width + 1):
                    x = area // y
                    outer = (x + t * (2 if axial else 1)) * (y + t * (2 if wc else 1))
                    self.assertLessEqual(outer - x * y, ceiling)

    def test_lateral_entry_and_indirect_family_have_conservative_allowances(self):
        rows = expand(interpret(TWO_BATHS)["rooms"])
        overhead = two_band_excess(rows, SIZE, lateral=True)
        self.assertGreater(overhead.partition_max, two_band_excess(rows, SIZE).partition_max)
        self.assertEqual(overhead, two_band_excess(rows, (8000, 13000, *SIZE[2:]), lateral=True))
        # With one bathroom, indirect layouts can use a 1460 mm wet bay.
        direct = two_band_excess(rows[:-1], SIZE)
        self.assertGreaterEqual(
            direct.partition_max, 800_200 + 759_100 + 450_000 + 100 * (1460 + 6300000 // 1460 + 100)
        )

    def test_no_excess_for_any_of_the_35_solved_regression_programmes(self):
        programmes = json.loads(SOURCE.read_text(encoding="utf-8"))["programs"]
        for code, (source, _, entrance) in programmes.items():
            with self.subTest(code=code):
                parsed = interpret(source)
                env = parsed["envelope"]
                size = [
                    round(env.get(k, 0.8) * 1000) for k in ("width", "depth", "wall", "partition", "min_door")
                ]
                self.assertIsNone(
                    two_band_excess(expand(parsed["rooms"]), size, lateral=entrance in ("E", "O"))
                )
