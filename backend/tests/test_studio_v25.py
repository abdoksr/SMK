"""Offline validation, with no connection to a real mailbox or Google account."""
import base64
from datetime import datetime
from io import BytesIO
import json
import os
import unittest
from unittest.mock import patch

from docx import Document
from fastapi import HTTPException
import httpx
from mongomock_motor import AsyncMongoMockClient

import layout_review
import reminders
import studio_jobs
with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import studio_ops

PREVIEW = dict(RENDER_EXTERNAL_HOSTNAME="smk-preprod-backend.onrender.com",
               DB_NAME="smk_preprod_finance", DB_NAME_ORG="smk_preprod_organisation",
               SMK_AUTOMATION="preview", SMK_MAIL_MODE="preview")
MAIL = dict(SMK_MAIL_FROM="mail@example.org", SMK_MAIL_TRANSPORT="gmail", FRONTEND_URL="https://example.org",
            SMK_GMAIL_CLIENT_ID="fixture", SMK_GMAIL_CLIENT_SECRET="fixture",
            SMK_GMAIL_REFRESH_TOKEN="fixture", SMK_MAIL_RECIPIENTS="director@example.org")


class Studio(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncMongoMockClient()
        self.db, self.fin = client.org, client.fin
        self.user = dict(email="director@example.org", id="d", role="direction")
        env = patch.dict(os.environ, **PREVIEW, **MAIL, FOUNDER_EMAIL=self.user["email"], ADMIN_EMAIL=self.user["email"])
        env.start()
        self.addCleanup(env.stop)
        await self.db.users.insert_one(self.user.copy())
        self.now = datetime(2026, 12, 24, 10, 30, tzinfo=reminders.ZONE)
        day = "2026-12-24"
        await self.db.projects.insert_one(dict(owner_id="d", id="p", target_date=day, name="Private"))
        await self.db.tasks.insert_one(dict(owner_id="d", id="t", title="Private", due_date=day))
        await self.db.meetings.insert_many([
            dict(owner_id="d", id="m", type="visite_chantier", title="Private", date=day),
            dict(owner_id="d", id="m2", type="visite_chantier", title="Private", date=day,
                 site={"final": True, "checks": {"a": {"result": "issue", "note": "Private", "due": day}}}),
        ])
        await self.fin.factures.insert_one(dict(numero="Private", date_echeance=day, montant_ht=100, tva_pct=20))

    async def test_mail_five_groups_no_delivery_or_acknowledgement(self):
        with patch.object(studio_jobs.archive_cycle, "daily", return_value=dict(status="verified", count=7, bytes=42)) as cycle:
            await studio_jobs.tick(self.db, self.fin, self.now)
            cycle.assert_called_once_with("2026-12-24")
            await self.db["smk_vault.days"].insert_one(dict(_id="2026-12-24", status="verified"))
            await studio_jobs.tick(self.db, self.fin, self.now)
            self.assertEqual(cycle.call_count, 1)
        job = await self.db.smk_jobs.find_one({"_id": "preview"})
        self.assertEqual(job["counts"], dict(task=1, delivery=1, visit=1, issue=1, invoice=1))
        self.assertNotIn("Private", str(job))
        self.assertNotIn("@", str(job))
        for name in ("read_alerts", "mail_sent", "mail_leases"):
            self.assertEqual(await self.db[name].count_documents({}), 0)
        outbox = []
        with self.assertRaises(ValueError):
            await reminders.dispatch(self.db, self.fin, self.now, deliver=True, sender=outbox.append)
        self.assertFalse(outbox)

    async def test_strict_staging_automation_and_delivery_guards(self):
        self.assertTrue(studio_jobs.enabled())
        for field in PREVIEW:
            with patch.dict(os.environ, {field: "different"}):
                self.assertFalse(studio_jobs.enabled())
        for field, value in PREVIEW.items():
            with patch.dict(os.environ, {field: value}, clear=True):
                self.assertTrue(reminders.locked())
        with patch.dict(os.environ, RENDER_EXTERNAL_HOSTNAME="other"):
            with patch.object(studio_jobs.archive_cycle, "daily") as cycle:
                await studio_jobs.tick(self.db, self.fin, self.now)
                cycle.assert_not_called()
                self.assertIsNone(await self.db.smk_jobs.find_one())

    async def test_dashboard_respects_identity_and_least_data(self):
        for role in ("viewer", "collaborator"):
            with self.assertRaises(HTTPException):
                studio_ops.director(dict(self.user, role=role))
        with self.assertRaises(HTTPException):
            studio_ops.director(dict(self.user, email="different@example.org"))
        with patch.object(studio_ops.org, "db", self.db), patch.object(studio_ops.org, "finance_db", self.fin):
            await self.db["smk_vault.days"].insert_one(dict(
                _id="2026-12-21", status="verified", lease="Private", verified_at="2026-12-21T00:00:00+00:00"))
            state = await studio_ops.status(self.user)
            self.assertEqual(state["backup"]["last"], "2026-12-21T00:00:00+00:00")
            self.assertEqual(state["drive"], "disabled")
            self.assertNotIn("Private", str(state))
            self.assertNotIn("@", str(state))
            self.assertNotIn("fixture", str(state))

    async def test_workspace_transport_offline(self):
        msg = reminders.message(self.user["email"], [{"kind": "task", "title": "Private"}])
        requests = []
        def handle(request):
            requests.append(request)
            if len(requests) == 1:
                self.assertEqual(request.url.host, "oauth2.googleapis.com")
                return httpx.Response(200, json={"access_token": "temporary"})
            self.assertEqual(request.url.host, "gmail.googleapis.com")
            self.assertEqual(request.headers["Authorization"], "Bearer temporary")
            self.assertNotIn(b"Private", base64.urlsafe_b64decode(json.loads(request.content)["raw"]))
            return httpx.Response(200, json={"id": "ok"})
        with patch.dict(os.environ, MAIL, clear=True), httpx.Client(transport=httpx.MockTransport(handle)) as client:
            self.assertTrue(reminders.configured())
            reminders._gmail(msg, client)
        self.assertEqual(len(requests), 2)
        with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"scope": "other"}))) as client:
            with self.assertRaises(OSError):
                reminders._gmail(msg, client)
        with self.assertRaises(ValueError):
            reminders.send(msg)


class Layout(unittest.TestCase):
    def test_selected_word_with_missing_fields(self):
        doc, buf = Document(), BytesIO()
        doc.add_paragraph("{{client}} / {{erreur}}")
        doc.save(buf)
        result = layout_review.render(buf.getvalue())
        self.assertFalse(result["sample"])
        self.assertFalse(result["ready"])
        self.assertEqual(result["unknown"], ["erreur"])
        self.assertNotIn("ticket", result)
        self.assertNotIn("pdf", result)

    def test_sample_and_external_layout_no_confirmation(self):
        for raw in (b"", layout_review.sample()):
            result = layout_review.render(raw)
            self.assertEqual(result["sample"], not raw)
            self.assertEqual(set(result["used"]), set(layout_review.LABELS))
            self.assertNotIn("ticket", result)
            doc = Document(BytesIO(base64.b64decode(result["docx"])))
            self.assertIn(layout_review.BANNER, doc.paragraphs[0].text)
            self.assertEqual([row.cells[1].text for row in doc.tables[0].rows],
                             ["[" + k + "]" for k in layout_review.LABELS])
            self.assertTrue(base64.b64decode(result["pdf"]).startswith(b"%PDF-"))
