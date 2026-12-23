import asyncio
from datetime import datetime
import os
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from mongomock_motor import AsyncMongoMockClient
import agenda
import reminders


class Daily(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        env = patch.dict(os.environ, FOUNDER_EMAIL="owner@example.org", ADMIN_EMAIL="owner@example.org",
                         DB_NAME="finance", DB_NAME_ORG="studio", SMK_MAIL_TIME="08:00",
                         SMK_MAIL_RECIPIENTS="team@example.org", SMK_MAIL_FROM="sender@example.org",
                         FRONTEND_URL="https://studio.example.org", SMK_SMTP_HOST="localhost",
                         SMK_SMTP_LOGIN="test", SMK_SMTP_PASSWORD="not-used")
        env.start()
        self.addCleanup(env.stop)
        client = AsyncMongoMockClient()
        self.db, self.fin = client.studio, client.finance
        self.now = datetime(2026, 12, 23, 9, 0, tzinfo=agenda.ZONE)
        self.owner = dict(id="owner", email="owner@example.org")
        self.team = dict(id="team", email="team@example.org", role="collaborator")
        await self.db.users.insert_many([self.owner.copy(), self.team.copy()])
        await self.db.tasks.insert_one(dict(id="t", title="Confidentiel", project_id="p",
                                            owner_id="owner", assigned_user_id="team", responsible_id="team",
                                            assigned_at=self.now.isoformat(), due_date="2026-12-23"))
        await self.db.projects.insert_one(dict(id="p", name="Villa", owner_id="owner", mission_user_id="team",
                                               mission_assigned_at=self.now.isoformat(), target_date="2026-12-25"))

    async def calendar(self, user):
        return await agenda.events(self.db, user["id"], self.now, user=user, finance=self.fin)

    async def test_delegation_separate_read_revoke(self):
        rows = await self.calendar(self.team)
        self.assertCountEqual([e["kind"] for e in rows], ["assignment", "assigned_due", "mission", "delivery"])
        self.assertTrue(all(e["delegated"] and not e["project_id"] for e in rows))
        self.assertEqual(sum(e["pending"] for e in rows), 3)
        await self.db.read_alerts.insert_one({"_id": next(e["key"] for e in rows if e["kind"]=="assignment"),
                                              "owner_id": "team"})
        self.assertEqual(sum(e["pending"] for e in await self.calendar(self.team)), 2)
        await self.db.tasks.update_one({}, {"$set": {"assigned_user_id": None}})
        self.assertEqual(len(await self.calendar(self.team)), 2)
        await self.db.users.update_one({"id": "team"}, {"$set": {"disabled": True}})
        self.assertEqual(await self.calendar(self.team), [])

    async def test_invoice_balance_is_private_and_disappears_when_settled(self):
        invoice = await self.fin.factures.insert_one(dict(numero="FA-1", date_echeance="2026-12-22",
                                                          montant_ht=100.05, tva_pct=20))
        await self.fin.paiements.insert_one(dict(facture_id=str(invoice.inserted_id), montant=20.06))
        rows = [e for e in await self.calendar(self.owner) if e["kind"] == "invoice"]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["pending"])
        self.assertEqual(rows[0]["balance"], "100.00")
        self.assertFalse(any(e["kind"] == "invoice" for e in await self.calendar(self.team)))
        with patch.dict(os.environ, ADMIN_EMAIL="", SMK_LINK_STUDIO_ACCOUNTS="false"):
            self.assertFalse(any(e["kind"] == "invoice" for e in await self.calendar(self.owner)))
        await self.fin.paiements.insert_one(dict(facture_id=str(invoice.inserted_id), montant=100))
        self.assertFalse(any(e["kind"] == "invoice" for e in await self.calendar(self.owner)))

    async def test_concurrent_schedulers_send_one_digest_without_client_data(self):
        outbox = []
        self.assertEqual(await reminders.dispatch(self.db, self.fin, self.now), {"due":3})
        async def dispatch():
            return await reminders.dispatch(self.db, self.fin, self.now, deliver=True, sender=outbox.append)
        await asyncio.gather(dispatch(), dispatch())
        await dispatch()
        self.assertEqual(len(outbox), 1)
        self.assertEqual(str(outbox[0]["To"]), "team@example.org")
        body = outbox[0].get_content()
        self.assertIn("https://studio.example.org/org/planning", body)
        self.assertNotIn("Confidentiel", body)
        self.assertNotIn("Villa", body)

    async def test_no_authorisation_or_failed_delivery_does_not_acknowledge(self):
        def unavailable(_):
            raise OSError
        with patch.dict(os.environ, SMK_MAIL_RECIPIENTS=""):
            with self.assertRaises(ValueError):
                await reminders.dispatch(self.db, self.fin, self.now, deliver=True, sender=unavailable)
        result = await reminders.dispatch(self.db, self.fin, self.now, deliver=True, sender=unavailable)
        self.assertEqual(result.get("failed"), 1)
        self.assertEqual(await self.db.mail_sent.count_documents({}), 0)
        self.assertEqual(await self.db.mail_leases.count_documents({}), 0)
        await self.db.users.update_one({"id":"team"}, {"$set":{"disabled":True}})
        self.assertEqual(await reminders.dispatch(self.db, self.fin, self.now), {"skipped":1})

    async def test_role_change_during_lookup_suppresses_mail(self):
        outbox = []
        for change in ({"$unset": {"role": ""}}, {"$set": {"role": "unknown"}}, {"$set": {"role": "viewer"}},
                       {"$set": {"disabled": True}}):
            with self.subTest(change=change):
                await self.db.users.update_one({"id": "team"}, {"$set": {"role": "collaborator", "disabled": False}})

                async def changed_account(*args, **kwargs):
                    rows = await agenda.events(*args, **kwargs)
                    await self.db.users.update_one({"id": "team"}, change)
                    return rows

                with patch.object(reminders, "events", changed_account):
                    report = await reminders.dispatch(self.db, self.fin, self.now, deliver=True, sender=outbox.append)
                self.assertEqual(report.get("skipped"), 1)
                self.assertGreater(report.get("due", 0), 0)
                self.assertEqual(outbox, [])
                self.assertEqual(await self.db.mail_sent.count_documents({}), 0)
                self.assertEqual(await self.db.mail_leases.count_documents({}), 0)
