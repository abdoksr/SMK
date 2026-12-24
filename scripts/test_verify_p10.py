"""Auditor regressions. No engine execution, connection or stored project."""
from collections import Counter
from dataclasses import replace
from unittest import TestCase

from shapely import box

from scripts.corpus_p10 import Brief, FINGERPRINT, RESERVED, SAMPLES
from scripts.verify_p10 import PIN, expected_outline, failures, north_access, shell_faults


def rect(l, b, r, t):
    return [(l, b), (r, b), (r, t), (l, t)]


class Corpus(TestCase):
    def test_immutable_sample_split(self):
        self.assertEqual(FINGERPRINT, PIN)
        self.assertEqual(len(SAMPLES), 60)
        self.assertEqual(len({s.code for s in SAMPLES}), 60)
        self.assertEqual(len({s.text for s in SAMPLES}), 60)
        self.assertEqual(Counter(s.code[0] for s in SAMPLES), {k: 6 for k in "ABCDEFGHIJ"})
        self.assertEqual({k[0] for k in RESERVED}, set("ABCDEFGHIJ"))
        self.assertEqual(len(RESERVED), 12)
        self.assertEqual(sum(bool(s.refusal) for s in SAMPLES), 12)
        self.assertEqual(sum(bool(s.refusal) for s in SAMPLES if s.code in RESERVED), 2)

    def test_expected_capacity_independent_of_solver(self):
        for sample in SAMPLES:
            if sample.rooms and sample.refusal not in ("FOOTPRINT", "SCOPE"):
                with self.subTest(case=sample.code):
                    minimum = sum(a for _, a in sample.rooms) * 950_000
                    available = expected_outline(sample).buffer(-250, join_style="mitre").area
                    self.assertEqual(minimum > available, sample.refusal == "CAPACITY")

    def test_explicit_refusal_without_any_variant(self):
        case = next(s for s in SAMPLES if s.refusal == "MISSING")
        reason = dict(severity="critical", message="Programme absent", suggestion="Préciser", id="MISSING")
        report = dict(variants=[], feasible=False, token=None, issues=[reason])
        self.assertFalse(list(failures(case, {}, report, [], [])))
        for delta in (dict(variants=[{}]), dict(token="token"), dict(feasible=True),
                      dict(issues=[dict(reason, id="SCOPE")]), dict(issues=[dict(reason, suggestion="")])):
            self.assertTrue(list(failures(case, {}, report | delta, [], [])))

    def test_shape_is_derived_from_input_cut(self):
        case = Brief("test", "Emprise", (11, 9), ())
        for side, l in [("central", 4000), ("nord-est", 8000), ("nord-ouest", 0)]:
            shape = expected_outline(replace(case, cut=(side, 3000, 2000)))
            self.assertTrue(shape.equals(box(0, 0, 11000, 9000).difference(box(l, 7000, l+3000, 9000))))

    def test_north_of_recess_and_not_in_removed_part(self):
        case = Brief("test", "Emprise", (11, 9), (), cut=("central", 3000, 2000))
        door = dict(kind="door", a=1, b=0, box=[4100, 6750, 5000, 7000])
        plan = dict(cells=[dict(number=1, role="entry")], openings=[door])
        self.assertTrue(north_access(case, plan))
        for bad in ([4100, 6700, 5000, 6950], [4100, 7000, 5000, 7250], [4100, 8750, 5000, 9000]):
            door["box"] = bad
            self.assertFalse(north_access(case, plan))


class MeasuredGeometry(TestCase):
    """Minimal control polygons used only to exercise deliberate corruption."""
    def setUp(self):
        self.sample = Brief("test", "Espace ouvert", (5, 4), ())
        self.plan = dict(
            cells=[dict(number=1, name="Entrée", role="entry", polygon=rect(250, 250, 2000, 3750)),
                   dict(number=2, name="Séjour", role="living", polygon=rect(2000, 250, 4750, 3750))],
            openings=[dict(kind="door", a=1, b=0, box=[600, 3750, 1500, 4000], clear=800),
                      dict(kind="window", a=2, b=0, box=[2900, 0, 4200, 250], clear=1300),
                      dict(kind="open", a=1, b=2, box=[2000, 250, 2000, 550], clear=300),
                      dict(kind="open", a=1, b=2, box=[2000, 550, 2000, 3750], clear=3200)],
            geometry=dict(partitions=[], walls=[rect(0, 0, 2900, 250), rect(4200, 0, 5000, 250),
                                               rect(0, 3750, 600, 4000), rect(1500, 3750, 5000, 4000),
                                               rect(0, 250, 250, 3750), rect(4750, 250, 5000, 3750)]))

    def faults(self):
        return list(shell_faults(self.sample, self.plan))

    def test_short_boundary_fragment_is_never_a_link(self):
        self.assertFalse(self.faults())
        self.plan["openings"].pop()
        self.assertIn("Séjour inaccessible", self.faults())

    def test_hidden_gap_or_overlap_rejected(self):
        self.assertFalse(self.faults())
        self.plan["cells"][0]["polygon"] = rect(250, 250, 1999, 3750)
        self.assertIn("emprise ou recoin non affecté", self.faults())
        self.plan["cells"][0]["polygon"] = rect(250, 250, 2001, 3750)
        self.assertIn("recouvrement des pièces, murs ou seuils", self.faults())

    def test_frame_recomputed_independently(self):
        self.plan["openings"][0]["box"][2] = 1499
        self.assertIn("largeur nette après huisserie", self.faults())

    def test_nearby_but_wrong_window_does_not_count(self):
        self.plan["openings"][1]["a"] = 1
        self.assertIn("ouverture partiellement hors pièce", self.faults())
        self.assertIn("baie manquante dans le séjour ou une chambre", self.faults())

    def test_facade_remains_250_mm_with_same_area_balance(self):
        self.plan["geometry"]["walls"][4] = rect(0, 250, 249, 3750)
        self.plan["cells"][0]["polygon"] = rect(249, 250, 2000, 3750)
        self.assertEqual(self.faults(), ["épaisseur ou continuité des murs extérieurs"])

    def test_false_room_id(self):
        self.plan["openings"][0]["a"] = 42
        self.assertIn("référence d’ouverture", self.faults())
