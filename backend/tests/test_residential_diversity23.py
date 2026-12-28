"""Direct circulation and stair options measured on generated homes in mm."""
from unittest import TestCase

from shapely import Polygon

from corner_stair import coordinate
from dining import dining_valid
from plan_circulation import links, walkable
from residential_edit import snapshot, target_m2
from stepped_levels import propose


def study(balanced, *, privacy=False, **changes):
    request = dict(width=8, depth=10, court_width=3, court_depth=4,
                   heights=(2.56,)*3, side="right", stair_kind="l", bedrooms=3,
                   profile=dict(reception="modern", kitchen="open", privacy=privacy))
    result = propose(**{**request, **changes}, balanced=balanced)
    return [v["floors"] for v in result["variants"]]


class ResidentialDiversity(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.standard = study(False)
        cls.balanced = study(True)

    def test_six_verified_ground_networks_not_door_styles_or_position_shifts(self):
        networks = []
        for stacks in (self.standard, self.balanced):
            self.assertEqual(len(stacks), 3)
            for stack in stacks:
                ground = stack[0]
                self.assertTrue(dining_valid(ground))
                self.assertEqual(links(ground), walkable(ground))
                networks.append(walkable(ground))
                self.assertTrue(all(o["clear"] >= 800 for o in ground["openings"] if o["kind"]=="door"))
        self.assertEqual(len(set(networks)), 6)
        # The additional routes include independent grocery access and
        # reception with a return to the stair outside the kitchen.
        self.assertIn(("entry", "kitchen"), networks[3])
        self.assertNotIn(("corridor", "kitchen"), networks[3])
        self.assertIn(("corridor", "kitchen"), networks[4])
        self.assertTrue({("entry","living"), ("corridor","living")} <= networks[5])

    def test_living_has_street_and_court_windows_with_independent_court_door(self):
        for stack in self.balanced[:2]:
            floor = stack[0]
            roles = {room["number"]:room["role"] for room in floor["cells"]}
            windows = [o["box"] for o in floor["openings"]
                       if o["kind"]=="window" and roles[o["a"]]=="living"]
            self.assertTrue(any(y==0 for x,y,r,t in windows))
            self.assertTrue(any(t==floor["court_mm"][1] for x,y,r,t in windows))
            door, = (o for o in floor["openings"] if o.get("court_access"))
            self.assertEqual(roles[door["a"]], "corridor")

    def test_stair_turn_changes_location_without_changing_rise_or_landings(self):
        flight_shapes = set()
        for stack in self.balanced:
            check = coordinate(stack, "fr")
            self.assertEqual((check["risers"], check["rise_mm"], check["going_mm"]), (16,160,280))
            self.assertEqual(check["clearance_mm"], 2380)
            self.assertEqual(len({tuple(p["level"]["stairs"]["box"]) for p in stack}), 1)
            for p in stack:
                space, = [c for c in p["cells"] if c["role"]=="stairs"]
                self.assertEqual(Polygon(space["polygon"]).area, 4_920_000)
            flight_shapes.add((check["width_mm"],check["depth_mm"]))
        self.assertEqual(len(flight_shapes), 3)

    def test_mirror_and_new_dimensions_do_not_count_as_new_routes(self):
        reference = {walkable(stack[0]) for stack in self.balanced}
        for options in (dict(side="left"), dict(width=8.6, depth=11, court_width=3.5, bedrooms=4)):
            stacks = study(True, **options)
            self.assertEqual({walkable(stack[0]) for stack in stacks}, reference)

    def test_privacy_and_specific_area_override_route_preferences(self):
        from residential_geometry import _screened
        private = study(True, privacy=True)
        self.assertEqual(len(private), 3)
        self.assertEqual(len({walkable(stack[0]) for stack in private}), 3)
        for stack in private:
            self.assertTrue(_screened(stack[0]))
            self.assertNotIn(("entry","kitchen"), links(stack[0]))
        current = target_m2.set(17.5)
        try:
            stacks = study(True)
            self.assertEqual(len(stacks), 3)
            for stack in stacks:
                self.assertAlmostEqual(snapshot(stack)["salon_m2"], 17.5, delta=.01)
        finally:
            target_m2.reset(current)
