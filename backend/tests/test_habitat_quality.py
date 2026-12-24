"""Geometry-derived comfort is advice. Never a waiver of a constraint."""
import unittest
from copy import deepcopy
import json
from pathlib import Path

from shapely import box

import architecture_engine
from brief_interpreter import analyse as parse
from habitat_quality import _air, _light, analyse, improvements
from plan_quality import audit, private_route
from architectural_coordinator import _revision
from time import monotonic


class Habitat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = Path(__file__).with_name("circulation.json")
        cls.source = json.loads(data.read_text())[1][1]
        parsed = parse(cls.source, "fr")
        cls.report, cls.plans = architecture_engine.evaluate(cls.source, parsed["rooms"], parsed["envelope"])

    def test_real_plan_is_rechecked_and_snapshot_recomputed(self):
        self.assertEqual(len(self.plans), 3)
        changed = 0
        for s, p in zip(self.report["variants"], self.plans, strict=True):
            self.assertEqual(analyse(p), s["comfort_study"])
            self.assertEqual(p["comfort_study"], s["comfort_study"])
            self.assertEqual(audit(p), [])
            self.assertTrue(private_route(p))
            journal = p["coordination"]
            self.assertEqual(_revision(p), journal["model_revision"])
            if update := journal.get("privacy_adjustment"):
                changed += 1
                self.assertTrue(update["checked"])
                self.assertEqual(update["revision"], _revision(p))
                self.assertNotEqual(update["previous_revision"], update["revision"])
                self.assertLess(len(update["after"]), len(update["before"]))
                self.assertEqual(update["after"], analyse(p)["exposed"])
        self.assertGreater(changed, 0)

    def test_revisions_and_time_limits_block_optimisation(self):
        p = deepcopy(self.plans[0])
        p["revision"] = {"locked_rooms":[1]}
        self.assertEqual(list(improvements(p, None, monotonic()+10)), [])
        self.assertEqual(list(improvements(self.plans[0], None, monotonic()-1)), [])

    def test_missing_window_and_full_screen_are_not_daylight(self):
        shape = box(0, 0, 3000, 2500)
        win = [{"box":[300,2500,2100,2700]}]
        outside = box(-80,-80,-60,-60)
        self.assertEqual(_light(shape, win, outside), 100)
        self.assertEqual(_light(shape, [], outside), 0)
        self.assertEqual(_light(shape, win, box(0,2300,3000,2400)), 0)
        self.assertTrue(0 < _light(shape, win, box(0,1250,3000,1350)) < 100)

    def test_air_path_needs_opposite_windows_and_no_service_shortcut(self):
        graph = {1:[(2,False)], 2:[(1,False),(3,True)], 3:[(2,True)]}
        roles = {1:"living",2:"corridor",3:"bedroom"}
        ends = [(1,"north"),(3,"south")]
        self.assertEqual(_air(graph,roles,ends)["state"],"doors")
        self.assertEqual(_air(graph,roles,[(1,"north"),(3,"west")])["state"],"none")
        self.assertEqual(_air(graph,{**roles,2:"bath"},ends)["state"],"none")
        graph[2][1] = (3,False)
        self.assertEqual(_air(graph,roles,ends)["state"],"open")
        self.assertEqual(_air(graph,roles,[(1,"north")])["state"],"none")

    def test_day_night_and_entry_views_use_actual_walls(self):
        p=deepcopy(self.plans[0])
        bedroom=next(c for c in p["cells"] if c["role"]=="bedroom")
        living=next(c for c in p["cells"] if c["role"]=="living")
        self.assertNotIn(bedroom["name"],analyse(p)["unbuffered"])
        p["openings"].append(dict(kind="open",clear=850,a=bedroom["number"],b=living["number"]))
        self.assertIn(bedroom["name"],analyse(p)["unbuffered"])
        p["geometry"].update(partitions=[],walls=[])
        p["objects"]=[o for o in p["objects"] if o["kind"] in ("bed","toilet","shower","sofa")]
        s=analyse(p)
        self.assertEqual(len(s["exposed"]),s["private_count"])
        self.assertTrue(all("entry" in view["sources"] for view in s["exposed"]))
