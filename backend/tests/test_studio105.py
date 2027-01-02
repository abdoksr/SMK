"""Acceptance checks on drawings, manual pivots and export. Synthetic data only."""
import json
from pathlib import Path
from unittest import TestCase
from fastapi import HTTPException
import audit_openings, bim_geometry, level_review, studio86, studio96
from verify_studio105 import bench, _damage


class StudioCoordination(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src=Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8")
        cls.fs=studio86.generate(cls.src)["floors"]

    def test_injected_errors(self):
        outcome=bench(self.fs)
        self.assertEqual(outcome["total"],21)
        self.assertTrue(all(outcome["details"].values()),outcome)

    def test_damaged_dimension_is_located_independently_of_saved_metadata(self):
        fs=_damage(self.fs,"dimension_anchor")
        r=studio86.assess(fs)
        location=r["floors"][0]["measurements"]["faults"][0]
        self.assertEqual(location,{"number":3,"target":"N0-P01"})
        self.assertEqual(next(row["status"] for row in r["checks"] if row["code"]=="dims"),"attention")
        self.assertEqual(sum(studio96.inspect(p)["count"] for p in self.fs),86)

    def test_pivot_respects_review_token_works_after_reload_and_preserves_surfaces(self):
        args=("private-demo",self.src,"fr")
        hinges={"N1-P06":"left"}
        r=level_review.review(*args,studio=True,hinges=hinges)
        self.assertTrue(r["feasible"],r["issues"])
        approved=level_review.review(*args,studio=True,hinges=hinges,token=r["token"],confirmed=True)
        fs=json.loads(json.dumps(approved["floors"]))
        level_review.validate_stack(fs)
        self.assertEqual(studio86.assess(fs),approved["studio"])
        self.assertEqual([p["usable_area"] for p in fs],[p["usable_area"] for p in self.fs])
        panel=next(r for r in bim_geometry.scene(fs)["elements"] if r.get("tag")=="N1-P06")
        self.assertEqual(panel["operation"],"SINGLE_SWING_LEFT")
        self.assertEqual(next(r for r in audit_openings.require(self.fs)["openings"]
                              if r["tag"]=="N1-P06")["operation"],"SINGLE_SWING_RIGHT")
        self.assertGreater(approved["studio"]["attention"],0)
        with self.assertRaises(HTTPException) as rejection:
            level_review.review(*args,studio=True,token=r["token"],confirmed=True)
        self.assertEqual(rejection.exception.status_code,409)

    def test_unknown_door_is_rejected_without_partial_plan(self):
        r=level_review.review("private-demo",self.src,"fr",studio=True,hinges={"N2-P99":"left"})
        self.assertFalse(r["feasible"])
        self.assertNotIn("studio",r)
        self.assertFalse(r["floors"])
        self.assertIsNone(r["token"])

    def test_pivot_locked_to_studio(self):
        with self.assertRaises(ValueError):
            level_review.review("private-demo",self.src,"en",hinges={"N1-P06":"right"})

    def test_stair_and_room_spans_survive_mirror(self):
        fs=studio86.generate(self.src.replace("Entrée au nord. Séjour au sud.","Entrée au sud. Séjour au nord."))["floors"]
        self.assertEqual(len(fs),3)
        for plan in fs:
            measured=studio96.inspect(plan)
            self.assertFalse(measured["faults"])
            self.assertEqual(len(measured["rooms"]),len(plan["cells"]))
            self.assertEqual(measured["count"],measured["expected"])


class PreviewAndHistory(TestCase):
    def setUp(self):
        import test_space_program
        test_space_program.Studies.setUp(self)
        self.body=dict(text=Path(__file__).with_name("levels2.txt").read_text(encoding="utf-8"),
                       studio=True,hinges={"N1-P06":"left"})

    def test_preview_rejects_bad_height_and_preserves_2d(self):
        from unittest.mock import patch
        import space_program
        result=studio86.generate(self.body["text"])
        scene=bim_geometry.scene(result["floors"])
        next(e for e in scene["elements"] if e["kind"]=="window")["height"]+=90
        with patch("bim_geometry.scene",return_value=scene):
            value=space_program.display_stack(result,"fr")
        self.assertIsNone(value["scene"])
        self.assertIn("suspendue",value["scene_issue"])
        self.assertEqual(len(value["floors"]),3)

    def test_pivot_is_validated_and_saved_with_the_approved_study(self):
        for changes in (dict(studio=False),dict(hinges={"bad":"right"}),dict(hinges={"N1-P06":"other"})):
            r=self.c.post("p/design/levels/review",json=dict(self.body,**changes))
            self.assertEqual(r.status_code,422)
        reviewed=self.c.post("p/design/levels/review",json=self.body).json()
        approved=dict(self.body,token=reviewed["token"],confirmed=True)
        key=self.c.post("p/design/levels/save",json=approved).json()["id"]
        saved=self.c.get("p/design/history/"+key).json()
        self.assertEqual(saved["study"]["hinges"],self.body["hinges"])
        plan=saved["plan"]
        self.assertEqual(plan["studio"]["floors"][1]["doors"][-1]["hinge"],"left")
        self.assertNotIn("scene_issue",plan)
        self.assertEqual(next(p for p in plan["scene"]["elements"] if p.get("tag")=="N1-P06")["operation"],
                         "SINGLE_SWING_LEFT")
