"""References for guided studies use only fields that are visible after consent."""
import copy
import json
import unittest

from archicad_reference import drawing_reference


class ArchicadReference(unittest.TestCase):
    def setUp(self):
        self.room = [[100, 0], [5100, 0], [5100, 3000], [100, 3000]]
        self.plan = dict(kind='architecture', width=8, depth=10, label="R+1", level={"elevation_mm": 3200},
                         court_mm=[0, 6000, 3000, 10000], owner_id="sensitive",
                         cells=[dict(name="Chambre", polygon=self.room, project_id="sensitive")],
                         geometry=dict(walls=[self.room], partitions=[self.room], limits=[],
                                       fixtures=["sensitive"], doors=[], windows=[]),
                         openings=[dict(kind=k) for k in ('door', 'door', 'window', 'open')])

    def test_minimal_reference_and_measured_areas(self):
        snapshot = copy.deepcopy(self.plan)
        ref = drawing_reference(self.plan)
        self.assertEqual(snapshot, self.plan)
        self.assertNotIn('sensitive', json.dumps(ref))
        self.assertEqual(ref['level'], dict(elevation_mm=3200, label="R+1"))
        self.assertEqual(ref['quantities'], dict(Door=2, Window=1, Zone=1, area_m2=15.0))
        self.assertEqual(ref['geometry']['court'], [[[0, 6000], [3000, 6000], [3000, 10000], [0, 10000]]])
        self.assertEqual(ref["id"], drawing_reference(dict(self.plan, owner_id="other"))["id"])
        self.assertNotEqual(ref["id"], drawing_reference(dict(self.plan, label="R+2"))["id"])

    def test_no_comparison_on_blocked_or_incomplete_sketch(self):
        for patch in (dict(kind='surface_program'), dict(geometry={}), dict(cells=[]),
                      dict(issues=[dict(severity="critical")]),
                      dict(coordination=dict(tickets=[dict(severity="CRITICAL", status='REPAIRING')]))):
            self.assertIsNone(drawing_reference(dict(self.plan, **patch)))

    def test_no_native_quantities_invented_for_missing_metadata(self):
        self.plan.pop("openings")
        self.plan.pop("court_mm")
        ref = drawing_reference(self.plan)
        self.assertNotIn("quantities", ref)
        self.assertFalse(ref['geometry']['court'])
        self.assertNotIn("dimension_anchors", ref)

    def test_dimension_anchors_are_independent_of_paper_layout(self):
        self.plan["dimensions"] = [(0, 100, 5100, -500, 0), (1, 0, 3000, -150, 100)]
        ref = drawing_reference(self.plan)
        self.assertEqual(ref["dimension_anchors"], [[0, 100, 5100, 0], [1, 0, 3000, 100]])
        self.plan["dimensions"][1] = (1, 0, 3000, 2000, 100)
        self.assertEqual(ref, drawing_reference(self.plan))
        self.plan["dimensions"][1] = (1, 0, 3000, 2000, 101)
        self.assertNotEqual(ref["id"], drawing_reference(self.plan)["id"])
