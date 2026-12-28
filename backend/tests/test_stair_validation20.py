"""Cross-check actual files and prove the checks see defects beyond a CAD audit."""
from copy import deepcopy
from io import StringIO
import unittest

import ezdxf

from stair_design import compare
import stair_sheet
import verify_stairs20 as bench


class StairReadback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = dict(bench.BASE, mode="standard", turn="left")
        cls.study = next(o for o in compare(cls.spec) if o["kind"] == "l")
        cls.layout = stair_sheet.layout(cls.spec, cls.study)

    def test_frozen_programmes(self):
        self.assertEqual(bench.DIGEST, "7cc356dad8fe27c29013c86f07ff9d14739df220620c39c5ca5a59a65b58f503")
        results = bench.exercise()["modes"]
        self.assertEqual(set(results), {"standard", "balanced"})
        for mode, result in results.items():
            with self.subTest(mode=mode):
                self.assertFalse(result["failures"], result)
                self.assertEqual(result["checked"]+result["declines"], len(bench.CASES)*len(bench.FORMS))
                self.assertEqual(result["pairs"], len(bench.FORMS))

    def test_claimed_headroom_does_not_override_slab(self):
        altered = dict(self.study, opening=[0, 0, self.study["width"]-20, self.study["depth"]])
        with self.assertRaisesRegex(ValueError, "vertical clearance"):
            bench.check_model(self.spec, altered)

    def test_valid_dxf_with_shifted_unfolded_profile_is_rejected(self):
        data = stair_sheet.dxf(self.spec, self.study)
        bench.check_dxf(data, self.study, self.layout)
        doc = ezdxf.read(StringIO(data.decode("utf-8")))
        profile = max(doc.modelspace().query('LWPOLYLINE[layer=="SMK-COUPE"]'), key=len)
        x, y, *_ = profile[3]
        profile[3] = x, y+20
        buf = StringIO()
        doc.write(buf)
        with self.assertRaisesRegex(ValueError, "unfolded profile"):
            bench.check_dxf(buf.getvalue().encode("utf-8"), self.study, self.layout)

    def test_pdf_projected_rise_must_match_source_even_when_plan_is_identical(self):
        bench.check_pdf(stair_sheet.pdf(self.spec, self.study), self.study, self.layout)
        changed = deepcopy(self.study)
        changed["steps"][2]["z"] += 20
        pdf = stair_sheet.pdf(self.spec, changed)
        with self.assertRaisesRegex(ValueError, "projected tread"):
            bench.check_pdf(pdf, self.study, self.layout)
