"""Synthetic proof of an explicit ceiling, the vertical reference, and stale exports."""
from copy import deepcopy
from secrets import token_hex
import unittest

from fastapi import HTTPException
from pydantic import ValidationError

import building_exchange
import guide_files
import guide_service as api
from regulation_checks import assess
import section_height
import vertical_section
from verify_sheets23 import fixture, study
from verify_building21 import study as unbound


class SectionHeights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key, cls.scope = token_hex(), dict(owner_id="test", project_id="synthetic")
        cls.doc = api.document(fixture(),cls.key,cls.scope)["document"]

    def request(self, **extras):
        body = study(self.doc,**extras)
        report, stacks = api.evaluate(body,self.key,self.scope)
        return body,report,stacks

    def test_proof_bound_to_every_variant_and_signed_selection(self):
        for mode in (False,True):
            body,result,options = self.request(balanced=mode)
            self.assertEqual(len(options),3)
            for i,stack in enumerate(options):
                record = result["choices"][i]["height_check"]
                self.assertEqual((record["total_mm"], record["limit_mm"],record["remaining_mm"]),
                                 (10480, "10500", "20"))
                self.assertIn("p. 1",record["source"])
                self.assertIsNone(record["ground_rise_mm"])
                for p in stack:
                    self.assertIn("10,48 m",section_height.caption(p,"fr"))
                    self.assertIn("10.50 m",section_height.caption(p,"en"))
            changed=api.Choice(**body.model_dump(exclude={"territory"}), territory=dict(ground_rise_mm=100),
                               index=0,confirmed=True,token=result["token"],sheet_style="presentation")
            with self.assertRaises(HTTPException) as error:
                api.serve(changed,self.key,self.scope,"preview")
            self.assertEqual(error.exception.status_code,409)

    def test_measured_rise_reallocates_without_dropping_roof_or_rounding_up(self):
        for rise, floor, remaining in [(0,2560,20),(20,2560,0),(21,2550,29),(100,2530,10)]:
            with self.subTest(rise=rise):
                _,r,options=self.request(territory=dict(ground_rise_mm=rise))
                self.assertEqual(len(options),3)
                proof=r["choices"][0]["height_check"]
                self.assertEqual(proof["levels_mm"],[floor]*3+[2800])
                self.assertEqual(proof["ground_rise_mm"],rise)
                self.assertEqual(proof["remaining_mm"],str(remaining))
                self.assertEqual(proof["total_mm"],10500-remaining)
        blocked=study(self.doc,territory=dict(ground_rise_mm=900))
        with self.assertRaises(HTTPException) as old:
            api.evaluate(blocked,self.key,self.scope)
        self.assertEqual(old.exception.status_code,422)
        self.assertIn("repère du RDC",old.exception.detail)
        self.assertEqual(blocked.answers[-1].key,"section")
        r,options=api.evaluate(blocked.model_copy(update={"answers":blocked.answers[:-1]}),self.key,self.scope)
        self.assertFalse(options or r["ready"] or r["token"] or r["question"])
        self.assertIn("repère du RDC",r["warnings"][-1])
        for val in (-1,1.5,False,5001):
            with self.assertRaises(ValidationError):
                api.Territory(ground_rise_mm=val)

    def test_reference_absent_does_not_claim_success(self):
        result,stacks=api.evaluate(unbound(False,stair_kind="l"),self.key,self.scope)
        self.assertIsNone(result["choices"][0]["height_check"]["limit_mm"])
        self.assertIn("non vérifié",section_height.caption(stacks[0][0],"fr"))

    def test_mismatched_floor_or_section_cannot_be_published(self):
        _,_,stacks=self.request()
        a = deepcopy(stacks[0])
        a[-1]["height_mm"]+=1
        for check in (lambda: guide_files.pdf(a[-1]),lambda: vertical_section.pdf(a,"fr"),
                      lambda: building_exchange.package(a)):
            with self.assertRaises(ValueError):
                check()
        b=deepcopy(stacks[0])
        b[0]["height_check"]["remaining_mm"]="21"
        with self.assertRaises(ValueError):
            section_height.verify_floor(b[0])

    def test_tentative_measurement_cannot_hide_an_overrun_in_a_confirmed_file(self):
        body,review,options=self.request()
        ref=api.evidence(body,self.key,self.scope)
        # Recheck unchanged geometry with a higher ground. Even an unconfirmed
        # second ceiling may not hide a 1 mm overrun of the first one.
        ctx=dict(ground_rise_mm=21,measurements=dict(max_height=17))
        audit=assess(ctx,review,options,ref,None)
        self.assertTrue(audit["blocking"])
        self.assertTrue(all(c["remaining_mm"]=="-1" and c["blocking"]
                            for c in audit["checks"] if c["code"]=="height"))
