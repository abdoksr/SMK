"""P16. Verify service, loading and private routes on new synthetic dimensions."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

from shapely import Polygon, box, union_all

from mixed_residential import MixedPlate, _route_check, _units, propose
from mixed_shop import CombinedPlate
from verify_p14 import links


class MixedNetworks(unittest.TestCase):
    def test_shop_lobbies_below_three_floors(self):
        import stepped_levels
        for b in (False,True):
            result = stepped_levels.propose(width=10.7, depth=12.4, court_width=3.2, court_depth=4.1,
                                             start=1, storeys=4, commercial=True, heights=(5.2,3,3,3),
                                             bedrooms=3, balanced=b, profile={"kitchen":"closed",
                                                                            "reception":"moroccan"})
            stacks = [v['floors'] for v in result['variants']]
            self.assertEqual(len({links(s[0]) for s in stacks}), 3)
            for stack in stacks:
                self.assertEqual(len(stack), 5)
                _route_check(stack[0])
                self.assertEqual(sum(1 for o in stack[0]["openings"] if o["kind"]=="door" and not o["b"]),2)

    def ground(self, **options):
        report = propose(court_width=3.1, court_depth=4,
                         profile={"kitchen":"closed"}, **options)
        self.assertTrue(report["feasible"], report["issues"])
        result = [v["floors"][0] for v in report["variants"]]
        self.assertEqual(len(result), 3)
        for floor in result:
            _route_check(floor)
            spaces = [Polygon(c["polygon"]) for c in floor["cells"]]
            solids = [Polygon(w) for k in ("walls","partitions") for w in floor["geometry"][k]]
            doors = [box(*o["box"]) for o in floor["openings"] if o["kind"] != "open"]
            shapes = spaces + solids + doors
            self.assertEqual(sum(p.area for p in shapes), union_all(shapes).area)
            self.assertAlmostEqual(sum(p.area for p in shapes), floor["footprint_area"]*1e6)
        return result

    def test_garage_and_shop_rear_routes(self):
        for source, flags in (("garage", dict(garage=2, side="left")),
                              ("retail", dict(commercial=True, heights=(5.2,3,3),
                                              side="right", balanced=True))):
            with self.subTest(use=source):
                plans = self.ground(width=9.4, depth=11.3, start=1, **flags)
                self.assertEqual(len({links(p) for p in plans}), 3)
                for index, p in enumerate(plans):
                    def adjacent(n):
                        return {o["a"]+o["b"]-n for o in p["openings"]
                                if o["kind"] == "door" and n in (o["a"],o["b"]) and o["b"]}
                    roles = {c["number"]: c["role"] for c in p["cells"]}
                    wc = next(n for n in roles if roles[n]=="wc")
                    main = next(n for n in roles if roles[n]==source)
                    self.assertEqual(len(adjacent(wc)), 1)
                    route, = adjacent(wc)
                    if index == 0:
                        self.assertEqual(route, main)
                        continue
                    self.assertEqual(roles[route], "corridor")
                    self.assertIn(main, adjacent(route))
                    # B has a delivery door in the WC lobby. C keeps it
                    # independent with only two doors to the compact lobby.
                    self.assertEqual(sum(roles[n]=="storage" for n in adjacent(route)),
                                     int(index == 1))
                    self.assertEqual(sum(roles[n]=="storage" for n in adjacent(main)), index)
                # Simulate a blocked turn. Door labels and clear widths do
                # not change, yet a route must no longer be reported.
                blocked = deepcopy(plans[2])
                room = next(c for c in blocked["cells"] if c["number"] == route)
                blocked["objects"].append(dict(kind="storage",cell=route,polygon=room["polygon"]))
                with self.assertRaisesRegex(ValueError, "service_route"):
                    _route_check(blocked)

    def test_private_wardrobe_and_kitchen_service(self):
        for unit, side in (("flats","right"), ("duplex","left")):
            with self.subTest(unit=unit):
                plans = self.ground(width=12.1, depth=12, units=unit, side=side, balanced=side=="left")
                self.assertEqual(len({links(p) for p in plans}), 3)
                for i, floor in enumerate(plans):
                    edges = links(floor)
                    self.assertIn(("bedroom","corridor"), edges)
                    self.assertIn(("corridor","kitchen"), edges)
                    self.assertEqual(("kitchen","living") in edges, i==1)
                    self.assertEqual(("bedroom","storage") in edges, i==2)
                    if i == 2:
                        bed = next(c for c in floor["cells"] if c["role"]=="bedroom")
                        self.assertGreaterEqual(Polygon(bed["polygon"]).area, 12e6)
                        door, = [o for o in floor["openings"] if o["kind"]=="door" and o["b"]==bed["number"]]
                        self.assertTrue(any(obj["cell"]==door["a"] and obj["kind"]=="wardrobe"
                                            for obj in floor["objects"]))

    def test_combined_shop_closes_indirect_bypasses(self):
        report = propose(width=11.2,depth=11.8,court_width=3,court_depth=4,garage=1,
                         side="left",start=1,commercial=True,plate_cls=CombinedPlate)
        self.assertEqual(len(report["variants"]), 3)
        floors = report["variants"][1]["floors"]
        ground = floors[0]
        self.assertTrue({("entry","street"),("garage","street"),("retail","street")} <= links(ground))
        roles = {c["number"]: c["role"] for c in ground["cells"]}
        wc = next(n for n in roles if roles[n] == "wc")
        lobby = next(o["b"] for o in ground["openings"] if o["a"]==wc and o["kind"]=="door")
        bay = next(n for n in roles if roles[n] == "garage")
        ground["openings"].append(dict(kind="door",a=bay,b=lobby,clear=850))
        with self.assertRaisesRegex(ValueError,"mixed_access"):
            _units(SimpleNamespace(units="family",combined=True),floors)

    def test_alternative_failure_keeps_only_revalidated_direct_paths(self):
        class NoLobby(MixedPlate):
            def services(self, access):
                super().services(access)
                if self.service_lobby:
                    raise ValueError("service_route")

        plans = self.ground(width=9.4,depth=11.3,start=1,garage=2,plate_cls=NoLobby)
        self.assertEqual(len({links(p) for p in plans}), 1)
        self.assertTrue(all(("garage","wc") in links(p) for p in plans))
