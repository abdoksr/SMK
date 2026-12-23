"""Regression tests for partial updates, locked minutes and single conversions (fictitious data only)."""
import asyncio
import os
import unittest
import uuid
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org

# Optional disposable real MongoDB (never production), e.g. SMK_TEST_MONGO_URL=mongodb://localhost:27017
REAL_MONGO = os.environ.get("SMK_TEST_MONGO_URL")
if REAL_MONGO and not REAL_MONGO.startswith(("mongodb://localhost", "mongodb://127.0.0.1")):
    REAL_MONGO = None
OWNER = "owner-fictif"


def build_app():
    app = FastAPI()
    app.include_router(org.org_router)
    app.dependency_overrides[org.get_current_user] = lambda: {"id": OWNER, "name": "Studio Fictif"}
    return app


class Scenario:
    """Runs a coroutine scenario against a throwaway database with an async HTTP client."""

    def __init__(self, database):
        self.db = database

    async def __aenter__(self):
        self.patch = patch.object(org, "db", self.db)
        self.patch.start()
        await org.conversion_indexes(self.db)
        transport = httpx.ASGITransport(app=build_app())
        self.c = httpx.AsyncClient(transport=transport, base_url="http://testserver/api/org/")
        self.pid = (await self.c.post("projects", json={"name": "Projet fictif Atlas"})).json()["id"]
        return self

    async def __aexit__(self, *exc):
        await self.c.aclose()
        self.patch.stop()

    async def visit(self, day="2026-03-02"):
        r = await self.c.post("meetings", json=dict(type="visite_chantier", title="Visite fictive", date=day, project_id=self.pid))
        return r.json()["id"]

    async def lock(self, mid):
        path = f"meetings/{mid}/site"
        data = (await self.c.get(path)).json()
        for check in data["checks"].values():
            check["result"] = "ok"
        r = await self.c.put(path, json=dict(revision=data["revision"], checks=data["checks"], follow=data["follow"],
                                             participants="Architecte, entreprise", phase="Gros œuvre", finalize=True))
        assert r.status_code == 200, r.text


def run(coro_factory, database=None):
    async def go():
        async with Scenario(database or AsyncMongoMockClient()[f"org_{uuid.uuid4().hex}"]) as s:
            await coro_factory(s)
    asyncio.run(go())


class PartialUpdates(unittest.TestCase):
    def test_contact_pipeline_keeps_type(self):
        async def case(s):
            cid = (await s.c.post("contacts", json={"name": "Client fictif", "type": "client", "status": "nouveau"})).json()["id"]
            r = await s.c.put(f"contacts/{cid}", json={"status": "en_discussion"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["type"], "client")
            self.assertEqual(r.json()["status"], "en_discussion")
            self.assertEqual(r.json()["name"], "Client fictif")
        run(case)

    def test_visit_notes_keep_type_date_project(self):
        async def case(s):
            mid = await s.visit()
            r = await s.c.put(f"meetings/{mid}", json={"notes": "Ferraillage vérifié"})
            self.assertEqual(r.status_code, 200, r.text)
            m = r.json()
            self.assertEqual((m["type"], m["date"], m["project_id"], m["notes"]),
                             ("visite_chantier", "2026-03-02", s.pid, "Ferraillage vérifié"))
        run(case)

    def test_meeting_partial_keeps_other_text(self):
        async def case(s):
            mid = (await s.c.post("meetings", json={"title": "Réunion fictive", "type": "reunion_bet", "agenda": "Ordre du jour"})).json()["id"]
            m = (await s.c.put(f"meetings/{mid}", json={"notes": "Compte rendu"})).json()
            self.assertEqual((m["type"], m["agenda"], m["notes"]), ("reunion_bet", "Ordre du jour", "Compte rendu"))
        run(case)

    def test_pin_note_keeps_category(self):
        async def case(s):
            nid = (await s.c.post("notes", json={"content": "Idée fictive", "category": "chantier"})).json()["id"]
            n = (await s.c.put(f"notes/{nid}", json={"pinned": True})).json()
            self.assertEqual((n["category"], n["pinned"], n["content"]), ("chantier", True, "Idée fictive"))
            n = (await s.c.put(f"notes/{nid}", json={"content": "Idée modifiée"})).json()
            self.assertEqual((n["category"], n["pinned"]), ("chantier", True))
        run(case)

    def test_document_partial_keeps_category_status(self):
        async def case(s):
            did = (await s.c.post("documents", json={"title": "Plan fictif", "category": "permis", "status": "valide"})).json()["id"]
            d = (await s.c.put(f"documents/{did}", json={"comment": "RAS"})).json()
            self.assertEqual((d["category"], d["status"], d["comment"]), ("permis", "valide", "RAS"))
        run(case)


class LockedMinutes(unittest.TestCase):
    def test_validated_pv_refuses_changes(self):
        async def case(s):
            mid = await s.visit()
            other = await s.visit("2026-03-09")
            await s.c.put(f"meetings/{mid}", json={"actions": [{"text": "Reprendre l'enduit"}]})
            await s.lock(mid)
            for body in ({"notes": "x"}, {"title": "y"}, {"date": "2026-04-01"}, {"actions": []}):
                self.assertEqual((await s.c.put(f"meetings/{mid}", json=body)).status_code, 409)
            self.assertEqual((await s.c.post(f"meetings/{mid}/actions/0/convert-to-task")).status_code, 409)
            self.assertEqual((await s.c.delete(f"meetings/{mid}")).status_code, 409)
            self.assertEqual((await s.c.put(f"meetings/{mid}/site", json={"revision": 1, "checks": {}})).status_code, 409)
            m = (await s.c.get(f"meetings/{mid}")).json()
            self.assertTrue(m["site"]["final"])
            self.assertIsNone(m.get("notes"))
            self.assertEqual(m["site"]["revision"], 1)
            # Other visits of the same project stay editable.
            self.assertEqual((await s.c.put(f"meetings/{other}", json={"notes": "Libre"})).status_code, 200)
        run(case)

    def test_unlocked_visit_cannot_move(self):
        async def case(s):
            mid = await s.visit()
            self.assertEqual((await s.c.put(f"meetings/{mid}", json={"date": "2026-05-01"})).status_code, 409)
            self.assertEqual((await s.c.put(f"meetings/{mid}", json={"type": "reunion_client"})).status_code, 409)
        run(case)


class SingleConversion(unittest.TestCase):
    async def meeting(self, s):
        mid = (await s.c.post("meetings", json={"title": "Réunion fictive", "project_id": s.pid,
                                               "decisions_text": "Valider la teinte"})).json()["id"]
        await s.c.put(f"meetings/{mid}", json={"actions": [{"text": "Envoyer le DCE"}]})
        return mid

    def test_action_to_task_repeat_and_parallel(self):
        async def case(s):
            mid = await self.meeting(s)
            url = f"meetings/{mid}/actions/0/convert-to-task"
            results = await asyncio.gather(*[s.c.post(url) for _ in range(5)])
            ids = {r.json()["task_id"] for r in results}
            self.assertEqual(len(ids), 1)
            again = (await s.c.post(url)).json()
            self.assertTrue(again["already_converted"])
            self.assertEqual(await s.db.tasks.count_documents({"title": "Envoyer le DCE"}), 1)
            # A stale client action list must not erase the recorded link.
            await s.c.put(f"meetings/{mid}", json={"actions": [{"text": "Envoyer le DCE", "converted_to_task_id": None}, {"text": "Nouvelle"}]})
            m = (await s.c.get(f"meetings/{mid}")).json()
            self.assertEqual(m["actions"][0]["converted_to_task_id"], ids.pop())
            await s.c.post(url)
            self.assertEqual(await s.db.tasks.count_documents({"title": "Envoyer le DCE"}), 1)
        run(case)

    def test_meeting_to_decision_once(self):
        async def case(s):
            mid = await self.meeting(s)
            results = await asyncio.gather(*[s.c.post(f"meetings/{mid}/convert-decision") for _ in range(4)])
            self.assertEqual(len({r.json()["id"] for r in results}), 1)
            self.assertEqual(await s.db.decisions.count_documents({"meeting_id": mid}), 1)
        run(case)

    def test_note_conversions_once(self):
        async def case(s):
            nid = (await s.c.post("notes", json={"content": "Prévoir un sondage", "category": "chantier"})).json()["id"]
            for kind, coll, key in (("task", "tasks", "task_id"), ("decision", "decisions", "decision_id")):
                results = await asyncio.gather(*[s.c.post(f"notes/{nid}/convert-to-{kind}") for _ in range(4)])
                self.assertEqual(len({r.json()[key] for r in results}), 1)
                self.assertEqual(await s.db[coll].count_documents({"description": "Prévoir un sondage"}), 1)
        run(case)

    def test_race_past_precheck_hits_unique_index(self):
        async def case(s):
            real = s.db.tasks

            class Slow:
                def __getattr__(self, name):
                    return getattr(real, name)

                async def find_one(self, *a, **k):
                    found = await real.find_one(*a, **k)
                    await asyncio.sleep(0.01)
                    return found
            docs = [{"id": org.new_id(), "owner_id": OWNER, "title": "Course"} for _ in range(3)]
            out = await asyncio.gather(*[org.convert_once(Slow(), OWNER + ":race", d) for d in docs])
            self.assertEqual(len({doc["id"] for doc, _ in out}), 1)
            self.assertEqual(sorted(again for _, again in out), [False, True, True])
            self.assertEqual(await real.count_documents({"source_key": OWNER + ":race"}), 1)
        run(case)

    def test_legacy_tasks_without_key_untouched(self):
        async def case(s):
            await s.db.tasks.insert_many([{"id": f"old-{i}", "owner_id": OWNER, "title": "Historique"} for i in range(3)])
            await org.conversion_indexes(s.db)
            self.assertEqual(await s.db.tasks.count_documents({"title": "Historique"}), 3)
        run(case)


@unittest.skipUnless(REAL_MONGO, "SMK_TEST_MONGO_URL non défini : base MongoDB jetable requise")
class RealMongoConcurrency(unittest.TestCase):
    def test_parallel_conversions_on_disposable_db(self):
        from motor.motor_asyncio import AsyncIOMotorClient
        name = f"smk_test_{uuid.uuid4().hex}"

        async def go():
            client = AsyncIOMotorClient(REAL_MONGO)
            try:
                async with Scenario(client[name]) as s:
                    mid = (await s.c.post("meetings", json={"title": "Réunion fictive", "decisions_text": "Teinte"})).json()["id"]
                    await s.c.put(f"meetings/{mid}", json={"actions": [{"text": "Relancer"}]})
                    nid = (await s.c.post("notes", json={"content": "Sondage"})).json()["id"]
                    urls = [f"meetings/{mid}/actions/0/convert-to-task", f"meetings/{mid}/convert-decision",
                            f"notes/{nid}/convert-to-task", f"notes/{nid}/convert-to-decision"]
                    await asyncio.gather(*[s.c.post(u) for u in urls for _ in range(6)])
                    self.assertEqual(await s.db.tasks.count_documents({"source_key": {"$exists": True}}), 2)
                    self.assertEqual(await s.db.decisions.count_documents({"source_key": {"$exists": True}}), 2)
            finally:
                await client.drop_database(name)
                client.close()
        asyncio.run(go())


if __name__ == "__main__":
    unittest.main()
