"""Regression checks on the public visit/document routes, including owner isolation."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
import unittest
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient
from PIL import Image

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org


def photo(target):
    image = BytesIO()
    Image.new("RGB", (60, 90), "red").save(image, "JPEG")
    return {"target": target, "image": base64.b64encode(image.getvalue()).decode()}


class SiteV23(unittest.TestCase):
    def setUp(self):
        self.db = AsyncMongoMockClient().site
        ctx = patch.object(org, "db", self.db)
        ctx.start()
        self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        self.user = {"id": "test", "name": "Architecte fictive"}
        app.dependency_overrides[org.get_current_user] = lambda: self.user
        self.c = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.c.close)
        self.pid = self.c.post("projects", json={"name": "Fictif"}).json()["id"]
        self.register = "projects/" + self.pid + "/site-reserves"

    def visit(self, date):
        data = {"title": "PV de test", "type": "visite_chantier", "date": date, "project_id": self.pid}
        mid = self.c.post("meetings", json=data).json()["id"]
        path = "meetings/" + mid + "/site"
        row = self.c.get(path).json()
        body = dict(revision=row["revision"], participants="Studio", phase="Test", follow=row["follow"],
                    checks={key: {"result": "ok"} for key in row["checks"]})
        return path, body

    def save(self, path, body, status=200):
        r = self.c.put(path, json=body)
        self.assertEqual(r.status_code, status, r.text[:260])
        return r.json()

    def test_compact_save_keeps_photos_and_detects_stale_pdf(self):
        path, draft = self.visit("2026-05-01")
        key = uuid4().hex
        draft.update(save_id=key, photos=[photo("plans")])
        draft["checks"]["plans"]["note"] = "Version B"
        first = self.save(path + "?compact=true", draft)
        self.assertTrue(first["photos"][0]["image"])
        record = self.c.get(path).json()
        self.assertEqual(record["save_id"], key)
        self.assertEqual(record["revision"], 1)
        self.save(path, draft, 409)
        self.save(path, dict(draft, revision=1, save_id="incorrect"), 422)
        item = dict(first["photos"][0], image="", caption="Plan")
        draft.update(photos=[item], revision=1, save_id=uuid4().hex)
        second = self.save(path + "?compact=true", draft)
        self.assertEqual(second["photos"][0], item)
        self.assertEqual(self.c.get(path + "/pdf?revision=1").status_code, 409)
        self.assertEqual(self.c.get(path + "/pdf?revision=2").status_code, 200)
        draft.update(revision=2, finalize=True)
        locked = self.save(path + "?compact=true", draft)
        self.assertTrue(locked["final"])
        self.assertEqual(locked["photos"][0]["image"], "")
        saved = self.c.get(path).json()
        self.assertEqual(saved["photos"][0]["image"], first["photos"][0]["image"])
        self.assertTrue(b"/Subtype /Image" in self.c.get(path + "/pdf?revision=3").content)
        self.save(path, dict(draft, finalize=False, revision=3), 409)
        self.assertEqual(self.c.get(path).json(), saved)

    def test_draft_pdf_waits_for_review_after_parallel_closure(self):
        path, first = self.visit("2026-05-01")
        first["checks"]["finish"].update(result="issue", note="Plinthe", assignee="Entreprise", due="2026-05-07")
        self.save(path, dict(first, finalize=True))
        later, draft = self.visit("2026-05-09")
        ref, = draft["follow"]
        draft["follow"][ref].update(note="Photographie de la reprise")
        draft["photos"] = [photo(ref)]
        saved = self.save(later, draft)
        middle, review = self.visit("2026-05-07")
        review["follow"][ref].update(note="Correction constatée", closed=True)
        self.save(middle, dict(review, finalize=True))
        fresh = self.c.get(later).json()
        self.assertTrue(fresh["prior"][ref]["closed_elsewhere"])
        self.assertEqual(self.c.get(later + "/pdf?revision=1").status_code, 409)
        self.assertEqual(self.c.get(later + "/pdf").status_code, 409)
        self.assertEqual(self.c.get(later).json(), fresh)
        updated = self.save(later, dict(draft, follow=fresh["follow"], revision=1,
                                        photos=[dict(saved["photos"][0], image="")]))
        self.assertEqual(updated["photos"], saved["photos"])
        self.assertEqual(self.c.get(later + "/pdf?revision=2").status_code, 200)
        self.assertEqual(self.c.get(path + "/pdf?revision=1").status_code, 200)

    def test_draft_pdf_rechecks_header_but_final_stays_immutable(self):
        path, body = self.visit("2026-05-01")
        self.save(path, body)
        self.assertEqual(self.c.put(path[:-5], json={"title": "Nouvel intitulé"}).status_code, 200)
        self.assertEqual(self.c.get(path + "/pdf?revision=1").status_code, 409)
        self.save(path, dict(body, revision=1, finalize=True))
        with patch("site_visits.previous", side_effect=AssertionError("No live lookups after lock")):
            self.assertEqual(self.c.get(path + "/pdf?revision=2").status_code, 200)

    def test_two_editors_cannot_overwrite_the_same_revision(self):
        path, body = self.visit("2026-05-01")
        def write(summary):
            return self.c.put(path, json=dict(body, summary=summary, save_id=uuid4().hex))
        with ThreadPoolExecutor(max_workers=2) as workers:
            replies = list(workers.map(write, ("Une", "Deux")))
        self.assertEqual(sorted(r.status_code for r in replies), [200, 409])
        winner, = [r.json() for r in replies if r.status_code == 200]
        self.assertEqual(winner, self.c.get(path).json())

    def test_register_reconstructs_reviews_without_reopening_or_exposing_photos(self):
        path, first = self.visit("2026-05-01")
        first["checks"]["finish"].update(result="issue", note="Plinthe", assignee="Entreprise", due="2026-05-07")
        first["photos"] = [photo("finish")]
        saved = self.save(path, first)
        self.assertEqual(self.c.get(self.register).json(), [])
        initial = self.save(path, dict(first, revision=saved["revision"], finalize=True))
        second, review = self.visit("2026-05-04")
        ref, = review["follow"]
        review["follow"][ref].update(note="Reprise en cours")
        self.save(second, dict(review, finalize=True))
        third, closure = self.visit("2026-05-07")
        self.assertEqual(self.c.get(third).json()["prior"][ref]["last_review"]["note"], "Reprise en cours")
        closure["follow"][ref].update(note="Correction constatée", closed=True)
        closure["photos"] = [photo(ref)]
        self.save(third, closure)
        self.assertFalse(self.c.get(self.register).json()[0]["closed"])
        self.save(third, dict(closure, revision=1, finalize=True))
        data = self.c.get(self.register)
        self.assertNotIn('"image"', data.text)
        self.assertNotIn("owner_id", data.text)
        issue, = data.json()
        self.assertEqual((issue["assignee"], issue["due"], issue["closed"]), ("Entreprise", "2026-05-07", True))
        self.assertEqual([item["status"] for item in issue["events"]], ["opened", "reviewed", "closed"])
        self.assertEqual([item["photo_count"] for item in issue["events"]], [1, 0, 1])
        self.assertEqual([item["visit_id"] for item in issue["events"]],
                         [p.split("/")[1] for p in (path, second, third)])
        self.assertEqual(self.c.get(path).json(), initial)
        fourth, fresh = self.visit("2026-05-09")
        self.assertEqual(fresh["follow"], {})
        fresh["checks"]["finish"] = first["checks"]["finish"].copy()
        fresh["checks"]["finish"].update(due="2026-05-19", note="Nouvelle réserve")
        self.save(fourth, dict(fresh, finalize=True))
        current = self.c.get(self.register).json()
        self.assertEqual([i["closed"] for i in current], [True, False])
        self.assertNotEqual(current[0]["id"], current[1]["id"])
        self.user["id"] = "other"
        self.assertEqual(self.c.get(self.register).status_code, 404)

    def test_pln_header_exact_offset_size_and_private_links(self):
        doc = self.c.post("documents", json={"title": "Plan", "project_id": self.pid, "awaiting_file": True}).json()
        path = "documents/" + doc["id"]
        def attach(payload):
            return self.c.put(path + "/file", headers={"X-File-Name": quote("Étage.PLN")}, content=payload)
        for raw in (b"%PDF-1.7", b"ROF FDB ", b" ROF FDB \x00", b"AC1032", b"PK\x03\x04test"):
            self.assertEqual(attach(raw).status_code, 422)
        self.assertEqual(attach(b"ROF FDB " + bytes(12000000)).status_code, 413)
        self.assertEqual(asyncio.run(self.db.document_files.count_documents({})), 0)
        raw = b"ROF FDB " + bytes(2048)
        result = attach(raw)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.c.get(path + "/file").content, raw)
        self.assertEqual(self.c.get("documents").json()[0]["folder"], "aps")
        for link in ("http://insecure.test", "javascript:alert(1)", "https://user:secret@studio.test/a",
                     "https://", "https://[bad", "https://studio.test:123456", "https://studio.test/a\nb"):
            self.assertEqual(self.c.post("documents", json={"title": "Plan", "external_link": link}).status_code, 422)
            self.assertEqual(self.c.put(path, json={"external_link": link}).status_code, 422)
        link = "https://studio.example.org/plans/prive?version=2"
        linked = self.c.post("documents", json={"title": "Maquette", "external_link": link, "project_id": self.pid})
        self.assertEqual(linked.json()["external_link"], link)
        self.assertFalse(linked.json()["awaiting_file"])
        self.assertEqual(asyncio.run(self.db.document_files.count_documents({})), 1)
        self.user["id"] = "other"
        self.assertEqual(self.c.get("documents").json(), [])


@unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL not set")
class ConcurrentVisit(unittest.IsolatedAsyncioTestCase):
    async def test_one_writer_per_revision_and_projected_register_on_mongodb(self):
        from motor.motor_asyncio import AsyncIOMotorClient
        import site_visits

        client = AsyncIOMotorClient(os.environ["SMK_TEST_MONGO_URL"], serverSelectionTimeoutMS=5000)
        self.addCleanup(client.close)
        db = client["smk_visit_test_" + uuid4().hex]
        self.addAsyncCleanup(client.drop_database, db.name)
        await db.projects.insert_one({"id": "sample", "owner_id": "owner", "name": "Essai"})
        row = {"id": "first", "owner_id": "owner", "project_id": "sample", "type": "visite_chantier",
               "date": "2026-05-01", "title": "Inspection", "updated_at": "start"}
        await db.meetings.insert_one(row)
        checks = {key: {"result": "ok"} for _, key, _, _ in site_visits.POINTS}
        checks["plans"].update(result="issue", assignee="Équipe", due="2026-05-02", note="Repère")
        user = {"id": "owner", "name": "Studio"}

        async def write(row, revision, final=False):
            body = site_visits.Report(revision=revision, finalize=final, checks=checks, photos=[photo("plans")],
                                      phase="Test", participants="Studio", save_id=uuid4().hex)
            return await site_visits.save(db, row, body, user)

        replies = await asyncio.gather(*(write(row, 0) for _ in range(6)), return_exceptions=True)
        self.assertEqual(sum(isinstance(value, dict) for value in replies), 1)
        self.assertEqual(sum(getattr(value, "status_code", None) == 409 for value in replies), 5)
        row = await db.meetings.find_one({"id": "first"})
        await write(row, 1, final=True)
        with self.assertRaises(org.HTTPException) as stale:
            await write(row, 1)
        self.assertEqual(stale.exception.status_code, 409)
        issue, = await site_visits.register(db, "sample", "owner")
        self.assertEqual(issue["events"][0]["photo_count"], 1)
        self.assertEqual(issue["events"][0]["revision"], 2)
        self.assertNotIn("image", str(issue))
