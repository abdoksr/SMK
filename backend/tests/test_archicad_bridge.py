"""No real project or Archicad instance. Exercise a downloaded reader on an isolated JSON fixture."""
import asyncio
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

import archicad_reader as reader
with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import archicad_bridge as bridge
    import org_routes as org


def fixture():
    return dict(format=reader.FORMAT, version=28, build=3000, created_at="2026-12-24T09:10:00Z",
                counts={name: 3 for name in reader.TYPES}, measured_zones=2, area_m2=30.125)


class JsonFixture(BaseHTTPRequestHandler):
    """Graphisoft API wire format, with an intentionally unavailable third zone."""

    def log_message(self, *_):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append(body)
        command = body.get("command")
        if command == "API.GetProductInfo":
            result = {"version": self.server.version, "buildNumber": 3000, "languageCode": "FRA"}
        elif command == "API.GetElementsByType":
            result = {"elements": self.server.elements}
        elif command == "API.GetPropertyIds":
            result = {"properties": [{"propertyId": self.server.prop}]}
        elif command == "API.GetPropertyValuesOfElements":
            result = {"propertyValuesForElements": [
                {"propertyValues": [{"propertyValue": {"type": "area", "status": "normal", "value": val}}]}
                for val in (10.125, 20.0)] + [{"error": {"message": "private", "code": 1}}]}
        else:
            self.send_error(400)
            return
        data = json.dumps({"succeeded": True, "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Bridge(unittest.TestCase):
    def setUp(self):
        self.db = AsyncMongoMockClient().studio
        self.user = dict(id="owner", email="director@example.org", role="direction")
        for ctx in (patch.object(org, "db", self.db), patch.dict(os.environ, FOUNDER_EMAIL=self.user["email"])):
            ctx.start()
            self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(bridge.router)
        app.dependency_overrides[org.get_current_user] = lambda: self.user
        self.c = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.c.close)
        asyncio.run(self.db.projects.insert_many([
            {"id": "project", "owner_id": "owner", "name": "Private", "surface": "unchanged"},
            {"id": "second", "owner_id": "owner"}, {"id": "private", "owner_id": "other"}]))
        self.path = "projects/project/archicad"

    def start_fixture(self):
        # Bind our own fixture only. Never try connecting to another local application.
        for port in range(19743, 19722, -1):
            try:
                http = HTTPServer(("127.0.0.1", port), JsonFixture)
                break
            except OSError:
                continue
        else:
            self.fail("No free local JSON fixture port")
        http.version = 28
        http.calls = []
        http.elements = [{"elementId": {"guid": str(uuid4()).upper()}} for _ in range(3)]
        http.prop = {"guid": str(uuid4()).upper()}
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(http.shutdown)
        return http, port

    def test_extracted_script_actual_http_loopback(self):
        http, port = self.start_fixture()
        kit = self.c.get(self.path + "/kit")
        self.assertEqual(kit.headers["content-type"], "application/zip")
        with ZipFile(BytesIO(kit.content)) as bundle, TemporaryDirectory() as tmp:
            self.assertEqual(set(bundle.namelist()), {"SMK-Archicad.py", "Lire-la-maquette.cmd", "Guide.txt"})
            self.assertEqual(bundle.read("SMK-Archicad.py"), Path(reader.__file__).read_bytes())
            self.assertNotIn(b"director@example.org", bundle.read("SMK-Archicad.py"))
            self.assertIn(b"SMK-Archicad.py", bundle.read("Lire-la-maquette.cmd"))
            bundle.extractall(tmp)
            subprocess.run([sys.executable, "-I", "SMK-Archicad.py", "--port", str(port)], cwd=tmp, check=True,
                           timeout=25, capture_output=True, env={"PATH": os.environ["PATH"], "LANG": "C.UTF-8"})
            files = list(Path(tmp).glob("*.json"))
            self.assertEqual(len(files), 1)
            raw = files[0].read_text()
            report = json.loads(raw)
            self.assertEqual(report, dict(fixture(), created_at=report["created_at"]))
            self.assertNotIn("guid", raw)
            self.assertNotIn("private", raw)
            self.assertEqual(http.calls[0], {"command": "API.GetProductInfo"})
            self.assertEqual([x["parameters"]["elementType"] for x in http.calls[1:9]], list(reader.TYPES))
            self.assertEqual(http.calls[9], {"command": "API.GetPropertyIds", "parameters": {"properties": [
                {"type": "BuiltIn", "nonLocalizedName": "Zone_CalculatedArea"}]}})
            self.assertEqual(http.calls[10], {"command": "API.GetPropertyValuesOfElements", "parameters": {
                "elements": http.elements, "properties": [{"propertyId": http.prop}]}})
            response = self.c.post(self.path, content=raw, headers={"content-type": "application/json"})
            self.assertEqual(response.json(), {"created": True})
            self.assertEqual(self.c.get(self.path).json()["items"][0]["report"], report)

    def test_windows_diagnostic_only_requests_version_and_writes_nothing(self):
        http, port = self.start_fixture()
        kit = self.c.get(self.path + "/kit")
        self.assertEqual(kit.headers["cache-control"], "private, no-store")
        with ZipFile(BytesIO(kit.content)) as bundle, TemporaryDirectory() as tmp:
            guide = bundle.read("Guide.txt").decode("utf-8-sig")
            for part in ("--check", "SMK-SURFACES", "blank Archicad", "mesure"):
                self.assertIn(part, guide)
            bundle.extractall(tmp)
            before = {f.name: f.read_bytes() for f in Path(tmp).iterdir()}
            command = [sys.executable, "-I", "SMK-Archicad.py", "--check", "--port", str(port)]
            result = subprocess.run(command, cwd=tmp, check=True, timeout=15, capture_output=True)
            self.assertIn(b"Archicad 28 / build 3000", result.stdout)
            self.assertEqual(http.calls, [{"command": "API.GetProductInfo"}])
            self.assertEqual(before, {f.name: f.read_bytes() for f in Path(tmp).iterdir()})
            self.assertEqual(self.c.get(self.path).json(), {"items": []})

    def test_incompatible_version_stops_before_reading_elements(self):
        http, port = self.start_fixture()
        http.version = 23
        with self.assertRaises(ValueError):
            reader.collect(port)
        self.assertEqual(http.calls, [{"command": "API.GetProductInfo"}])

    def test_unavailable_or_missing_surface_never_assumed_zero(self):
        http, port = self.start_fixture()
        http.version = 24
        report = reader.collect(port)
        self.assertEqual(report["measured_zones"], 0)
        self.assertIsNone(report["area_m2"])
        self.assertEqual(len(http.calls), 9)
        http.version = 28
        http.elements = []
        self.assertIsNone(reader.collect(port)["area_m2"])
        self.assertEqual(len(http.calls), 18)

    def test_reader_guards(self):
        for port, command in [(19722, "GetProductInfo"), (19744, "GetProductInfo"), (19723, "Other")]:
            with self.assertRaises(ValueError):
                reader.read(port, command)

    def test_project_scope_and_retries(self):
        self.assertTrue(self.c.post(self.path, json=fixture()).json()["created"])
        self.assertFalse(self.c.post(self.path, json=fixture()).json()["created"])
        history = self.c.get(self.path).json()
        self.assertEqual(len(history["items"]), 1)
        self.assertEqual(set(history["items"][0]), {"imported", "report"})
        self.assertEqual(self.c.get("projects/second/archicad").json(), {"items": []})
        self.assertTrue(self.c.post("projects/second/archicad", json=fixture()).json()["created"])
        self.assertEqual(asyncio.run(self.db.projects.find_one({"id": "project"}))["surface"], "unchanged")

    def test_archived_project_refuses_new_reports_and_keeps_history(self):
        self.assertTrue(self.c.post(self.path, json=fixture()).json()["created"])
        saved = self.c.get(self.path).json()
        asyncio.run(self.db.projects.update_one({"id": "project"}, {"$set": {"status": "archive"}}))
        response = self.c.post(self.path, json=dict(fixture(), area_m2=40))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.c.get(self.path).json(), saved)
        self.assertEqual(asyncio.run(self.db.archicad_reports.count_documents({})), 1)

    def test_director_only_and_wrong_project(self):
        for role, email, project, code in [
            ("direction", "director@example.org", "private", 404),
            ("direction", "other@example.org", "project", 403),
            ("collaborator", "director@example.org", "project", 403),
            ("viewer", "director@example.org", "project", 403),
        ]:
            self.user.update(role=role, email=email)
            path = "projects/" + project + "/archicad"
            self.assertEqual(self.c.get(path).status_code, code)
            self.assertEqual(self.c.get(path + "/kit").status_code, code)
            self.assertEqual(self.c.post(path, json=fixture()).status_code, code)

    def test_untrusted_files_rejected(self):
        row = fixture()
        for patch_fields in [{"email": "hidden"}, {"counts": dict(row["counts"], guid="hidden")},
                             {"counts": dict(row["counts"], Wall=True)}, {"area_m2": -1}, {"area_m2": None},
                             {"measured_zones": 4}, {"version": 24}, {"created_at": "2026-02-31T00:00:00Z"}]:
            response = self.c.post(self.path, json=dict(row, **patch_fields))
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("hidden", response.text)
        headers = {"content-type": "application/json"}
        for raw in [b"\xff", b"[" * 1200, json.dumps(row).replace("30.125", "NaN"),
                    json.dumps(row).replace('"version":', '"version": 24, "version":')]:
            self.assertEqual(self.c.post(self.path, content=raw, headers=headers).status_code, 422)
        self.assertEqual(self.c.post(self.path, content=b" " * 4097, headers=headers).status_code, 413)
        self.assertEqual(self.c.post(self.path, content=b"[]").status_code, 415)
        self.assertEqual(self.c.get(self.path).json(), {"items": []})
