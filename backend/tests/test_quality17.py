"""P17 — mesures des variantes résidentielles, sans données ni service externe."""
import unittest
from copy import deepcopy

from shapely import LineString, box

import residential_quality17 as quality
import residential_edit


def plan(offset=0, target="wc"):
    def room(number, role, bounds):
        return dict(number=number, name=role, role=role, polygon=list(box(*bounds).exterior.coords))
    # Deux portes en vis-à-vis de part et d'autre d'un palier.
    return dict(label="RDC", width=6, depth=7, level=dict(stairs=dict(box=[0,0,2000,4000])),
                cells=[room(1, "living", [0,200,6000,2700]),
                       room(2, "corridor", [0,2800,6000,4000]),
                       room(3, target, [0,4100,6000,6600])],
                openings=[dict(kind="door", a=1, b=2, box=[1000,2700,1900,2800], clear=800),
                          dict(kind="door", a=2, b=3, box=[1000+offset,4000,1900+offset,4100], clear=800),
                          dict(kind="window", a=1, b=0, box=[2000,0,3500,200], clear=1500)])


class Sightlines(unittest.TestCase):
    def test_direct_and_oblique_bedroom_and_wc(self):
        for role in ("bedroom", "wc"):
            for offset in (0, 1000):
                with self.subTest(role=role, offset=offset):
                    view, = quality.assess([plan(offset, role)])["views"]
                    self.assertEqual((view["from_room"], view["room"]), ("living", role))
                    self.assertEqual(view["angle_deg"] > 0, offset != 0)
                    ray = LineString((view["start_mm"], view["end_mm"]))
                    for y, x in ((2700, 1050), (4000, 1050 + offset)):
                        cut = ray.intersection(box(0, y, 6000, y+100))
                        self.assertFalse(cut.is_empty)
                        self.assertTrue(box(x, y, x+800, y+100).covers(cut))

    def test_wall_and_glazing_are_not_passages(self):
        for blocked in ("solid", "window"):
            p = plan()
            if blocked == "solid":
                del p["openings"][0]
            else:
                p["openings"][0]["kind"] = "window"
            self.assertFalse(quality.assess([p])["views"])

    def test_frame_can_block_an_oblique_view(self):
        wide = plan(3150)
        narrow = deepcopy(wide)
        for opening in wide["openings"][:2]:
            opening["clear"] = 900
        self.assertTrue(quality.assess([wide])["views"])
        self.assertFalse(quality.assess([narrow])["views"])

    def test_different_floors_do_not_cross(self):
        a, b = plan(), plan()
        a["openings"].pop(0)
        b["openings"].pop(1)
        b["label"] = "R+1"
        self.assertEqual(quality.assess([a, b])["views"], [])

    def test_exterior_windows_only_and_terrace_excluded(self):
        p = plan(target="bedroom")
        p["openings"].append(dict(kind="window", a=3, b=0, box=[5800,4300,6000,5800], clear=1500))
        p["cells"].append(dict(number=4, role="terrace", name="Terrasse",
                               polygon=list(box(6000,0,8000,6000).exterior.coords)))
        q = quality.assess([p])
        self.assertEqual(q["blind"], [dict(level="RDC", room="bedroom")])
        self.assertEqual(q["light_min_cm_m2"], 0)
        p["openings"][-1]["side_street"] = True
        q = quality.assess([p])
        self.assertEqual(q["light_min_cm_m2"], 10)
        self.assertEqual(q["rooms_checked"], 2)
        self.assertEqual(q["circulation_pct"], round(100*7.2/37.2, 2))

    def test_public_gallery_sightline_is_not_hidden(self):
        p = plan(1000)
        p["cells"][0].update(role="terrace", name="Galerie")
        q = quality.assess([p])
        self.assertEqual(q["views"][0]["from_room"], "Galerie")
        self.assertEqual(q["rooms_checked"], 0)
        self.assertIsNone(q["light_min_cm_m2"])

    def test_daylight_aggregates_per_room_across_windows(self):
        p = plan()
        p["openings"].append(dict(kind="window", a=0, b=1, box=[3750,0,4500,200], clear=750))
        self.assertEqual(quality.assess([p])["light_min_cm_m2"], 15)


class Comparison(unittest.TestCase):
    def test_unchanged_drawings_labels_and_tied_alternatives(self):
        choices = [dict(label=letter, residential=dict(entrance_screened=True, service_door=True))
                   for letter in "ABC"]
        stacks = [[plan(x)] for x in (1000,3900,3900)]
        copy = deepcopy(stacks)
        residential_edit.compare(choices, stacks)
        self.assertEqual(stacks, copy)
        self.assertEqual([c["label"] for c in choices], list("ABC"))
        self.assertEqual([c["measures"]["preferred"] for c in choices], [False,True,True])
        self.assertTrue(choices[0]["measures"]["quality"]["views"])
        self.assertTrue(all(c["measures"]["quality"]["best_light"] for c in choices))

    def test_no_silent_tradeoff(self):
        for damage in ("axis", "service", "bay", "circulation"):
            choices = [dict(residential=dict(entrance_screened=True, service_door=True)) for _ in range(2)]
            stacks = [[plan(0)], [plan(3950)]]
            better = stacks[1][0]
            if damage == "axis":
                choices[1]["residential"]["entrance_screened"] = False
            if damage == "service":
                choices[1]["residential"]["service_door"] = False
            if damage == "bay":
                better["openings"][-1]["box"][2] -= 250
            if damage == "circulation":
                better["cells"][1]["polygon"] = list(box(0,2800,6800,4000).exterior.coords)
            with self.subTest(damage=damage):
                residential_edit.compare(choices, stacks)
                self.assertTrue(choices[1]["measures"]["quality"]["best_privacy"])
                self.assertFalse(choices[1]["measures"]["preferred"])
                self.assertTrue(choices[0]["measures"]["preferred"])


class NightCorrections(unittest.TestCase):
    def test_real_door_wardrobe_and_audit_in_both_orientations(self):
        from comfort import review
        from plan_quality import audit
        from stepped_levels import propose
        from verify_quality17 import opposed_doors
        for mode, side in ((False, "left"), (True, "right")):
            data = propose(width=8.2, depth=10.1, court_width=3, court_depth=4,
                           bedrooms=3, profile={}, balanced=mode, side=side)
            self.assertEqual(len(data["variants"]), 3)
            for item in data["variants"]:
                stack = item["floors"]
                self.assertTrue(quality.assess(stack)["night_offsets"])
                self.assertFalse(opposed_doors(stack))
                for p in stack:
                    if not p.get("night_offset"):
                        continue
                    self.assertFalse([x for x in audit(p,"fr")+review(p,"fr")
                                      if x["severity"] == "critical" or
                                      x["id"] in ("FITTING_ACCESS", "APPROACH_SWING")])
                    cell = next(c for c in p["cells"] if c["name"] == p["night_offset"]["room"])
                    door, = [o for o in p["openings"] if o["kind"] == "door" and o["a"] == cell["number"]]
                    self.assertEqual(door["clear"], 800)
                    furniture = {o["kind"]: o for o in p["objects"] if o["cell"] == cell["number"]}
                    from shapely import Polygon
                    self.assertEqual(Polygon(furniture["wardrobe"]["polygon"]).area, 1300 * 580)
                    self.assertEqual(Polygon(furniture["bed"]["polygon"]).area, 1950 * 1400)

    def test_audit_rejection_regenerates_exact_original_variant(self):
        from unittest.mock import patch
        import stepped_levels as sl
        spec = dict(width=8.2, depth=10.1, court_width=3, court_depth=4, bedrooms=3, profile={})
        with patch("residential_night.offset", return_value=False):
            old = sl.propose(**spec)
        self.assertEqual(len(old["variants"]), 3)
        rejected = []
        audit = sl.audit

        def reject_offset(p, lang):
            if "night_offset" not in p:
                return audit(p, lang)
            rejected.append(p["label"])
            return [dict(id="TEST", location=p["label"], message="Simulated failure", severity="critical")]

        with patch("stepped_levels.audit", side_effect=reject_offset):
            regenerated = sl.propose(**spec)
        self.assertGreaterEqual(len(rejected), 3)
        self.assertEqual(regenerated, old)

    def test_geometry_error_rolls_back_only_once(self):
        from residential_night import checked_option
        calls = []

        def attempt(*, night_edits):
            calls.append(night_edits is not None)
            if night_edits is not None:
                night_edits.append("test")
                raise ValueError("Geometry")
            return "original", None

        self.assertEqual(checked_option(attempt), ("original", None))
        self.assertEqual(calls, [True, False])
