from unittest import TestCase
from copy import deepcopy
import guide_service as gs
import household_review as hr
from verify_building21 import study
from shapely import Polygon


class Household(TestCase):
    def test_wet_and_guest_routes_with_overlaid_floors(self):
        for mode in (False,True):
            r, designs=gs.evaluate(study(mode,stair_kind="l"),"test",{})
            self.assertEqual(len(designs),3)
            for s,c in zip(designs,r["choices"],strict=True):
                a=c["household"]
                self.assertEqual(a,s[0]["household"])
                self.assertEqual(len(a["levels"]),4)
                self.assertEqual(sum(l["bedrooms"] for l in a["levels"]),3)
                self.assertEqual(len(a["family_levels"]),1)
                self.assertGreaterEqual(a["upper_patterns"],2)
                self.assertEqual(a["dual"]+a["via_door"],c["climate"]["diagnostics"]["summary"]["dual_total"])
                wet=[Polygon(next(t["polygon"] for t in p["cells"] if t["role"] in ("wc","laundry"))) for p in s]
                common=wet[0]
                for w in wet[1:]:
                    common=common.intersection(w)
                self.assertAlmostEqual(common.area/1e6,a["common_wet_m2"],places=3)
                # No arrival can be inferred when the front door is removed.
                bad=deepcopy(s[0])
                bad["openings"]=[o for o in bad["openings"] if o["b"]]
                self.assertEqual(hr._guest_path(bad),[])
                if a["guest_path"]:
                    self.assertNotIn("Cuisine ouverte",a["guest_path"])
            self.assertTrue(any(c["household"]["guest_path"] for c in r["choices"]))
