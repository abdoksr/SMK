"""Door clearances, room boundaries, facade openings and changes of program."""
from pathlib import Path
import unittest

from brief_interpreter import analyse
from studio_plan import generate, area_mm2


SOURCE = Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")


def plan(text=SOURCE):
    result = analyse(text)
    return generate(result["rooms"][::-1], result["envelope"])


class Geometry(unittest.TestCase):
    def test_floor_balance_and_threshold(self):
        p = plan()
        g = p["geometry"]
        self.assertEqual(sum(area_mm2(q) for q in g["partitions"]), 320000)
        self.assertEqual(p["threshold_area"], .09)
        self.assertEqual(p["internal_area"], 30.36)
        self.assertEqual(sum(c["area_mm2"] for c in p["cells"]), 29950000)
        self.assertEqual(p["requested_area"], 30)
        self.assertEqual([c["role"] for c in p["cells"]], ["entry", "living", "kitchen", "bath"])

    def test_wall_gaps_align_with_clearances_and_window_width(self):
        for width in (800, 850, 900):
            p = plan(SOURCE.replace("80 cm", str(width)+" mm"))
            g = p["geometry"]
            doors = g["doors"]
            self.assertEqual(doors[1][0][0]-doors[0][1][0], 900)
            self.assertEqual(doors[4][0][1]-doors[5][2][1], width)
            self.assertEqual(doors[4][0][0], p["cells"][0]["polygon"][1][0])
            self.assertLessEqual(doors[6][2][1], doors[5][0][1])
            north = sorted(q for q in g["walls"] if q[0][1] == 4800)
            south = sorted(q for q in g["walls"] if q[0][1] == 0)
            self.assertEqual([b[0][0]-a[1][0] for a, b in zip(north, north[1:])], [1100, 1000, 600])
            self.assertEqual(south[1][0][0]-south[0][1][0], 2400)
            self.assertEqual(g["windows"][0][1][0]-g["windows"][0][0][0], 2400)

    def test_other_program_is_recomputed_not_rescaled(self):
        other = (SOURCE.replace("7 x 5", "7,5 x 5,2").replace("20 cm", "25 cm")
                 .replace("10 cm", "12 cm").replace("3 m²", "3,6 m²").replace("5 m²", "5,8 m²"))
        p = plan(other)
        self.assertEqual((p["width"], p["depth"]), (7.5, 5.2))
        self.assertEqual([p["cells"][i]["area"] for i in (0, 2, 3)], [3.6, 5.8, 4])
        self.assertEqual(p["geometry"]["walls"][0][1][0], 250)
        self.assertNotEqual(p["cells"][0]["polygon"], plan()["cells"][0]["polygon"])
        self.assertEqual(p["door"], 800)
        self.assertEqual(p["area"], 32.41)

    def test_incompatible_area_or_door_fails(self):
        for brief in (SOURCE.replace("7 x 5", "4 x 3"), SOURCE.replace("80 cm", "160 cm"),
                      SOURCE.replace("4 m²", "1 m²"), SOURCE.replace("3 m²", "0,4 m²")):
            with self.assertRaises(ValueError):
                plan(brief)
