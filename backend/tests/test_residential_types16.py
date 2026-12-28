"""P16.2 residential stacks, synthetic dimensions independent of the acceptance corpus."""
from copy import deepcopy
from io import StringIO
import unittest

import ezdxf
from shapely import Polygon, box, union_all

from guide_files import dxf, pdf, section_svg, svg
from residential_climate import assess
from stepped_levels import propose


class ResidentialTypes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.patio = propose(width=12.3, depth=13.8, court_width=3.2, court_depth=3.1,
                            side="center", storeys=4, heights=(3.05, 3, 2.8, 3), bedrooms=5,
                            profile={"reception": "moroccan", "kitchen": "closed"})
        cls.shop = propose(width=11.2, depth=12.8, court_width=3.1, court_depth=4.1,
                           commercial=True, start=1, storeys=4, bedrooms=3, balanced=True,
                           heights=(5.2, 3, 3, 2.9), profile={"kitchen": "open"})

    def test_r3_levels_shop_and_central_void(self):
        for result, bedrooms, heights in ((self.patio, 5, [0,3050,6050,8850,11850]),
                                          (self.shop, 3, [0,5200,8200,11200,14100])):
            self.assertEqual(len(result["variants"]), 3, result["issues"])
            for item in result["variants"]:
                floors = item["floors"]
                self.assertEqual([p["elevation_mm"] for p in floors], heights)
                self.assertEqual(sum(c["role"] == "bedroom" for p in floors for c in p["cells"]), bedrooms)
                self.assertEqual(len({tuple(p["level"]["stairs"]["box"]) for p in floors}), 1)
                self.assertEqual([s["risers"] > 0 for s in item["section"]], [True]*4+[False])
                self.assertEqual([p["label"] for p in floors], ["RDC","R+1","R+2","R+3","Terrasse"])
                street = [o for o in floors[0]["openings"] if o["kind"] == "door" and o["box"][1] == 0]
                self.assertEqual(len(street), 2 if result is self.shop else 1)
                self.assertIn("R+3", section_svg(floors))
                with self.assertRaises(ValueError):
                    section_svg(floors[:-1])

    def test_patio_geometry_including_roof(self):
        for item in self.patio["variants"]:
            stack = item["floors"]
            footprint = box(0,0,12300,13800)
            void = box(*stack[0]["court_mm"])
            self.assertTrue(footprint.contains_properly(void))
            self.assertTrue(void.contains(footprint.centroid))
            self.assertEqual(void.area, 3200*3100)
            for i, p in enumerate(stack):
                self.assertTrue(box(*p["court_mm"]).equals(void))
                shapes = [Polygon(c["polygon"]) for c in p["cells"]]
                shapes += [Polygon(w) for k in ("walls","partitions") for w in p["geometry"][k]]
                shapes += [box(*o["box"]) for o in p["openings"] if o["kind"] != "open"]
                self.assertTrue(union_all(shapes).equals(footprint.difference(void)))
                self.assertEqual(sum(s.area for s in shapes), footprint.area-void.area)
                self.assertEqual(sum(bool(o.get("court_access")) for o in p["openings"]), int(i == 0))
                self.assertFalse(any(z["severity"] == "critical" for z in p["issues"]))
            climate = assess(stack, phrase="Marrakech, façade nord", rules=[])
            self.assertEqual(climate["boundary_openings"], 0)

    def test_patio_exports_and_corruption_detection(self):
        stack = self.patio["variants"][0]["floors"]
        for p in (stack[0], stack[3], stack[4]):
            self.assertIn("Patio" if p is stack[0] else "Vide sur patio", svg(p))
            self.assertTrue(pdf(p).startswith(b"%PDF"))
            model = ezdxf.read(StringIO(dxf(p).decode("utf-8")))
            self.assertFalse(model.audit().errors)
            self.assertEqual(model.header["$INSUNITS"], 4)
        wrong = deepcopy(stack[0])
        wrong["court_mm"][0] += 100
        with self.assertRaises(ValueError):
            pdf(wrong)

    def test_no_implicit_change_to_height_or_position(self):
        args = dict(width=12, depth=14, court_width=3, court_depth=3, side="center")
        for more in (dict(storeys=4), dict(commercial=True, start=1),
                     dict(profile={"kitchen": "courtyard"}), dict(start=1)):
            result = propose(**args, **more)
            self.assertFalse(result["variants"])
            self.assertTrue(result["issues"])
        self.assertFalse(propose(**dict(args, width=9))["variants"])
