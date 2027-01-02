"""Only in-memory test records, including the repeated hour in Casablanca."""
from datetime import datetime, timezone
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, AsyncMock

from mongomock_motor import AsyncMongoMockClient
import agenda


class Clock(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = AsyncMongoMockClient().studio
        self.row = dict(id="sample", owner_id="studio", title="Visite test")

    async def test_daily_boundaries_are_in_casablanca_even_for_utc_workers(self):
        await self.db.tasks.insert_one(dict(self.row, due_date="2026-01-02"))
        now = datetime(2026, 1, 1, 23, 30, tzinfo=timezone.utc)
        event, = await agenda.events(self.db, "studio", now)
        self.assertTrue(event["pending"])

    async def test_reminder_in_second_0230_not_fired_during_first_0245(self):
        await self.db.tasks.insert_one(dict(self.row, reminder_at="2026-02-15T02:30:00+00:00"))
        first = datetime(2026, 2, 15, 2, 45, tzinfo=agenda.ZONE)
        event, = await agenda.events(self.db, "studio", first)
        self.assertFalse(event["pending"])
        event, = await agenda.events(self.db, "studio", first.replace(fold=1))
        self.assertTrue(event["pending"])

    async def test_delegated_alert_stays_due_after_clocks_go_back(self):
        row = dict(self.row, reminder_at="2026-02-15T02:30:00+01:00", assigned_at="2026-02-10T12:00:00+01:00")
        now = datetime(2026, 2, 15, 2, 10, fold=1, tzinfo=agenda.ZONE)
        with patch.object(agenda.task_assignments, "received", AsyncMock(return_value=[row])):
            event, = [e for e in await agenda.events(self.db, "team", now) if e["kind"] == "reminder"]
        self.assertTrue(event["pending"])
        self.assertTrue(event["delegated"])

    async def test_rescheduling_into_repeated_hour_gets_an_independent_acknowledgement(self):
        await self.db.tasks.insert_one(dict(self.row, reminder_at="2026-02-15T02:30:00+01:00"))
        now = datetime(2026, 2, 15, 4, tzinfo=agenda.ZONE)
        first, = await agenda.events(self.db, "studio", now)
        await self.db.read_alerts.insert_one({"owner_id":"studio","_id":first["key"]})
        await self.db.tasks.update_one({}, {"$set":{"reminder_at":"2026-02-15T02:30:00+00:00"}})
        second, = await agenda.events(self.db, "studio", now)
        self.assertNotEqual(first["key"],second["key"])
        self.assertTrue(second["pending"])
        await self.db.read_alerts.insert_one({"owner_id":"studio","_id":second["key"]})
        again, = await agenda.events(self.db, "studio", now)
        self.assertFalse(again["pending"])
