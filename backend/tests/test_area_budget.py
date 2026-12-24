"""A proven surplus must not become a request to cross the living room."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from shapely import Polygon, box, union_all

from architecture_brief import interpret
from architecture_engine import evaluate
from dining import dining_valid
from plan_quality import private_route
from test_partition_bounds import TWO_BATHS
import test_space_program

BRIEF = (
    "Enveloppe extérieure : 13 m x 8 m.\nMurs extérieurs : 25 cm. Cloisons : 10 cm.\n"
    + TWO_BATHS
    + "Contraintes :\n- Entrée au nord.\n- Séjour au sud.\n"
)


class AreaBudget(unittest.TestCase):
    def test_surplus_is_independent_of_search_and_consent(self):
        data = interpret(BRIEF)
        original = deepcopy(data)
        with (
            patch("architecture_engine._oriented", side_effect=AssertionError),
            patch("architecture_engine.living_possible", side_effect=AssertionError),
        ):
            for balanced in (False, True):
                for consent in (False, True):
                    for width in (13.1, 13.2):
                        report, plans = evaluate(
                            BRIEF,
                            data["rooms"],
                            dict(data["envelope"], width=width),
                            balanced=balanced,
                            allow_living=consent,
                        )
                        self.assertEqual((report["feasible"], plans, report["token"]), (False, [], None))
                        self.assertEqual(report["attempts"], 0)
                        (issue,) = report["issues"]
                        self.assertEqual(issue["id"], "PARTITION_EXCESS")
                        budget = issue["balance_mm2"]
                        extra = 750_000 if width == 13.1 else 1_500_000
                        self.assertEqual(budget["inside"], 93_750_000 + extra)
                        self.assertEqual(budget["required"], 4_500_000 + extra)
                        self.assertEqual(budget["unassigned_min"], 586_300 + extra)
                        self.assertEqual(budget["closed_max"], 3_913_700)
        self.assertEqual(original, data)

    def test_trials_preserve_the_program_and_account_for_every_square_mm(self):
        data = interpret(BRIEF)
        for balanced in (False, True):
            report, _ = evaluate(BRIEF, data["rooms"], data["envelope"], balanced=balanced)
            from partition_bounds import trial_changes, two_band_excess
            from plan_solver import expand
            rows, size = expand(data["rooms"]), (13000, 8000, 250, 100, 800)
            trials = list(trial_changes(rows, size, two_band_excess(rows, size)))
            self.assertEqual(trials, [{"partition": 0.16}, {"depth": 7.8}])
            self.assertTrue(report["feasible"])
            self.assertEqual(report["coordination"]["two_band_bound"]["unassigned_min"], 586_300)
            for trial in [{}, *trials]:
                dims = dict(data["envelope"], **trial)
                report, plans = evaluate(BRIEF, data["rooms"], dims, balanced=balanced)
                self.assertEqual(len(plans), 3, report["issues"])
                self.assertEqual(len({p["id"] for p in plans}), 3)
                inside = box(250, 250, 12750, round(dims["depth"] * 1000) - 250)
                for plan in plans:
                    self.assertTrue(private_route(plan))
                    self.assertTrue(dining_valid(plan))
                    for item in ("shower", "basin"):
                        self.assertEqual(sum(o["kind"] == item for o in plan["objects"]), 2)
                    cells = plan["cells"]
                    self.assertEqual(len(cells), 9)
                    self.assertEqual(sum(c["requested"] for c in cells), 85)
                    self.assertEqual(sum(c["role"] == "bath" for c in cells), 2)
                    parts = []
                    for cell in cells:
                        shape = Polygon(cell["polygon"])
                        target = round(cell["requested"] * 1e6)
                        self.assertLessEqual(abs(shape.area - target) * 20, target)
                        parts.append(shape)
                    parts.extend(Polygon(path) for path in plan["geometry"]["partitions"])
                    parts.extend(box(*o["box"]) for o in plan["openings"] if o["kind"] == "door" and o["b"])
                    self.assertEqual(sum(p.area for p in parts), inside.area)
                    self.assertTrue(union_all(parts).equals(inside))

    def test_trial_authorisation_is_bound_to_the_new_envelope(self):
        fixture = test_space_program.Studies()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        data = interpret(BRIEF)
        body = dict(engine="2.8", balanced=True, text=BRIEF, rooms=data["rooms"], **data["envelope"])
        client = fixture.c
        report = client.post("p/design/feasibility", json=dict(body, partition=0.16)).json()
        self.assertTrue(report["feasible"], report["issues"])
        pick = dict(body, confirmed=True, variant=report["variants"][0]["id"], token=report["token"])
        for dims in ({}, {"depth": 7.8}):
            response = client.post("p/design/preview", json=dict(pick, **dims))
            self.assertEqual(response.status_code, 409)
