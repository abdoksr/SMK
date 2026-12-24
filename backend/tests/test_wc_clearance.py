"""Recompute the WC use area from the pan and floor, independently of the solver."""

import unittest
from copy import deepcopy
from io import StringIO
from itertools import pairwise

import ezdxf
from architecture_brief import interpret
from architecture_cad import _strokes
from architecture_engine import evaluate
from architecture_files import dxf
from plan_geometry import reflect
from plan_quality import audit, private_route
from shapely import LineString, Polygon, box
from side_entry import transpose
from spatial_ifc import export

BRIEFS = {
    "T2": (9, 7.2, (4, 22, 8, 12, 5, 1.5, 3.5)),
    "T3": (12, 7.8, (5, 26, 10, 13, 12, 6, 2, 7)),
}


def brief(width, depth, areas):
    bedrooms = ["Chambre"] if len(areas) == 7 else ["Chambre 1", "Chambre 2"]
    names = ["Entrée", "Séjour", "Cuisine", *bedrooms, "Salle de bain", "WC", "Dégagement"]
    return (
        f"Enveloppe extérieure : {width} m x {depth} m.\n"
        "Murs extérieurs : 25 cm. Cloisons : 10 cm.\n"
        "Programme (surfaces utiles) :\n"
        + "".join(f"- {name} : {value} m²\n" for name, value in zip(names, areas, strict=True))
        + "Contraintes :\n- Entrée au nord.\n- Séjour au sud.\n"
    )


class WCClearance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {}
        for name, dims in BRIEFS.items():
            text = brief(*dims)
            parsed = interpret(text)
            for balanced in (False, True):
                cls.results[name, balanced] = evaluate(
                    text, parsed["rooms"], parsed["envelope"], balanced=balanced
                )

    def measure(self, plan):
        rooms = {c["role"]: c for c in plan["cells"]}
        wc = rooms["wc"]
        room = Polygon(wc["polygon"])
        (pan,) = [
            Polygon(o["polygon"])
            for o in plan["objects"]
            if o["cell"] == wc["number"] and o["kind"] == "toilet"
        ]
        # The rear short edge touches the wall. Construct the exact square
        # against the opposite short edge without using a stored approach.
        self.assertTrue(room.covers(pan))
        corners = list(pan.exterior.coords)
        edges = [LineString([a, b]) for a, b in pairwise(corners)]
        self.assertEqual(sorted(edge.length for edge in edges), [390, 390, 655, 655])
        (rear,) = [edge for edge in edges if edge.length == 390 and room.boundary.covers(edge)]
        (front,) = [edge for edge in edges if edge.length == 390 and edge is not rear]
        self.assertEqual(front.distance(rear), 655)
        # Move 400 mm normal to the front edge, then centre an 800 mm square.
        x, y = front.centroid.coords[0]
        x += 400 * (x - rear.centroid.x) / 655
        y += 400 * (y - rear.centroid.y) / 655
        zone = box(x - 400, y - 400, x + 400, y + 400)
        self.assertTrue(room.covers(zone))
        self.assertEqual(zone.intersection(pan).length, 390)
        for obj in plan["objects"]:
            self.assertEqual(zone.intersection(Polygon(obj["polygon"])).area, 0, obj["kind"])
        for op in plan["openings"]:
            if op.get("swing"):
                self.assertEqual(zone.intersection(Polygon(op["swing"])).area, 0)
        (door,) = [
            op
            for op in plan["openings"]
            if op["kind"] == "door" and {op["a"], op["b"]} == {wc["number"], rooms["corridor"]["number"]}
        ]
        l, b, u, v = door["box"]
        net = max(u - l, v - b) - 2 * 50
        self.assertEqual(net, door["clear"])
        self.assertGreaterEqual(net, 800)
        self.assertTrue(door.get("sliding") or door.get("swing"))
        if door.get("folding"):
            movement = Polygon(door["swing"])
            self.assertTrue(room.union(box(*door["box"])).covers(movement))
            self.assertGreaterEqual(movement.distance(zone), 50)
        return door, zone

    def test_all_variants_in_both_modes(self):
        for (name, balanced), (report, plans) in self.results.items():
            with self.subTest(name=name, balanced=balanced):
                self.assertEqual(len(plans), 3, report["issues"])
                self.assertEqual(len({p["id"] for p in plans}), 3)
                self.assertFalse(report.get("via_living"))
                for plan in plans:
                    self.assertEqual(plan["wc_clearance_mm"], 800)
                    self.assertTrue(private_route(plan))
                    self.measure(plan)

    def compact_plan(self):
        report, plans = self.results["T2", False]
        self.assertEqual(len(plans), 3, report["issues"])
        return plans[0]

    def test_mirror_and_quarter_turn_preserve_clearance(self):
        plan = self.compact_plan()
        mirrored = reflect(deepcopy(plan), south=True)
        rotated = transpose(deepcopy(mirrored))
        for candidate in (mirrored, rotated):
            self.assertFalse([item for item in audit(candidate) if item["severity"] == "critical"])
            self.measure(candidate)

    def test_compact_fold_exports(self):
        plan = self.compact_plan()
        door, zone = self.measure(plan)
        self.assertTrue(door.get("folding"))
        (fold,) = [row for row in export([plan]).splitlines() if b".DOUBLE_DOOR_FOLDING." in row]
        self.assertIn(b"=IFCDOOR(", fold)
        self.assertIn(b",900.,.DOOR.,.DOUBLE_DOOR_FOLDING.", fold)
        doc = ezdxf.read(StringIO(dxf(plan).decode("utf-8")))
        self.assertEqual(doc.units, ezdxf.units.MM)
        self.assertFalse(doc.audit().has_errors)
        lines = [LineString(path) for path in _strokes(doc.modelspace().groupby("layer")["SMK-PORTES"])]
        for line in lines:
            self.assertTrue(line.disjoint(zone))
        # The two folded chains are open paths, separate from the closed jambs.
        movement = Polygon(door["swing"])
        # 900 mm opening less two 12 mm profiles, 8 leaves in total.
        # The full 128 mm deployment occupies 90 mm in the 100 mm reveal
        # and projects another 38 mm into the WC.
        self.assertEqual(movement.area, 876 * 128)
        self.assertEqual(movement.intersection(box(*door["box"])).area, 876 * 90)
        chains = [line for line in lines if not line.is_closed and movement.covers(line)]
        self.assertEqual(len(chains), 2)
        self.assertEqual([len(line.coords) - 1 for line in chains], [4, 4])
        l, b, u, v = door["box"]
        stack = 12 + 4 * 8 + 6
        self.assertEqual(max(u - l, v - b) - 2 * stack, door["clear"])
