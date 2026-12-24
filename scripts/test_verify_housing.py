"""Run with python -m unittest scripts.test_verify_housing from the SMK root."""
from unittest import TestCase
from unittest.mock import patch

from scripts import verify_housing as bench


class HousingControls(TestCase):
    def test_fixture_inventory(self):
        self.assertEqual(len(bench.SAMPLES), 16)
        self.assertEqual(len({s.text for s in bench.SAMPLES}), 16)
        self.assertEqual(len({s.code for s in bench.SAMPLES}), 16)
        self.assertEqual(sum(bool(s.refusal) for s in bench.SAMPLES), 4)

    def test_wrong_refusal_and_approval_token_cannot_pass(self):
        incomplete = next(s for s in bench.SAMPLES if s.refusal == "MISSING")
        refusal = dict(severity="critical", id="MISSING", message="Incomplet", suggestion="Préciser")
        report = dict(feasible=False, variants=[], token=None, issues=[refusal])
        self.assertEqual(list(bench.verify(incomplete, {}, report, [], [])), [])
        self.assertTrue(list(bench.verify(incomplete, {}, dict(report, token="unexpected"), [], [])))
        self.assertTrue(list(bench.verify(incomplete, {}, dict(report, issues=[dict(refusal, id="SCOPE")]), [], [])))

    def test_integer_comparison_keeps_other_legacy_errors_and_rejects_excess(self):
        # Isolate the area adapter from DXF production with the exact legacy
        # message observed on 8.4 m². No patched checks run during a campaign.
        for width in (3800, 4200):
            with self.subTest(width=width):
                cell = dict(name="Hall", requested=8,
                            polygon=[(0, 0), (width, 0), (width, 2000), (0, 2000)])
                rounding = []
                with patch.object(bench, "control", return_value=["Hall : écart 5%", "DXF invalide"]):
                    errors = bench.metric_control(dict(cells=[cell]), (9, 7), rounding)
                self.assertEqual(errors, ["DXF invalide"])
                self.assertEqual(len(rounding), 1)
                x = width + (1 if width > 4000 else -1)
                cell["polygon"][1] = (x, 0)
                with patch.object(bench, "control", return_value=[]):
                    self.assertTrue(bench.metric_control(dict(cells=[cell]), (9, 7), []))

    def test_forbidden_side_measured_independently_of_parsed_rules(self):
        sample = next(s for s in bench.SAMPLES if len(s.party_walls) == 2)
        height = round(sample.size[1] * 1000)
        entry = dict(kind="door", a=1, b=0, box=[1300, height - 250, 2300, height])
        light = dict(kind="window", a=2, b=0, box=[1600, 0, 3200, 250])
        plan = dict(cells=[dict(number=1, role="entry"), dict(number=2, role="living")],
                    openings=[entry, light])
        self.assertEqual(list(bench.exterior_errors(sample, plan)), [])
        plan["openings"].append(dict(kind="window", a=2, b=0, box=[0, 800, 250, 2100]))
        self.assertEqual(list(bench.exterior_errors(sample, plan)), ["ouverture sur mur mitoyen ouest"])

    def test_real_end_to_end_party_walls(self):
        sample = next(s for s in bench.SAMPLES if len(s.party_walls) == 2)
        for balanced in (False, True):
            result = bench.run(sample, balanced)
            self.assertEqual(result["statut"], "OK", result)
            self.assertTrue(result["trio_distinct"])
