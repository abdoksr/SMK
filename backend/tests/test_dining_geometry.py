"""Measure both dining rows, the swept chairs and the actual DXF furniture."""

from copy import deepcopy
from io import StringIO
from itertools import combinations
import unittest

import ezdxf
from shapely import LineString, Polygon, box, union_all
from shapely.affinity import affine_transform, translate

from architecture_brief import interpret
from architecture_cad import _strokes
from architecture_engine import evaluate
from architecture_files import dxf
from furnishing import dining_valid


BRIEF = """Enveloppe extérieure : 9 m x 7,2 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Programme :
- Entrée : 4 m²
- Séjour : 22 m²
- Cuisine : 8 m²
- Chambre : 12 m²
- Salle de bain : 5 m²
- WC : 1,5 m²
- Dégagement : 3,5 m²
Contraintes :
- Entrée au nord.
- Séjour au sud.
- Table de {seats} places."""


def shapes(plan, kind):
    return [Polygon(o["polygon"]) for o in plan["objects"] if o["kind"] == kind]


def along_table(plan):
    """Use the long edge as X. Swapping axes also maps local measurements back."""
    (table,) = shapes(plan, "dining_table")
    x, y, r, t = table.bounds
    if t - y > r - x:
        return lambda shape: affine_transform(shape, [0, 1, 1, 0, 0, 0])
    return lambda shape: shape


class DiningGeometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.options = {}
        for seats in (4, 6):
            text = BRIEF.format(seats=seats)
            brief = interpret(text)
            for balanced in (False, True):
                report, plans = evaluate(text, brief["rooms"], brief["envelope"], balanced=balanced)
                if len({p["id"] for p in plans}) != 3:
                    raise AssertionError(report)
                cls.options[seats, balanced] = plans

    def test_measured_sweeps_aisles_and_lounge(self):
        for (seats, balanced), plans in self.options.items():
            for plan in plans:
                with self.subTest(seats=seats, balanced=balanced, option=plan["id"]):
                    self.check_fit(plan, seats)

    def check_fit(self, plan, seats):
        self.assertTrue(dining_valid(plan))
        align = along_table(plan)
        room = next(c for c in plan["cells"] if c["role"] == "living")
        living = align(Polygon(room["polygon"]))
        (table,) = map(align, shapes(plan, "dining_table"))
        chairs = list(map(align, shapes(plan, "dining_chair")))
        (sofa,) = map(align, shapes(plan, "sofa"))
        (coffee,) = map(align, shapes(plan, "table"))
        self.assertEqual(sofa.area, 750 * 1820)
        self.assertEqual(coffee.area, 620 * 820)
        self.assertGreaterEqual(sofa.distance(coffee), 300)
        x, y, r, t = table.bounds
        self.assertEqual((r - x, t - y), (300 * seats, 750))
        self.assertEqual(len(chairs), seats)
        swept, rows = [], {-1: [], 1: []}
        for chair in chairs:
            self.assertEqual(chair.area, 430 * 430)
            self.assertEqual(chair.distance(table), 45)
            side = 1 if chair.centroid.y > table.centroid.y else -1
            rows[side].append(chair.centroid.x)
            pulled = translate(chair, yoff=side * 450)
            swept.append(chair.union(pulled).convex_hull)
        for row in rows.values():
            self.assertEqual(sorted(row), [x + 300 + 600 * i for i in range(seats // 2)])
        _, low, _, high = union_all(swept).bounds
        aisles = [box(x - 800, low, x, high), box(r, low, r + 800, high)]
        parts = [table, *swept, *aisles, sofa, coffee]
        self.assertTrue(all(living.covers(part) for part in parts))
        for a, b in combinations(parts, 2):
            self.assertEqual(a.intersection(b).area, 0)
        reserved = union_all([table, *swept, *aisles])
        obstacles = [
            Polygon(o["polygon"])
            for o in plan["objects"]
            if o["kind"] not in ("dining_chair", "dining_table")
        ]
        obstacles.extend(Polygon(o["swing"]) for o in plan["openings"] if o.get("swing"))
        self.assertEqual(reserved.intersection(align(union_all(obstacles))).area, 0)

    def test_dxf_has_every_outline_and_no_abandoned_lounge_strokes(self):
        for (seats, balanced), plans in self.options.items():
            for plan in plans:
                with self.subTest(seats=seats, balanced=balanced, option=plan["id"]):
                    room = next(c for c in plan["cells"] if c["role"] == "living")
                    items = [Polygon(o["polygon"]) for o in plan["objects"] if o["cell"] == room["number"]]
                    doc = ezdxf.read(StringIO(dxf(plan).decode("utf-8")))
                    lines = _strokes(doc.modelspace().groupby("layer")["SMK-MOBILIER"])
                    drawing = union_all([LineString(line) for line in lines])
                    for part in items:
                        self.assertTrue(drawing.covers(part.boundary))
                    for chair in shapes(plan, "dining_chair"):
                        self.assertEqual(drawing.intersection(chair).length - chair.length, 430)
                    inside = drawing.intersection(Polygon(room["polygon"]).buffer(-1))
                    self.assertTrue(union_all(items).covers(inside))

    def test_missing_forged_or_overlapping_items_rejected(self):
        for seats in (4, 6):
            for fault in ("no table", "no chair", "duplicate seat", "tiny chair", "wrong capacity"):
                with self.subTest(seats=seats, fault=fault):
                    plan = deepcopy(self.options[seats, False][0])
                    objects = plan["objects"]
                    chairs = [o for o in objects if o["kind"] == "dining_chair"]
                    if fault == "no table":
                        objects.remove(next(o for o in objects if o["kind"] == "dining_table"))
                    elif fault == "no chair":
                        objects.remove(chairs[0])
                    elif fault == "duplicate seat":
                        chairs[0]["polygon"] = chairs[1]["polygon"]
                    elif fault == "tiny chair":
                        chairs[0]["polygon"] = list(
                            Polygon(chairs[0]["polygon"]).buffer(-100).exterior.coords
                        )[:-1]
                    else:
                        plan["dining_seats"] = 10 - seats
                    self.assertFalse(dining_valid(plan))

    def test_one_millimetre_short_at_either_end_or_behind_either_row(self):
        for seats in (4, 6):
            source = self.options[seats, True][0]
            align = along_table(source)
            x, y, r, t = align(shapes(source, "dining_table")[0]).bounds
            for end in (x - 800, r + 799):
                plan = deepcopy(source)
                barrier = align(box(end, y, end + 1, t))
                plan["objects"].append(dict(kind="cabinet", polygon=list(barrier.exterior.coords)[:-1]))
                self.assertFalse(dining_valid(plan))
            for chair in map(align, shapes(source, "dining_chair")):
                a, b, u, v = chair.bounds
                edge = b - 450 if v < y else v + 449
                plan = deepcopy(source)
                swing = align(box(a, edge, u, edge + 1))
                door = next(o for o in plan["openings"] if o.get("swing"))
                door["swing"] = list(swing.exterior.coords)[:-1]
                self.assertFalse(dining_valid(plan))
