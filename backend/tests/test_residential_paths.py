"""P14 family homes. Check functional paths, not names, coordinates or leaf types."""
from copy import deepcopy
import unittest

from shapely import LineString, Polygon, box, union_all

from comfort import _reach
from dining import dining_valid
from residential_geometry import _screened
from stepped_levels import propose


def paths(plan):
    """Only count connections crossed by the centre of an 800 mm clear path."""
    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    roles = {c["number"]: c["role"] for c in plan["cells"]}
    obstacles = union_all([Polygon(obj["polygon"]) for obj in plan["objects"]])
    reach = _reach(plan, floors, obstacles)
    links = set()
    for op in plan["openings"]:
        if op["kind"] == "window" or op["clear"] < 800 or not op["b"]:
            continue
        x, y, r, t = op["box"]
        crossing = (LineString([(x,y),(r,t)]) if x == r or y == t else box(x,y,r,t).centroid)
        if reach.intersects(crossing):
            links.add(frozenset((roles[op["a"]], roles[op["b"]])))
    return frozenset(links)


class FamilyPaths(unittest.TestCase):
    def test_reception_service_and_guest_access(self):
        for balanced, side in ((False, "left"), (True, "right")):
            for style, kitchen in (("modern", "open"), ("moroccan", "semi"), ("both", "courtyard")):
                with self.subTest(side=side, reception=style, kitchen=kitchen):
                    result = propose(width=8, depth=10, court_width=3, court_depth=4,
                                     balanced=balanced, side=side,
                                     profile=dict(reception=style, kitchen=kitchen, privacy=True))
                    variants = result["variants"]
                    self.assertEqual(len(variants), 3, result["issues"])
                    floors = [v["floors"][0] for v in variants]
                    networks = [paths(p) for p in floors]
                    self.assertEqual(len(set(networks)), 3)
                    for plan, network, option in zip(floors, networks, variants):
                        self.assertTrue(_screened(plan))
                        self.assertTrue(dining_valid(plan))
                        self.assertIn({"entry", "corridor"}, network)
                        self.assertIn({"stairs", "corridor"}, network)
                        self.assertNotIn({"entry", "kitchen"}, network)
                        self.assertEqual(option["residential"]["guest_door"], {"entry", "living"} in network)
                        self.assertEqual(option["residential"]["service_door"],
                                         kitchen == "courtyard" and {"living", "kitchen"} in network)
                    classic, service, guest = networks
                    self.assertIn({"corridor","living"}, classic)
                    self.assertIn({"corridor","kitchen"}, service)
                    self.assertIn({"living","kitchen"}, service)
                    self.assertIn({"entry","living"}, guest)
                    self.assertNotIn({"corridor","living"}, guest)

                    # Remove only the short cross-wall inside the entrance.
                    # Direct views through the open door must now fail the proof.
                    unshielded = deepcopy(floors[2])
                    entry = next(Polygon(c["polygon"]) for c in unshielded["cells"] if c["role"] == "entry")
                    parts = unshielded["geometry"]["partitions"]
                    screens = [w for w in parts if entry.envelope.covers(Polygon(w))]
                    self.assertEqual(len(screens), 1)
                    parts.remove(screens[0])
                    self.assertFalse(_screened(unshielded))
