"""Additional parcel coverage checks. Never change the P16 expected footprint."""

import io
import unittest
from copy import deepcopy

import ezdxf
from shapely import Polygon, box, union_all

from guide import parse
from guide_files import dxf, pdf, svg
from guide_service import Review, evaluate
from parcel_geometry import layout, read
from plan_quality import audit
from regulation_checks import _coverage, _void
from verify_p16 import CASES, inspect


def study(text, width=12, balanced=False):
    turns = []
    for _ in range(12):
        req = Review(text=text, answers=turns, balanced=balanced)
        result, stacks = evaluate(req, "synthetic", {"project_id": "acceptance"})
        if not result.get("question"):
            return result, stacks
        k = result["question"]["key"]
        val = dict(street=str(width), section="yes", use="home", privacy="no")[k]
        turns.append(dict(key=k, value=val))
    raise AssertionError("unexpected discussion loop")


def parts(p):
    polygons = [Polygon(c["polygon"]) for c in p["cells"]]
    for layer in ("walls", "partitions"):
        polygons.extend(Polygon(c) for c in p["geometry"][layer])
    polygons.extend(box(*o["box"]) for o in p["openings"] if o["kind"] != "open")
    return polygons


class Parcels(unittest.TestCase):
    def test_straight_side_closed_surface_coverage(self):
        c = CASES[-1]
        info, stacks = study(c.text)
        self.assertTrue(info["ready"])
        self.assertEqual(len(stacks), 3)
        for stack in stacks:
            self.assertEqual(inspect(c, stack), "")
            self.assertEqual(_void(stack), (0, 3000, 4000, "left"))
            self.assertEqual(_coverage(stack[0])["plot"], 143000000)
            for p in stack:
                gallery = next(c for c in p["cells"] if c["name"] == "Galerie latérale")
                landing = p["level"]["landing_cell"]
                door = next(o for o in p["openings"] if o["b"] == gallery["number"])
                self.assertTrue(
                    door["sliding"] and door["clear"] >= 800 and door["a"] == landing
                )
                self.assertFalse([e for e in audit(p) if e["severity"] == "critical"])

    def test_corner_court_is_not_clipped_to_pass_the_old_test(self):
        c = CASES[-2]
        result, stacks = study(c.text, 11, True)
        self.assertEqual(len(stacks), 3)
        self.assertIn("5.88", str(result["summary"]))
        lot = Polygon([(0, 0), (11000, 0), (9000, 12000), (0, 12000)])
        for stack in stacks:
            self.assertEqual(inspect(c, stack), "contour ou recouvrement")
            self.assertEqual(_void(stack), (0, 3000, 4000, "right"))
            for p in stack:
                self.assertEqual(p["court_mm"], [6000, 8000, 9000, 12000])
                covered = union_all(parts(p))
                self.assertEqual(covered.area, sum(f.area for f in parts(p)))
                self.assertTrue(lot.covers(covered))
                self.assertEqual(covered.intersection(box(*p["court_mm"])).area, 0)
                self.assertEqual(lot.area - covered.area - 12000000, 5880000)
                self.assertEqual(_coverage(p)["built"], 102120000)
        p = stacks[0][0]
        self.assertIn("svg", str(svg(p))[:120])
        self.assertTrue(pdf(p).startswith(b"%PDF"))
        doc = ezdxf.read(io.StringIO(dxf(p).decode()))
        self.assertEqual(doc.header["$INSUNITS"], 4)
        self.assertFalse(doc.audit().errors)
        q = deepcopy(p)
        q["plot_mm"][0][0] += 40
        self.assertIsNone(_coverage(q))
        with self.assertRaises(ValueError):
            pdf(q)

    def test_cut_and_step_are_distinct_on_either_side(self):
        for left in (True, False):
            for kind, loss in [("pan coupé", 3), ("décroché", 6)]:
                edge = "gauche" if left else "droit"
                side = "droite" if left else "gauche"
                text = (
                    f"Maison marocaine R+2, terrain 12 × 13 m, {kind} avant {edge} de 2 × 3 m, "
                    f"cour 3 × 4 m au fond à {side}, 3 chambres, séjour moderne, cuisine fermée."
                )
                self.assertFalse(parse(text).get("ambiguous"))
                result, stacks = study(text, balanced=left)
                self.assertTrue(result["ready"], result["warnings"])
                self.assertEqual(len(stacks), 3)
                for stack in stacks:
                    x = 0 if left else 12000
                    corner = box(0 if left else 10000, 0, 2000 if left else 12000, 3000)
                    if loss == 3:
                        corner = Polygon(
                            [(x, 0), (2000 if left else 10000, 0), (x, 3000)]
                        )
                    mask = box(0, 0, 12000, 13000).difference(corner)
                    self.assertEqual(_coverage(stack[0])["plot"], (156 - loss) * 1e6)
                    for p in stack:
                        self.assertTrue(Polygon(p["plot_mm"]).equals(mask))
                        self.assertTrue(
                            union_all(parts(p)).equals(
                                mask.difference(box(*p["court_mm"]))
                            )
                        )
                        self.assertFalse(
                            [z for z in audit(p) if z["severity"] == "critical"]
                        )

    def test_unknown_or_conflicting_outlines_do_not_fall_back(self):
        for clause in (
            "terrain irrégulier",
            "pan coupé",
            "fond de 8 m, limite droite oblique et gauche oblique",
            "terrain trapézoïdal, fond de 8 m",
            "limite gauche oblique fond de 12 m",
            "pan coupé avant droit de 15 x 2 m",
        ):
            info, stacks = study(
                CASES[-1].text.split("terrain trapézoïdal")[0]
                + clause
                + ", 3 chambres, séjour moderne, cuisine fermée."
            )
            self.assertFalse(info["ready"])
            self.assertFalse(stacks)
            self.assertTrue(info["warnings"])

    def test_dimensions_cannot_be_replaced_by_assumptions(self):
        def tr(fr, en):
            return fr

        for spec in (
            "limite gauche oblique, fond de 0 m",
            "pan coupe avant gauche de 3 x 14 m",
        ):
            with self.assertRaises(ValueError):
                layout(read(spec, tr), (13, 12), (3, 4), "right", tr)
