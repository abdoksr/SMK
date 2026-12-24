"""Run the guarded preflight with disposable accounts on an isolated replica set."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from pymongo import MongoClient
import preview_check


class Preview(unittest.TestCase):
    def test_guard(self):
        with patch.dict(os.environ, RENDER_EXTERNAL_HOSTNAME="smk-preprod-backend.onrender.com",
                        SMK_PREVIEW_PROBE="a"*40, RENDER_GIT_COMMIT="a"*40,
                        DB_NAME="smk_preprod_finance", DB_NAME_ORG="smk_preprod_organisation"):
            self.assertTrue(preview_check.selected())
            for key in ("RENDER_EXTERNAL_HOSTNAME", "SMK_PREVIEW_PROBE", "RENDER_GIT_COMMIT", "DB_NAME", "DB_NAME_ORG"):
                with patch.dict(os.environ, {key: "other"}):
                    self.assertFalse(preview_check.selected())

    def test_probe_reads_cad_and_pdf_bytes(self):
        import brief_interpreter
        import architecture_files
        import studio_plan
        source = Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")
        parsed = brief_interpreter.analyse(source)
        plan = studio_plan.generate(parsed["rooms"], parsed["envelope"])
        dxf = architecture_files.dxf(plan)
        pdf = architecture_files.pdf(plan)
        preview_check._architecture_dxf(dxf, plan)
        preview_check._architecture_pdf(pdf)
        with self.assertRaises(RuntimeError):
            preview_check._architecture_pdf(pdf[:-12])
        with self.assertRaises(RuntimeError):
            preview_check._architecture_dxf(dxf, dict(plan, depth=7))
        plan["cells"][0]["requested"] += 1
        with self.assertRaises(RuntimeError):
            preview_check._architecture_dxf(dxf, plan)

    def test_measured_wc_zone_rejects_one_mm_intrusion_or_shortfall(self):
        from shapely import box

        def rectangle(x, y, r, t):
            return list(box(x, y, r, t).exterior.coords)

        door = {"kind": "door", "a": 1, "b": 2, "box": [50, 1800, 950, 1900], "clear": 800,
                "sliding": False, "swing": rectangle(62, 1455, 938, 1800)}
        plan = {
            "cells": [{"number": 1, "role": "wc", "polygon": rectangle(0, 0, 1000, 1800)},
                      {"number": 2, "role": "corridor"}],
            "objects": [{"cell": 1, "kind": "toilet", "polygon": rectangle(305, 0, 695, 655)}],
            "openings": [door],
        }
        preview_check._verify_wc_square(plan)  # tangent at 655 + 800 mm
        for change in ({"swing": rectangle(62, 1454, 938, 1800)}, {"swing": []},
                       {"box": [50, 1800, 949, 1900]}, {"clear": 799}):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                preview_check._verify_wc_square(dict(plan, openings=[dict(door, **change)]))
        folding = dict(door, folding=True, swing=rectangle(62, 1505, 938, 1800))
        preview_check._verify_wc_square(dict(plan, openings=[folding]))
        with self.assertRaises(RuntimeError):
            folding["swing"] = rectangle(62, 1504, 938, 1800)
            preview_check._verify_wc_square(dict(plan, openings=[folding]))
        plan["objects"].append({"cell": 1, "kind": "basin", "polygon": rectangle(0, 800, 101, 1200)})
        with self.assertRaises(RuntimeError):
            preview_check._verify_wc_square(plan)

    def test_footprint_ignores_reflections_and_labels_but_detects_layout_changes(self):
        cells = [
            {"role": "living", "polygon": [(0, 0), (7000, 0), (7000, 2500), (3000, 2500), (3000, 5000), (0, 5000)]},
            {"role": "bedroom", "polygon": [(3000, 2500), (5000, 2500), (5000, 5000), (3000, 5000)]},
            {"role": "bedroom", "polygon": [(5000, 2500), (7000, 2500), (7000, 5000), (5000, 5000)]},
        ]

        def footprint(items):
            return preview_check._layout_footprint({"width": 7, "depth": 5, "cells": items})

        original = footprint(cells)
        for fx, fy in ((False, False), (True, False), (False, True), (True, True)):
            others = []
            for i, cell in enumerate(reversed(cells)):
                points = [(7000 - x if fx else x, 5000 - y if fy else y) for x, y in cell["polygon"]]
                points = list(reversed(points[1:] + points[:1]))
                others.append(dict(cell, number=i, name=str(i), polygon=points + [points[0]]))
            self.assertEqual(original, footprint(others))
        extra = [(2000, 0)] + cells[0]["polygon"][1:] + [(0, 0)]
        self.assertEqual(original, footprint([dict(cells[0], polygon=extra), *cells[1:]]))
        shifted = [dict(cell, polygon=[(x + 300 if x == 5000 else x, y) for x, y in cell["polygon"]])
                   for cell in cells]
        self.assertNotEqual(original, footprint(shifted))
        self.assertNotEqual(original, footprint([dict(cells[0], role="kitchen"), *cells[1:]]))

    def test_network_counts_only_direct_passages_by_role(self):
        cells = [{"number": i, "role": role} for i, role in enumerate(
            ("entry", "corridor", "bedroom", "bedroom", "living"), start=1)]

        def network(*openings):
            return preview_check._circulation_network({"cells": cells, "openings": openings})

        exterior = dict(kind="door", a=0, b=1, clear=900)
        hall = dict(kind="open", a=1, b=2, clear=800)
        bedroom = dict(kind="door", a=2, b=3, clear=800)
        original = network(exterior, hall, bedroom)
        self.assertEqual(original, {("door", "entry", "outside"), ("open", "corridor", "entry"),
                                    ("door", "bedroom", "corridor")})
        self.assertEqual(original, network(dict(bedroom, a=4, b=2), dict(exterior, a=1, b=0),
                                           hall, dict(hall, a=2, b=1, clear=1600),
                                           dict(kind="window", a=5, b=0, clear=1500),
                                           dict(kind="open", a=5, b=1, clear=799)))
        self.assertNotEqual(original, network(exterior, hall, bedroom, dict(hall, b=5)))
        self.assertNotEqual(original, network(exterior, dict(hall, kind="door"), bedroom))

    @unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL required")
    def test_preview(self):
        client = MongoClient(os.environ["SMK_TEST_MONGO_URL"])
        self.addCleanup(client.close)
        prefix = "smk_check_test_" + uuid4().hex
        env = dict(DB_NAME=prefix+"_fin", DB_NAME_ORG=prefix+"_org", MONGO_URL=os.environ["SMK_TEST_MONGO_URL"],
                   FOUNDER_EMAIL="test@example.org", ADMIN_EMAIL="test@example.org", FRONTEND_URL="https://example.org",
                   SMK_PROTECT_EXISTING_ACCOUNTS="true", SMK_MAIL_MODE="preview",
                   PATH=os.environ["PATH"], PYTHON_DOTENV_DISABLED="1")
        for name in ("DB_NAME", "DB_NAME_ORG"):
            self.addCleanup(client.drop_database, env[name])
        for name in ("ADMIN_PASSWORD", "FOUNDER_PASSWORD", "JWT_SECRET", "JWT_SECRET_ORG"):
            env[name] = secrets.token_urlsafe(36)
        env["SMK_MFA_KEY"] = Fernet.generate_key().decode()
        # Avoid sharing any of the application's process-global Motor clients with other tests.
        result = subprocess.run([sys.executable, "-c", EXERCISE], cwd=Path(__file__).resolve().parents[1],
                                env=env, timeout=180, capture_output=True, text=True)
        logs = "\n".join(line for line in result.stderr.splitlines()
                         if any(version in line for version in ("SMK26", "SMK27", "SMK28", "SMK29", "SMK210", "SMK211",
                                                               "SMK212", "SMK213", "SMK214", "SMK215", "SMK216",
                                                               "SMK217")))
        for hidden in ("FOUNDER_EMAIL", "ADMIN_PASSWORD", "FOUNDER_PASSWORD", "JWT_SECRET", "JWT_SECRET_ORG",
                       "SMK_MFA_KEY", "MONGO_URL"):
            self.assertTrue(env[hidden] not in logs, "Unexpected credential in diagnostic output")
        self.assertEqual(result.returncode, 0, logs)
        self.assertIn("SMK29 dialogue=ok variants=3 revisions=ok consent=ok extended=6 levels=program write=none", logs)
        self.assertIn("security=both-portals isolation=ok studio=ok mail=preview", logs)
        self.assertIn("layout=sample-only contract-write=none archive=verified drive=disabled folders=ok", logs)
        self.assertIn("portals=ok roles=ok", logs)
        self.assertIn("design=5-rooms-70m2 variants=2 pdf=ok dxf=mm kit=ok write=none", logs)
        self.assertIn("studio=4 area=29.95 walls=7000x5000 units=mm polygons=4 audit=ok pdf=ok write=none", logs)
        for mode in ("standard", "balanced"):
            self.assertIn(f"SMK214 mode={mode} excess=verified trials=2 variants=3+3 route=direct write=none", logs)
            for brief in ("T2", "T3"):
                self.assertIn(f"SMK215 mode={mode} brief={brief} variants=3 zone=800x800 overlap=0 "
                              "route=direct dxf=mm write=none", logs)
                self.assertIn(f"SMK216 mode={mode} brief={brief} variants=3 distinct=3 mirrors=0 write=none", logs)
                self.assertIn(f"SMK217 mode={mode} brief={brief} variants=3 networks=3 write=none", logs)
            for seats in (4, 6):
                self.assertIn(f"SMK213 mode={mode} seats={seats} variants=3 route=direct dxf=mm pdf=A3 write=none", logs)
        for marker in ("SMK212 furniture=verified", "SMK212 compact=verified",
                       "SMK212 benchmark=verified audit=15 additional=20 clauses=30 write=none",
                       "SMK211 bedroom=clear", "SMK211 edit=3 lock=ok cad=verified",
                       "SMK211 bim=verified storeys=2", "SMK211 bim=verified storeys=3"):
            self.assertIn(marker, logs)
        self.assertIn("SMK28 revisions=ok lock=ok window=ok lounge=+2m2 original=intact layout=A3", logs)
        for phrase in ("SMK210 revision=ok kitchen=south office=ok", "SMK210 storeys=2 align=ok",
                       "SMK210 storeys=3 align=ok", "SMK210 dxf=imported partition=100mm reimport=ok"):
            self.assertIn(phrase, logs)
        self.assertIn("SMK28 impossible=blocked missing=blocked write=none", logs)
        for area, count in [(30, 4), (76, 8), (100, 9), (32.7, 4), (80.5, 8)]:
            self.assertIn(f"SMK28 brief={area}m2 rooms={count} analysis=ok feasibility=ok geometry=ok "
                          "dxf=mm pdf=A3 write=none png=ok", logs)
        self.assertIn("readiness=ok", logs)
        self.assertIn("apartment=9-rooms-100m2 constraints=4 analysis=ok write=none", logs)
        if client.admin.command("hello").get("setName"):
            self.assertIn("snapshot=verified", logs)
        self.assertEqual(client[env["DB_NAME_ORG"]].contracts.count_documents({}), 0)
        self.assertEqual(client[env["DB_NAME_ORG"]].contract_templates.count_documents({}), 0)
        self.assertEqual(client[env["DB_NAME_ORG"]].site_approvals.count_documents({}), 0)
        for collection in ("drive_tokens", "drive_transfers", "contract_writers", "archicad_reports", "design_studies"):
            self.assertEqual(client[env["DB_NAME_ORG"]][collection].count_documents({}), 0)
        for name in ("DB_NAME", "DB_NAME_ORG"):
            self.assertEqual(client[env[name]].auth_sessions.count_documents({}), 0)
            self.assertEqual(client[env[name]].mfa_enrollments.count_documents({}), 0)


EXERCISE = """
import asyncio, os
from uuid import uuid4
import server, preview_check
from db import client
async def main():
    await server.startup()
    org = client[os.environ["DB_NAME_ORG"]]
    owner = await org.users.find_one({}, {"id":1})
    os.environ["SMK_KHAOULA_USER_ID"] = owner["id"]
    pid = str(uuid4())
    await org.projects.insert_one({"id":pid,"owner_id":owner["id"],"name":"Villa Atlas — Recette Khaoula",
                                   "reference":"SMK-REC-E17E73",
                                   "status":"en_cours","updated_at":"2026-12-23"})
    header = dict(reference="SMK-REC-E17E73", project="Villa Atlas", title="Fiction", date="2026-12-23",
                  time="", location="", lead="", notes="", decisions="", actions=[])
    site = dict(final=True, revision=2, saved_at="2026-12-23T10:00:00", header=header, phase="Essai",
                author="Test", participants="Test", summary="", prior={}, points=[], next_date="")
    await org.meetings.insert_one(dict(owner_id=owner["id"], id=str(uuid4()), project_id=pid, site=site,
                                       type="visite_chantier", title="Fiction", date="2026-12-23"))
    await client[os.environ["DB_NAME"]].projects.insert_one({"nom":"Fiction"})
    try:
        await preview_check.verify(server.app)
    except ValueError as exc:
        if str(exc) != "Online backups require replica snapshots" or (await client.admin.command("hello")).get("setName"):
            raise
    client.close()
asyncio.run(main())
"""
