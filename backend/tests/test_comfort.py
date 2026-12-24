"""Distinguish room entry, usable fittings and privacy on real SMK sketches."""
from copy import deepcopy
from math import cos, radians, sin
import json
from pathlib import Path
import unittest

from shapely import LineString, Polygon, box, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from comfort import furnish_entrance, review
from levels import generate
from plan_geometry import reflect
from plan_quality import audit
from studio_plan import rect
from test_architecture_engine import data
from test_plan_quality import fixture


ROOT = Path(__file__).parent


def flags(plan):
    return {x["id"] for x in review(plan)}


def plans(text):
    parsed = interpret(text)
    return evaluate(text, parsed["rooms"], parsed["envelope"], balanced=True)[1]


def shape(plan, kind, cell):
    return next(Polygon(o["polygon"]) for o in plan["objects"] if o["cell"] == cell and o["kind"] == kind)


class Comfort(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flats = evaluate(*data("appartement_b"), balanced=True)[1]
        cls.flat = cls.flats[0]
        cls.studio = evaluate(*data("studio"), balanced=True)[1][0]
        cls.others = json.loads((ROOT/"design29.json").read_text(encoding="utf-8"))

    def test_compact_bedroom_wardrobe_and_exact_clearance(self):
        base = evaluate(*data("appartement_76"), balanced=True)[1][0]
        bed = shape(base, "bed", 5)
        wardrobe = shape(base, "wardrobe", 5)
        self.assertGreaterEqual(bed.distance(wardrobe), 800)
        self.assertNotIn("FITTING_ACCESS", flags(base))
        # Rebuild the V2.10 placement. The room itself was accessible even
        # though its wardrobe was cut off by a narrow strip beside the bed.
        for space in (585, 799, 800):
            with self.subTest(space=space):
                old = deepcopy(base)
                obj = next(o for o in old["objects"] if o["kind"] == "bed" and o["cell"] == 5)
                x, _, r, _ = bed.bounds
                y = wardrobe.bounds[3] + space
                obj["polygon"] = rect(x, y, r, y+1400)
                self.assertEqual(audit(old), [])
                warnings = [i["location"] for i in review(old) if i["id"] == "FITTING_ACCESS"]
                self.assertEqual("Chambre 2 · Placard" in warnings, space < 800)

    def test_studio_reaches_the_bed_and_shower(self):
        old = deepcopy(self.studio)
        self.assertNotIn("FITTING_ACCESS", flags(old))
        # Preserve the unobstructed square at the bedside but sever its
        # connecting path. A purely local clearance check would miss this.
        start = next(o for o in old["objects"] if o["kind"] == "wardrobe")
        x, _, r, t = Polygon(start["polygon"]).bounds
        start["polygon"] = rect(x, 900, r, t)
        self.assertEqual(audit(old), [])
        self.assertTrue(any(x["id"] == "FITTING_ACCESS" and "Lit" in x["location"] for x in review(old)))
        self.assertNotIn("ENTRANCE_VIEW", flags(old))

    def test_fitted_storage_actually_interrupts_sightline_without_closing_the_route(self):
        # Synthetic V2.11 floor before entrance storage. Current apartments
        # use a direct hall, so the WC need no longer face the front door.
        legacy = json.loads((ROOT/"comfort_legacy.json").read_text(encoding="utf-8"))
        self.assertEqual(audit(legacy), [])
        self.assertIn("NIGHT_ROUTE", flags(legacy))
        self.assertIn("ENTRANCE_VIEW", flags(legacy))
        entry = next(c["number"] for c in legacy["cells"] if c["role"] == "entry")
        furnish_entrance(legacy, entry)
        self.assertIn("NIGHT_ROUTE", flags(legacy))
        for base, key in ((self.studio, "shower"), (legacy, "toilet")):
            for reverse in (False, True):
                plan = reflect(deepcopy(base), east=reverse)
                door = next(o for o in plan["openings"] if o["kind"] == "door" and not o["b"])
                item = next(o for o in plan["objects"] if o["kind"] == key)
                cabinet = next(o for o in plan["objects"] if o["cell"] == door["a"] and o["kind"] == "wardrobe")
                block = Polygon(cabinet["polygon"])
                sightline = LineString([box(*door["box"]).centroid, Polygon(item["polygon"]).centroid])
                self.assertGreaterEqual(sightline.intersection(block).length, 100)
                # Sample the usable threshold between the two jambs, not
                # just the central axis used in the comparative score.
                x, y, r, top = door["box"]
                rays = [LineString([(x+50+i*door["clear"]/20, (y+top)/2), Polygon(item["polygon"]).centroid])
                        for i in range(21)]
                fabric = plan["geometry"]["walls"] + plan["geometry"]["partitions"]
                opaque = union_all([Polygon(segment) for segment in fabric] +
                                   [Polygon(o["polygon"]) for o in plan["objects"]
                                    if o["kind"] == "wardrobe" and o is not cabinet])
                formerly_open = [ray for ray in rays if not ray.intersects(opaque)]
                self.assertTrue(formerly_open)
                self.assertTrue(all(ray.intersects(block) for ray in formerly_open))
                self.assertTrue(any(Polygon(path).equals(block) for path in plan["geometry"]["fixtures"]
                                    if len(path) >= 4 and path[0] == path[-1]))
                self.assertEqual(audit(plan), [])
                self.assertNotIn("ENTRANCE_VIEW", flags(plan))
                self.assertNotIn("FITTING_ACCESS", flags(plan))
                saved = deepcopy(plan["openings"])
                plan["objects"].remove(cabinet)
                self.assertIn("ENTRANCE_VIEW", flags(plan))
                self.assertEqual(plan["openings"], saved)

    def test_bathroom_window_separate_from_shower_and_basin(self):
        # Keep the preferred daylit bathroom and check the opening of
        # every other variant, including mirrored plans.
        for index, plan in enumerate(self.flats):
            bath = next(c for c in plan["cells"] if c["role"] == "bath")
            room = bath["number"]
            sink = shape(plan, "basin", room)
            left, _, right, _ = Polygon(bath["polygon"]).bounds
            bays = [o for o in plan["openings"] if o["kind"] == "window" and o["a"] == room]
            if index == 0:
                self.assertTrue(bays, "The preferred variant needs a bathroom window")
                self.assertEqual(sink.bounds[0], left)
            else:
                self.assertTrue(sink.bounds[0] == left or sink.bounds[2] == right)
            if not bays:
                self.assertIn(bath["name"], [i["location"] for i in review(plan) if i["id"] == "AIR_LIGHT"])
            for bay in bays:
                self.assertGreaterEqual(shape(plan, "shower", room).distance(box(*bay["box"])), 300)

    def test_wc_approach_and_swing(self):
        p = self.flat
        self.assertNotIn("FITTING_ACCESS", flags(p))
        self.assertIn("WC", [i["location"] for i in review(p) if i["id"] == "AIR_LIGHT"])
        self.assertNotIn("NIGHT_ROUTE", flags(p))
        self.assertNotIn("APPROACH_SWING", flags(p))
        self.assertNotIn("SWING_COLLISION", flags(p))
        # The V2.11 inward leaf entered the front use area. Reproducing it
        # must still raise the warning, independently of the new assembly.
        previous = deepcopy(p)
        wc = next(c["number"] for c in p["cells"] if c["role"] == "wc")
        door = next(o for o in previous["openings"] if o["kind"] == "door" and o["a"] == wc)
        x, y = door["box"][:2]
        x += 50
        door.pop("folding")
        door["swing"] = [(x, y)]+[(x+round(door["clear"]*cos(radians(i))),
                                  y-round(door["clear"]*sin(radians(i)))) for i in range(0, 91, 3)]
        self.assertIn("APPROACH_SWING", flags(previous))

    def test_no_storage_or_bed_disconnection_on_reference_programmes(self):
        for key in ("studio", "appartement_b", "appartement_76", "verification_a", "verification_b",
                    "villa", "office", "L", "U", "patio", "levels1", "levels2"):
            with self.subTest(key=key):
                if key.startswith("levels"):
                    text = (ROOT/(key+".txt")).read_text(encoding="utf-8")
                    result = generate(text)["floors"]
                elif key in self.others:
                    result = plans(self.others[key])
                else:
                    result = evaluate(*data(key), balanced=True)[1]
                self.assertTrue(result)
                for p in result:
                    self.assertEqual(audit(p), [])
                    findings = review(p)
                    codes = {x["id"] for x in findings}
                    self.assertNotIn("FITTING_ACCESS", codes)
                    self.assertNotIn("NIGHT_ROUTE", codes)
                    self.assertFalse([x for x in findings if x["severity"] == "critical"])
                    if key == "villa":
                        wc = next(c["number"] for c in p["cells"] if c["role"] == "wc")
                        door = next(o for o in p["openings"] if o["kind"] == "door" and o["a"] == wc)
                        self.assertTrue(door["sliding"])
                        self.assertNotIn("APPROACH_SWING", flags(p))

    def test_advice_and_actual_swing_blockages_are_distinct(self):
        p = fixture()
        self.assertNotIn("SWING_COLLISION", flags(p))
        p["objects"].append(dict(cell=1, kind="wardrobe", polygon=rect(1100, 2500, 1490, 3200)))
        self.assertEqual(sum(x["severity"] == "critical" for x in review(p)), 1)
        p["objects"].pop()
        p["openings"].append(dict(p["openings"][0]))
        self.assertIn("SWING_COLLISION", flags(p))
        self.assertEqual([x["severity"] for x in review(p) if x["id"] == "SWING_COLLISION"], ["critical"])

    def test_serialisation_language_and_missing_geometry(self):
        copy = json.loads(json.dumps(self.flat))
        before = deepcopy(copy)
        en = review(copy, "en")
        self.assertEqual([x["id"] for x in en], [x["id"] for x in review(self.flat)])
        self.assertTrue(any("ventilation" in x["message"] for x in en))
        self.assertTrue(all(set(x) == {"id", "location", "severity", "message", "suggestion"} for x in en))
        self.assertEqual(copy, before)
        copy["cells"] = []
        self.assertEqual(flags(copy), {"COMFORT_UNAVAILABLE"})
