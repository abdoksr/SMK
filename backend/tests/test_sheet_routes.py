"""Exercise the project, role and file boundaries without a live database."""

import os
import sys
import unittest
from io import BytesIO
from secrets import token_hex
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import guide_service
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pypdf import PdfReader
from test_sheet_analysis import fixture


class SheetRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(
            os.environ,
            MONGO_URL="mongodb://127.0.0.1:1",
            DB_NAME="test_no_io",
            JWT_SECRET_ORG=token_hex(32),
            JWT_SECRET=token_hex(32),
        ):
            import guide_routes
            import org_routes
        cls.app = FastAPI()
        cls.app.include_router(guide_routes.router)
        cls.client = TestClient(cls.app)
        cls.addClassCleanup(cls.client.close)
        cls.raw = fixture()
        cls.org = org_routes

    def setUp(self):
        self.user = dict(role="direction", email="direction@example.invalid", id="owner")
        self.enterContext(patch.dict(os.environ, FOUNDER_EMAIL=self.user["email"]))

        async def current_user():
            if self.user is None:
                raise HTTPException(401)
            return self.user

        def project(query, projection):
            if query == {"id": "demo", "owner_id": "owner"}:
                return dict(query)

        self.find = AsyncMock(side_effect=project)
        db = SimpleNamespace(projects=SimpleNamespace(find_one=self.find))
        self.enterContext(patch.object(self.org, "db", db))
        self.enterContext(
            patch.dict(self.app.dependency_overrides, {self.org.get_current_user: current_user})
        )

    def post(self, action, data=None, media="application/pdf", pid="demo", **params):
        return self.client.post(
            f"/api/org/projects/{pid}/design/guide/sheet/{action}",
            content=self.raw if data is None else data,
            params=params,
            headers={"Content-Type": media},
        )

    def test_project_and_role_checked_before_processing(self):
        with patch.object(guide_service, "sheet") as job:
            for action in ("review", "pdf", "checklist"):
                self.assertEqual(self.post(action, pid="other").status_code, 404)
            self.user.update(role="viewer")
            for action in ("review", "pdf", "checklist"):
                self.assertEqual(self.post(action).status_code, 403)
            self.user = None
            self.assertEqual(self.post("review").status_code, 401)
            job.assert_not_called()
        self.assertEqual(self.find.await_count, 3)

    def test_bad_requests_do_not_spawn_a_worker(self):
        with patch.object(guide_service, "_worker") as job:
            self.assertEqual(self.post("other").status_code, 422)
            self.assertEqual(self.post("review", media="image/png").status_code, 415)
            self.assertEqual(self.post("review", b"x" * (guide_service.PDF_LIMIT + 1)).status_code, 413)
            self.assertEqual(self.post("review", b"").status_code, 422)
            self.assertEqual(self.post("review", scale="100.0").status_code, 422)
            self.assertEqual(self.post("pdf", confirmed=False).status_code, 422)
            self.assertEqual(self.post("pdf").status_code, 422)
            job.assert_not_called()

    def test_child_limits_and_argument_isolation(self):
        for action in ("review", "pdf", "checklist"):
            with patch.object(guide_service, "_worker", return_value=b"ok") as job:
                self.assertEqual(self.post(action, scale=100, confirmed=True).status_code, 200)
                args, raw, timeout = job.call_args.args
                self.assertEqual(raw, self.raw)
                self.assertEqual(timeout, 35)
                self.assertEqual(args[3:], ["100", action, "1"])
                self.assertEqual(
                    job.call_args.kwargs["max_output"], 2500000 if action == "review" else 12 << 20
                )

    def test_larger_output_limit_is_opt_in_and_releases_the_gate(self):
        args = [sys.executable, "-B", "-c", "import sys; sys.stdout.buffer.write(bytes(2500001))"]
        with self.assertRaises(HTTPException) as caught:
            guide_service._worker(args, b"", 5)
        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(len(guide_service._worker(args, b"", 5, max_output=12 << 20)), 2500001)

    def test_reader_errors_are_readable_and_private(self):
        bad = self.post("review", scale=99)
        self.assertEqual(bad.status_code, 422)
        self.assertIn("Échelle", bad.json()["detail"])
        malformed = self.post("review", b"%PDF-synthetic-unreadable")
        self.assertEqual(malformed.status_code, 422)
        self.assertNotIn("synthetic-unreadable", malformed.text)
        self.assertNotIn("Traceback", malformed.text)

    def test_synthetic_drawing_through_real_child(self):
        review = self.post("review")
        self.assertEqual(review.status_code, 200, review.text)
        self.assertEqual(review.headers["cache-control"], "no-store")
        self.assertEqual(review.headers["content-type"], "application/json")
        report = review.json()
        self.assertTrue(report["ready"], report)
        self.assertEqual(report["scale"], 100)
        self.assertGreater(report["dimensions"], 0)
        for action in ("pdf", "checklist"):
            reply = self.post(action, scale=100, confirmed=(action == "pdf"))
            self.assertEqual(reply.status_code, 200, reply.content[:200])
            self.assertEqual(reply.headers["cache-control"], "no-store")
            self.assertEqual(reply.headers["content-type"], "application/pdf")
            self.assertIn("attachment", reply.headers["content-disposition"])
            pages = PdfReader(BytesIO(reply.content)).pages
            if action == "pdf":
                self.assertEqual(len(pages), 1)
                self.assertEqual(tuple(pages[0].mediabox), (0, 0, 1000, 700))
            else:
                self.assertIn("Contrôles manuels", pages[-1].extract_text())

    def test_confirmed_wrong_scale_blocks_drawing_but_preserves_checklist(self):
        report = self.post("review", scale=50).json()
        self.assertFalse(report["ready"])
        self.assertTrue(any(i["severity"] == "error" for i in report["issues"]))
        denied = self.post("pdf", scale=50, confirmed=True)
        self.assertEqual(denied.status_code, 422)
        self.assertIn("1/100", denied.json()["detail"])
        reply = self.post("checklist", scale=50)
        self.assertEqual(reply.status_code, 200)
        first = PdfReader(BytesIO(reply.content)).pages[0].extract_text()
        self.assertIn("Cotation en attente", first)
        self.assertIn("Blocage", first)
