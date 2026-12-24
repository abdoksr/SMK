"""P8-16. Corrupt the emitted artifact, never the geometry submitted for review."""
import asyncio
from copy import deepcopy
from io import StringIO
import unittest
from unittest.mock import patch

import ezdxf

import architecture_files as files
from architecture_brief import interpret
from architecture_engine import evaluate
from export_validator import ExportValidationError, validate
from test_dining_geometry import BRIEF


class ExportValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = BRIEF.format(seats=4)
        parsed = interpret(text)
        _, plans = evaluate(text, parsed["rooms"], parsed["envelope"])
        cls.first, cls.second = plans[:2]
        cls.source = deepcopy(cls.first)
        cls.dxf = files.dxf(cls.first)
        cls.pdf = files.pdf(cls.first)

    def test_p8_16_same_preview_different_circulations(self):
        self.assertEqual(self.first["envelope"], self.second["envelope"])
        for blob, kind in ((self.dxf, "dxf"), (self.pdf, "pdf")):
            with self.subTest(kind=kind):
                self.assertEqual([], validate(self.first, blob, kind))
                issues = validate(self.second, blob, kind)
                self.assertTrue(issues)
                self.assertTrue(all(i["severity"] == "critical" for i in issues))
                self.assertTrue(validate(self.first, blob[:len(blob)//2], kind))
        self.assertEqual(self.first, self.source)

    def test_dimension_override_and_moved_reference_detected(self):
        for change in ("text", "witness"):
            doc = ezdxf.read(StringIO(self.dxf.decode()))
            dim = doc.modelspace().query("DIMENSION")[0]
            length = dim.get_measurement()
            if change == "text":
                dim.dxf.text = "123"
            else:
                dim.dxf.defpoint2 += (1, 0, 0)
                dim.dxf.defpoint3 += (1, 0, 0)
            self.assertEqual(dim.get_measurement(), length)
            self.assertFalse(doc.audit().errors)
            with self.assertRaises(ExportValidationError) as exc:
                files.cad.checked_bytes(doc, self.first)
            self.assertEqual(exc.exception.issues[0]["id"], "DXF_GEOMETRY")

    def test_valid_dxf_with_wrong_target_or_wrong_title_block(self):
        for kind, code in (("scale", "DXF_FRAME"), ("area", "DXF_SCHEDULE")):
            doc = ezdxf.read(StringIO(self.dxf.decode()))
            sheet = doc.layouts.get("SMK-A3")
            if kind == "scale":
                frame, = sheet.query('INSERT[name=="SMK-CARTOUCHE"]')
                frame.get_attrib("ECHELLE").dxf.text = "1/333"
            else:
                sheet.query('TEXT[layer=="SMK-TABLEAU"]')[7].dxf.text = "456"
            self.assertFalse(doc.audit().errors)
            with self.assertRaises(ExportValidationError) as exc:
                files.cad.checked_bytes(doc, self.first)
            self.assertEqual(exc.exception.issues[0]["id"], code)

    def test_pdf_blocked_if_door_strokes_are_missing_from_actual_sheet(self):
        original = files._Vector.path

        def broken(sheet, points, stroke=files.INK, weight=.2, fill=None):
            if weight != .32:
                original(sheet, points, stroke, weight, fill)

        with patch.object(files._Vector, "path", broken):
            with self.assertRaises(ExportValidationError) as exc:
                files.pdf(self.first)
        ticket, = exc.exception.tickets
        self.assertEqual(ticket["category"], "PDF_DOORS")
        self.assertEqual(ticket["owner"], "export_validator")
        self.assertEqual(ticket["status"], "HUMAN_REVIEW_REQUIRED")
        self.assertEqual(ticket["severity"], "CRITICAL")
        self.assertEqual(self.first, self.source)

    def test_pdf_scale_rejected_even_when_contents_have_valid_user_labels(self):
        original = files._Vector.label

        def wrong_scale(sheet, x, y, label, *args):
            if "· A3 · mm" in label:
                label = "1/333 · A3 · mm"
            original(sheet, x, y, label, *args)

        with patch.object(files._Vector, "label", wrong_scale):
            with self.assertRaises(ExportValidationError) as exc:
                files.pdf(self.first, "en")
        self.assertEqual(exc.exception.issues[0]["id"], "PDF_LEGEND")

    def test_pdf_swapped_rows_are_not_accepted_even_if_totals_match(self):
        original = files._Vector.label

        def wrong_row(sheet, x, y, label, *args):
            if x == 386 and y in (227, 217):
                y = 444-y
            original(sheet, x, y, label, *args)

        with patch.object(files._Vector, "label", wrong_row):
            with self.assertRaises(ExportValidationError) as exc:
                files.pdf(self.first)
        self.assertEqual(exc.exception.issues[0]["id"], "PDF_SCHEDULE")

    def test_hidden_wall_layer_rejected(self):
        doc = ezdxf.read(StringIO(self.dxf.decode()))
        doc.layers.get("SMK-MURS").off()
        with self.assertRaises(ExportValidationError) as exc:
            files.cad.checked_bytes(doc, self.first)
        self.assertEqual(exc.exception.issues[0]["id"], "DXF_GEOMETRY")

    def test_pdf_global_scale_blocked_by_export_api_with_ticket(self):
        from fastapi import HTTPException
        from test_space_program import design

        original = files._Vector.__init__

        def shrink(sheet, stream):
            original(sheet, stream)
            sheet.page.scale(.9, .9)

        with patch.object(files._Vector, "__init__", shrink):
            with self.assertRaises(HTTPException) as exc:
                asyncio.run(design.render_plan(self.first, {}, "pdf", "fr"))
        self.assertEqual(exc.exception.status_code, 422)
        ticket, = exc.exception.detail["tickets"]
        self.assertEqual(ticket["category"], "PDF_TRANSFORM")
        self.assertEqual(ticket["description"], exc.exception.detail["message"])

    def test_unresolved_critical_block_preserves_original_ticket(self):
        plan = deepcopy(self.first)
        ticket = dict(issue_id="SMK-C001", category="DOOR_COLLISION", severity="CRITICAL",
                      owner="openings_agent", status="RECHECK_FAILED", location="WC",
                      description="Conflit", proposed_action="Vérifier le débattement")
        plan["coordination"] = dict(tickets=[ticket])
        for renderer in (files.pdf, files.dxf, files.png):
            with self.assertRaises(ExportValidationError) as exc:
                renderer(plan)
            self.assertEqual(exc.exception.tickets, [ticket])
        ticket["status"] = "RESOLVED"
        self.assertEqual(files.pdf(plan), self.pdf)

    def test_component_without_its_strokes_may_not_pass_both_renderers(self):
        from architectural_coordinator import coordinate

        for layer in ("doors", "windows", "sanitary", "fixtures"):
            with self.subTest(layer=layer):
                plan = deepcopy(self.first)
                plan["geometry"][layer] = []
                result = coordinate(plan)
                self.assertIsNone(result.plan)
                self.assertIn("SYMBOL_MISMATCH", {t["category"] for t in result.analysis["tickets"]})
                for renderer in (files.pdf, files.dxf):
                    with self.assertRaises(ExportValidationError) as exc:
                        renderer(plan)
                    self.assertEqual(exc.exception.issues[0]["id"], "SYMBOL_MISMATCH")

    def test_sliding_track_and_wc_fold_must_match_their_openings(self):
        from symbol_coverage import verify_symbols

        self.assertFalse(verify_symbols(self.first))
        for kind in ("sliding", "folding"):
            plan = deepcopy(self.first)
            index, op = next((i, o) for i, o in enumerate(plan["openings"], 1) if o.get(kind))
            left, low, right, high = op["box"]
            # Remove only the panel or a fold jamb, preserving the other doors.
            lines = plan["geometry"]["doors"]
            stroke = next(path for path in lines if path[0] == path[-1]
                          and all(left <= x <= right and low <= y <= high for x, y in path)
                          and (kind == "folding" or max(max(z)-min(z) for z in zip(*path)) == op["clear"]))
            lines.remove(stroke)
            issue, = verify_symbols(plan)
            self.assertEqual(issue["opening_index"], index)

    def test_direct_revision_must_export_the_new_symbols(self):
        from test_direct_edit import COMMAND
        from test_redistribution import edit, studies
        from symbol_coverage import verify_symbols

        text, plans = studies("appartement_b")
        before = plans[0]
        report, choices = edit(text, before, COMMAND, lock_envelope=False)
        self.assertTrue(report["feasible"])
        after, = choices
        self.assertFalse(verify_symbols(after))
        self.assertTrue(files.pdf(after).startswith(b"%PDF"))
        self.assertFalse(validate(after, files.dxf(after), "dxf"))
        for layer in ("windows", "doors"):
            stale = deepcopy(after)
            stale["geometry"][layer] = before["geometry"][layer]
            self.assertTrue(verify_symbols(stale))
            with self.assertRaises(ExportValidationError):
                files.pdf(stale)
