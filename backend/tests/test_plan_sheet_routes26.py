"""Styles are transient views of the selected, approved plan."""
import asyncio
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from pypdf import PdfReader

import test_space_program
from test_plan_revision import brief


class PlanSheetRoutes(unittest.TestCase):
    def setUp(self):
        test_space_program.Studies.setUp(self)

    def post(self, route, body, status=200, project="p"):
        res = self.c.post(project + "/design/" + route, json=body)
        self.assertEqual(res.status_code, status, (route, res.content[:300]))
        return res

    def approve(self, name):
        body = {"text": Path(__file__).with_name(name + ".txt").read_text(encoding="utf-8")}
        review = self.post("levels/review", body).json()
        self.assertNotIn("workspace", review["floors"][0])
        return dict(body, token=review["token"], confirmed=True)

    def assert_sheets(self, floor):
        sheets = floor["workspace"]["sheets"]
        self.assertEqual(set(sheets), {"presentation", "technique"})
        self.assertNotEqual(sheets["presentation"], sheets["technique"])
        for xml in sheets.values():
            self.assertEqual(ET.fromstring(xml).tag, "{http://www.w3.org/2000/svg}svg")

    def test_r2_has_two_previews_per_floor_and_consistent_attachments(self):
        approved = self.approve("levels2")
        result = self.post("levels/preview", approved).json()
        self.assertEqual(len(result["floors"]), 3)
        for floor in result["floors"]:
            self.assert_sheets(floor)
            self.assertIn("comfort", floor["workspace"])
        body = dict(approved, index=1)
        url = "levels/export/"
        classic = self.post(url + "pdf", body).content
        self.assertEqual(classic, self.post(url + "pdf?sheet_style=classic", body).content)
        selected = []
        for style in ("presentation", "technique"):
            for fmt, marker in (("pdf", b"%PDF"), ("dxf", b"SECTION"), ("png", b"PNG")):
                res = self.post(url + fmt + "?sheet_style=" + style, body)
                self.assertIn(marker, res.content[:64])
                self.assertIn("N1-" + style + "." + fmt, res.headers["content-disposition"])
                self.assertIn("no-store", res.headers["cache-control"])
                if fmt == "pdf":
                    self.assertNotEqual(res.content, classic)
                    selected.append(res.content)
        self.assertNotEqual(*selected)
        full = self.post(url + "pdf?sheet_style=both", body)
        self.assertEqual(len(PdfReader(BytesIO(full.content)).pages), 6)
        self.assertEqual(self.c.get("p/design/history").json()["items"], [])

    def test_stack_history_reuses_the_approved_geometry_without_storing_svgs(self):
        approved = self.approve("levels1")
        floors = self.post("levels/preview", approved).json()["floors"]
        key = self.post("levels/save", approved).json()["id"]
        doc = asyncio.run(self.db.design_studies.find_one({"id": key}))
        self.assertNotIn("sheet_style", doc["study"])
        self.assertTrue(all("workspace" not in p for p in doc["plan"]["floors"]))
        saved = self.c.get("p/design/history/" + key).json()
        self.assertEqual(floors, saved["plan"]["floors"])
        url = f"levels/history/{key}/export/pdf?sheet_style="
        body = dict(confirmed=True, index=0)
        for style, pages in (("both", 4), ("presentation", 1), ("technique", 1)):
            data = self.post(url + style, body).content
            self.assertEqual(len(PdfReader(BytesIO(data)).pages), pages)
        self.post(url + "both", body, 404, "second")
        self.post(url + "both", dict(body, confirmed=False), 409)
        self.post(url + "both", dict(body, index=2), 422)
        asyncio.run(self.db.design_studies.update_one({"id": key}, {"$set": {"plan.area": 0}}))
        self.post(url + "both", body, 409)

    def test_invalid_styles_and_unapproved_exports_fail_closed(self):
        body = dict(self.approve("levels1"), index=1)
        url = "levels/export/pdf?sheet_style="
        self.post(url + "paper", body, 422)
        self.post("levels/export/png?sheet_style=both", body, 422)
        self.post("levels/export/ifc?sheet_style=technique", body, 422)
        self.post(url + "both", dict(body, confirmed=False), 422)
        self.post(url + "both", dict(body, token="a" * 64), 409)
        self.post(url + "presentation", body, 409, "second")
        self.post(url + "presentation", dict(body, geometry={}), 422)
        with patch("plan_sheets.export", side_effect=ValueError("internal")):
            res = self.post(url + "technique", body, 422)
            self.assertNotIn(b"internal", res.content)
        self.user["role"] = "viewer"
        self.post(url + "both", body, 403)

    def test_new_and_saved_single_plan_and_revision(self):
        study = brief("appartement_b")
        report = self.post("feasibility", study).json()
        body = dict(study, confirmed=True, token=report["token"], variant=report["variants"][0]["id"])
        self.assert_sheets(self.post("preview", body).json())
        self.post("export/pdf?sheet_style=both", body, 422)
        self.post("export/pdf?sheet_style=technique", dict(body, confirmed=False), 422)
        self.post("export/pdf?sheet_style=technique", body)
        key = self.post("save", body).json()["id"]
        request = dict(source_id=key, locked_rooms=[6, 4], lock_envelope=False,
                       instruction="Ajoute une fenêtre dans la chambre 2.")
        review = self.post("revision/propose", request).json()
        choice = dict(request, confirmed=True, token=review["token"], variant=review["variants"][0]["id"])
        revision = self.post("revision/preview", choice).json()
        self.assert_sheets(revision)
        self.post("revision/export/pdf?sheet_style=presentation", choice)
        self.post("revision/export/pdf?sheet_style=presentation", dict(choice, confirmed=False), 422)
        copy = self.post("revision/save", choice).json()["id"]
        self.assertEqual(self.c.get("p/design/history/" + copy).json()["plan"], revision)
        for item in (key, copy):
            route = f"history/{item}/export/pdf?sheet_style=technique"
            self.post(route, dict(confirmed=False), 422)
            self.post(route, dict(confirmed=True))

    def test_no_implicit_conversion_of_zoning_or_unapproved_area(self):
        zones = test_space_program.study()
        self.assertNotIn("workspace", self.post("preview", zones).json())
        self.post("export/pdf?sheet_style=presentation", zones, 422)
        studio = brief("studio")
        original = dict(text=studio["text"], rooms=studio["rooms"], width=studio["width"], studio=True)
        self.post("export/pdf?sheet_style=presentation", original, 422)
        self.post("save", dict(original, accepted_area=29.95, sheet_style="presentation"), 422)

    def test_compatible_studio_keeps_the_area_check_after_restore(self):
        studio = brief("studio")
        original = dict(text=studio["text"], rooms=studio["rooms"], width=studio["width"], studio=True)
        plan = self.post("preview", original).json()
        self.assert_sheets(plan)
        key = self.post("save", dict(original, accepted_area=plan["area"])).json()["id"]
        saved = self.c.get("p/design/history/" + key).json()
        self.assertEqual(saved["plan"], plan)
        link = "export/png?sheet_style=technique"
        self.post(link, saved["study"], 422)
        accepted = dict(saved["study"], accepted_area=plan["area"])
        result = self.post(link, accepted)
        self.assertEqual(result.headers["content-type"], "image/png")
        self.assertTrue(result.content.startswith(b"\x89PNG"))
        self.post("export/pdf?sheet_style=presentation", accepted)
        self.post("export/dxf?sheet_style=technique", accepted)
