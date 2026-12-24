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
                                env=env, timeout=60, capture_output=True, text=True)
        logs = "\n".join(line for line in result.stderr.splitlines() if "SMK26" in line or "SMK27" in line)
        for hidden in ("FOUNDER_EMAIL", "ADMIN_PASSWORD", "FOUNDER_PASSWORD", "JWT_SECRET", "JWT_SECRET_ORG",
                       "SMK_MFA_KEY", "MONGO_URL"):
            self.assertTrue(env[hidden] not in logs, "Unexpected credential in diagnostic output")
        self.assertEqual(result.returncode, 0, logs)
        self.assertIn("security=both-portals isolation=ok studio=ok mail=preview", logs)
        self.assertIn("layout=sample-only contract-write=none archive=verified drive=disabled folders=ok", logs)
        self.assertIn("portals=ok roles=ok", logs)
        self.assertIn("design=5-rooms-70m2 variants=2 pdf=ok dxf=mm kit=ok write=none", logs)
        self.assertIn("studio=4 area=29.95 walls=7000x5000 units=mm polygons=4 audit=ok pdf=ok write=none", logs)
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
