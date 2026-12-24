"""Private, read-only diagnostics for the cabinet. All fixtures are local."""
from datetime import datetime
from io import BytesIO
import os
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from cryptography.fernet import Fernet
from docx import Document
from fastapi import FastAPI
import httpx
from mongomock_motor import AsyncMongoMockClient

import contracts
import reminders
with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import studio_readiness as checks


class Readiness(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncMongoMockClient()
        self.db, self.finance = client.org, client.fin
        self.owner = {"id": "owner", "email": "owner@example.org", "role": "direction"}
        self.now = datetime(2026, 12, 24, 9, 0, tzinfo=reminders.ZONE)
        settings = {
            "FOUNDER_EMAIL": self.owner["email"], "ADMIN_EMAIL": self.owner["email"],
            "DB_NAME": "test_fin", "DB_NAME_ORG": "test_org", "FRONTEND_URL": "https://studio.example.org",
            "SMK_MFA_KEY": Fernet.generate_key().decode(), "SMK_KHAOULA_USER_ID": "owner",
            "SMK_MAIL_MODE": "preview", "FOUNDER_PASSWORD": "fixture",
        }
        for ctx in (patch.dict(os.environ, settings, clear=True), patch.object(checks.org, "db", self.db),
                    patch.object(checks.org, "finance_db", self.finance)):
            ctx.start()
            self.addCleanup(ctx.stop)
        await self.db.users.insert_one(self.owner.copy())
        app = FastAPI()
        app.include_router(checks.router)
        app.dependency_overrides[checks.org.get_current_user] = lambda: self.owner
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/api/org/")
        self.addAsyncCleanup(self.api.aclose)

    async def test_director_only_no_side_effects(self):
        before = set(await self.db.list_collection_names())
        for role in ("viewer", "collaborator"):
            self.owner["role"] = role
            for path in ("studio/readiness", "studio/word-tags.docx"):
                self.assertEqual((await self.api.get(path)).status_code, 403)
        self.owner["role"] = "direction"
        with patch.object(reminders, "send", side_effect=AssertionError), patch.object(checks.drive_sync, "private_http", side_effect=AssertionError):
            response = (await self.api.get("studio/readiness")).raise_for_status()
        state = response.json()
        self.assertEqual(state["word"], dict(saved=False, tags=10))
        self.assertEqual(state["site"], dict(reviewer=True, approved=0, total=11))
        self.assertFalse(state["drive"]["linked"])
        self.assertTrue(state["security"]["available"])
        self.assertFalse(state["mail"]["delivery"])
        self.assertEqual(state["mail"]["mode"], "preview")
        self.assertEqual(before, set(await self.db.list_collection_names()))
        self.assertEqual((await self.api.post("studio/readiness")).status_code, 405)
        self.assertNotIn("@", response.text)
        self.assertNotIn("fixture", response.text)

    async def test_word_aid_not_an_official_template(self):
        response = (await self.api.get("studio/word-tags.docx")).raise_for_status()
        self.assertIn("no-store", response.headers["cache-control"])
        guide = Document(BytesIO(response.content))
        self.assertIn("SANS VALEUR CONTRACTUELLE", guide.paragraphs[0].text)
        self.assertEqual(len(guide.tables[0].rows), len(contracts.FIELDS))
        rendered, report = contracts.analyse(response.content, dict.fromkeys(contracts.FIELDS.values(), "ok"))
        self.assertIsNone(rendered)
        self.assertFalse(report["ready"])
        self.assertEqual(report["unknown"], ["nom_du_champ"])
        self.assertEqual(set(report["used"]), set(contracts.FIELDS))
        self.assertFalse(await self.db.contract_templates.find_one())

    async def test_only_linked_issuer_and_own_security_flags(self):
        await self.finance.settings.insert_one(dict(_id="studio_emetteur", adresse="Private", ice="Private"))
        await self.db.users.update_one({"id": "owner"}, {"$set": {"mfa_secret": "Private", "password_recovery": ["Private"]}})
        state = await checks.readiness(self.owner)
        self.assertEqual(state["security"], dict(available=True, mfa=True, recovery=True))
        self.assertTrue(all(state["finance"].values()))
        self.assertNotIn("Private", str(state))
        with patch.dict(os.environ, ADMIN_EMAIL="other@example.org"):
            with patch.object(checks.billing, "issuer", side_effect=AssertionError):
                self.assertEqual((await checks.readiness(self.owner))["finance"], {"linked": False})

    async def test_oauth_alignment_without_contacting_google(self):
        key = Fernet.generate_key().decode()
        os.environ.update(SMK_DRIVE_APP_URL="https://studio.example.org", SMK_DRIVE_CLIENT_ID="fixture",
                          SMK_DRIVE_CLIENT_SECRET="Private", SMK_DRIVE_KEY=key, SMK_DRIVE_EMAIL=self.owner["email"],
                          RENDER_EXTERNAL_HOSTNAME="api.example.org",
                          SMK_DRIVE_REDIRECT_URI="https://api.example.org/api/org/drive/callback")
        await self.db.drive_tokens.insert_one(dict(_id="owner", token="Private", email=self.owner["email"]))
        result = await checks.drive_checks(self.db, self.owner)
        self.assertTrue(result["linked"])
        self.assertNotIn("Private", str(result))
        self.assertNotIn(key, str(result))
        for changes in (dict(SMK_DRIVE_KEY=os.environ["SMK_MFA_KEY"]), dict(SMK_DRIVE_KEY="bad"),
                        dict(SMK_DRIVE_EMAIL="another@example.org"), dict(SMK_DRIVE_CLIENT_SECRET=" "),
                        dict(SMK_DRIVE_APP_URL="http://studio.example.org"),
                        dict(SMK_DRIVE_REDIRECT_URI="https://other.example.org/api/org/drive/callback")):
            with patch.dict(os.environ, changes):
                self.assertFalse((await checks.drive_checks(self.db, self.owner))["linked"])

    async def test_digest_uses_real_schedule_and_suppression_without_identity(self):
        os.environ.update(SMK_MAIL_FROM="sender@example.org", SMK_MAIL_RECIPIENTS=self.owner["email"])
        await self.db.tasks.insert_one(dict(owner_id="owner", id="t", due_date="2026-12-24", title="Private"))
        async def preview():
            return await checks.mail_preview(self.db, self.finance, self.owner, self.now)
        with patch.dict(os.environ, SMK_MAIL_TIME="10:00"):
            self.assertEqual((await preview())["body"], "")
        with patch.dict(os.environ, SMK_MAIL_TIME="wrong"):
            self.assertFalse((await preview())["checks"]["hour"])
        state = await preview()
        self.assertEqual(state["counts"], {"task": 1})
        self.assertNotIn("@", str(state))
        self.assertNotIn("Private", str(state))
        rows = await reminders.pending(self.db, self.finance, self.owner, self.now, scheduled=True)
        actual = reminders.message(self.owner["email"], rows)
        self.assertEqual(actual.get_content().replace(os.environ["FRONTEND_URL"], ""), state["body"])
        self.assertEqual(actual["Subject"], state["subject"])
        self.assertIsNone(await self.db.mail_sent.find_one())
        self.assertIsNone(await self.db.mail_leases.find_one())
        await self.db.mail_sent.insert_one({"_id": rows[0]["key"]})
        self.assertEqual((await preview())["counts"], {})
