from secrets import token_hex
import unittest

from pydantic import ValidationError
from shapely import Polygon

import guide_service as api
from verify_sheets23 import study, fixture
from building_ifc import export
from vertical_section import pdf


class Clearance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key, cls.scope = token_hex(), dict(owner_id="local", project_id="example")
        cls.doc = api.document(fixture(),cls.key,cls.scope)["document"]

    def run_case(self, balanced=False, beams=None, **values):
        return api.evaluate(study(self.doc, balanced, territory=values, beams=beams or []),
                            self.key,self.scope)

    def test_unknown_is_not_compliance(self):
        report, stacks = self.run_case()
        for choice in report["choices"]:
            c=choice["clearance"]
            self.assertEqual(c["lowest"]["free_mm"],2380)
            self.assertIsNone(c["finish_mm"])
            self.assertEqual(c["status"],"review")
        self.assertEqual(len(stacks),3)

    def test_boundary_and_one_mm_short_both_modes(self):
        for mode in (False,True):
            report, stacks = self.run_case(mode,slab_mm=200,finish_mm=60,min_clear_mm=2300)
            self.assertEqual(len(stacks),3)
            self.assertEqual(report["choices"][0]["clearance"]["lowest"]["free_mm"],2300)
            self.assertEqual(stacks[0][1]["level"]["stairs"]["slab_mm"],200)
            self.assertIn("Dalles 200 mm".encode("utf-16-be").hex().upper().encode(), export(stacks[0]))
            self.assertTrue(pdf(stacks[0],"fr").startswith(b"%PDF"))
            blocked, empty=self.run_case(mode,slab_mm=200,finish_mm=61,min_clear_mm=2300)
            self.assertFalse(empty or blocked["ready"] or blocked["token"])
            self.assertIn("2299 mm",blocked["warnings"][-1])

    def test_measured_datum_and_beam_can_reverse_decision(self):
        report, stacks=self.run_case(min_clear_mm=2380)
        r,empty=self.run_case(min_clear_mm=2380,ground_rise_mm=21)
        self.assertFalse(empty)
        self.assertIn("2370 mm",r["warnings"][-1])
        room=next(c for c in stacks[0][1]["cells"] if c["role"]=="bedroom")
        x,y=map(int,Polygon(room["polygon"]).representative_point().coords[0])
        b=dict(level=2,x=x,y=y,right=x+50,top=y+50,drop=350)
        r,empty=self.run_case(min_clear_mm=2300,beams=[b])
        self.assertFalse(empty)
        self.assertIn("2210 mm",r["warnings"][-1])
        self.assertIn(room["name"],r["warnings"][-1])

    def test_stair_and_parameters(self):
        r,empty=self.run_case(finish_mm=300)
        self.assertFalse(empty)
        self.assertIn("2100 mm",r["warnings"][-1])
        for item in [dict(slab_mm=179),dict(finish_mm=-1),dict(min_clear_mm=True)]:
            with self.assertRaises(ValidationError):
                api.Territory(**item)
