"""Project-bound previews and exports over real FastAPI routes, without a database."""
from io import StringIO
import os
from secrets import token_hex
import unittest
from unittest.mock import patch
from xml.etree.ElementTree import fromstring

import ezdxf
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from verify_stairs20 import BASE


class SheetRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The regular router imports Mongo's lazy client. No credentials, IO or
        # database operations are necessary here. Override only the auth boundary.
        with patch.dict(os.environ, MONGO_URL="mongodb://127.0.0.1:1",
                        DB_NAME="test_no_io", JWT_SECRET_ORG=token_hex(32), JWT_SECRET=token_hex(32)):
            import guide_routes
        cls.routes = guide_routes
        cls.app = FastAPI()
        cls.app.include_router(guide_routes.router)
        cls.user = "reviewer"

        async def director():
            if not cls.user:
                raise HTTPException(401)
            return cls.user

        async def access(pid, user):
            if pid == "restricted":
                raise HTTPException(403)
            return {}, {"project": pid, "viewer": user}

        cls.app.dependency_overrides[guide_routes.director] = director
        guards = [patch.object(guide_routes, "access", access),
                  patch.object(guide_routes, "JWT_SECRET_ORG", token_hex(32))]
        for guard in guards:
            guard.start()
            cls.addClassCleanup(guard.stop)
        cls.client = TestClient(cls.app)
        cls.addClassCleanup(cls.client.close)

    def setUp(self):
        type(self).user = "reviewer"

    def post(self, action, data, project="synthetic"):
        return self.client.post(f"/api/org/projects/{project}/design/guide/stairs/{action}", json=data)

    def choice(self):
        response = self.post("review", BASE)
        self.assertEqual(response.status_code, 200)
        return dict(BASE, confirmed=True, kind="l", token=response.json()["token"])

    def test_scope_and_director_are_required_on_both_routes(self):
        for action in ("review", "export/pdf"):
            type(self).user = "reviewer"
            self.assertEqual(self.post(action, {}, "restricted").status_code, 403)
            type(self).user = ""
            self.assertEqual(self.post(action, {}).status_code, 401)

    def test_request_limits(self):
        for entry in (dict(height="3000"), dict(turn="other"), dict(width=False),
                      dict(opening_width=1500), dict(steps=[]), dict(mode="fast")):
            self.assertEqual(self.post("review", {**BASE, **entry}).status_code, 422)
        self.assertEqual(self.post("review", dict(BASE, extra="x"*4100)).status_code, 413)
        self.assertEqual(self.post("export/svg", BASE).status_code, 422)

    def test_preview_is_the_sheet_not_a_separate_plan(self):
        result = self.post("review", BASE)
        self.assertEqual(result.headers["cache-control"], "no-store")
        data = result.json()
        self.assertEqual(len(data["options"]), 5)
        self.assertEqual(data["plan_view"], [11, 44, 177, 171])
        for o in data["options"]:
            root = fromstring(o["svg"])
            self.assertTrue(root.tag.endswith("svg"))
            self.assertNotIn("steps", o)
            self.assertTrue(any("Coupe développée" in (n.text or "") for n in root.iter()))

    def test_review_cannot_be_reused_after_changes_or_outside_project(self):
        choice = self.choice()
        for edit in (dict(confirmed=False), dict(going=290), dict(mode="balanced"), dict(turn="left")):
            self.assertEqual(self.post("export/pdf", {**choice, **edit}).status_code, 409)
        self.assertEqual(self.post("export/pdf", choice, "other").status_code, 409)
        type(self).user = "second"
        self.assertEqual(self.post("export/dxf", choice).status_code, 409)

    def test_no_drawing_for_refused_shape(self):
        body = dict(BASE, width=900, depth=950)
        data = self.post("review", body).json()
        self.assertTrue(all(not r["ok"] and r["reasons"] and "svg" not in r for r in data["options"]))
        choice = dict(body, token=data["token"], kind="l", confirmed=True)
        self.assertEqual(self.post("export/dxf", choice).status_code, 422)

    def test_signed_pair(self):
        choice = self.choice()
        for fmt in ("dxf", "pdf"):
            response = self.post("export/"+fmt, choice)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertIn("SMK-escalier-l."+fmt, response.headers["content-disposition"])
            if fmt == "dxf":
                self.assertEqual(ezdxf.read(StringIO(response.content.decode())).units, 4)
            else:
                self.assertTrue(response.content.startswith(b"%PDF"))
