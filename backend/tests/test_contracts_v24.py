"""Real Word/PDF conversion, no production accounts and no studio clauses."""
import asyncio
import base64
from io import BytesIO
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from docx import Document
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org
import contracts


def template(text):
    doc = Document()
    section = doc.sections[0]
    section.header.paragraphs[0].text = "{{projet}}"
    doc.add_paragraph(text)
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "{{honoraires}}"
    raw = BytesIO()
    doc.save(raw)
    return raw.getvalue()


def accept(review, raw):
    return dict(confirmed=True, version=review["version"], ticket=review["ticket"],
                docx=review["docx"], pdf=review["pdf"], source=base64.b64encode(raw).decode())


class ContractsV24(unittest.TestCase):
    def setUp(self):
        self.db = AsyncMongoMockClient().studio
        self.user = {"id": "fictional-owner", "email": "fiction@example.org"}
        for ctx in (patch.object(org, "db", self.db), patch.dict(os.environ, FOUNDER_EMAIL=self.user["email"])):
            ctx.start()
            self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        app.dependency_overrides[org.get_current_user] = lambda: self.user
        self.c = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.c.close)
        self.project = "projects/" + self.c.post("projects", json=dict(
            name="Villa Essai", client_name="A & B", fees_mad="0")).json()["id"]
        self.path = self.project + "/contracts"

    def inspect(self, raw=b""):
        r = self.c.post(self.path + "/preview", content=raw)
        self.assertEqual(r.status_code, 200, r.text[:200])
        self.assertIn("no-store", r.headers["cache-control"])
        self.assertNotIn("owner_id", r.text)
        return r.json()

    def save(self, body, expected=200):
        r = self.c.post(self.path + "/confirm", json=body)
        self.assertEqual(r.status_code, expected, r.text[:200])
        self.assertNotIn("owner_id", r.text)
        return r.json()

    def test_diagnose_without_writing_or_converting(self):
        review = self.inspect(template("{{client}} {{adresse_client}} {{mauvais}} {{incomplet"))
        self.assertFalse(review["ready"])
        self.assertEqual(review["unknown"], ["mauvais"])
        self.assertEqual(review["missing_values"], ["adresse_client"])
        self.assertIn("titre_foncier", review["unused"])
        self.assertEqual(review["malformed"], 1)
        self.assertNotIn("ticket", review)
        self.assertNotIn("pdf", review)
        self.assertEqual(self.c.post(self.path + "/preview", content=b"invalid").status_code, 422)
        self.assertEqual(self.c.post(self.path + "/preview", content=bytes(5_000_001)).status_code, 413)
        self.assertFalse(self.c.get(self.path).json()["template"])
        self.assertFalse(self.c.get(self.path).json()["versions"])

    def test_exact_bytes_explicit_confirmation_and_unchanged_history(self):
        raw = template("{{client}}")
        v = self.inspect(raw)
        self.assertEqual(v["values"]["honoraires"], "0.00")
        word = Document(BytesIO(base64.b64decode(v["docx"])))
        self.assertEqual(word.sections[0].header.paragraphs[0].text, "Villa Essai")
        self.assertEqual(word.paragraphs[0].text, "A & B")
        self.assertTrue(base64.b64decode(v["pdf"]).startswith(b"%PDF"))
        body = accept(v, raw)
        self.save(dict(body, confirmed=False), 422)
        self.save(dict(body, confirmed="true"), 422)
        self.save(dict(body, ticket="bogus"), 422)
        self.save(dict(body, version=2), 409)
        for k in ("docx", "pdf", "source"):
            self.save(dict(body, **{k: "YWJj"}), 409)
        self.assertFalse(self.c.get(self.path).json()["template"])
        self.assertEqual(self.c.get(self.path).json()["versions"], [])
        self.assertEqual(self.save(body)["version"], 1)
        self.save(body, 409)
        self.assertEqual(self.c.post(self.path + "/1/signed").status_code, 200)
        self.assertTrue(self.inspect(template("AUTRE {{client}}"))["replacing"])
        second = self.inspect()
        self.assertEqual(second["version"], 2)
        self.assertEqual(Document(BytesIO(base64.b64decode(second["docx"]))).paragraphs[0].text, "A & B")
        self.save(accept(second, b""))
        for fmt in ("docx", "pdf"):
            self.assertEqual(self.c.get(self.path + "/1/" + fmt).content, base64.b64decode(v[fmt]))
        reply = self.c.get(self.path)
        self.assertNotIn("fictional-owner", reply.text)
        self.assertEqual(reply.json()["versions"][1]["events"][0]["state"], "signed")

    @patch.object(contracts, "pdf", return_value=b"%PDF fake test")
    def test_receipt_distinguishes_previews_and_is_owner_scoped(self, _convert):
        raw = template("{{client}}")
        first, second = self.inspect(raw), self.inspect(raw)
        self.assertEqual(first["version"], second["version"])
        self.assertEqual(self.c.get(self.path).json()["versions"], [])
        self.save(accept(first, raw))
        self.save(accept(second, raw), 409)
        result = self.c.get(self.path)
        saved, = result.json()["versions"]
        self.assertTrue(first.get("receipt"))
        self.assertNotEqual(first["receipt"], second["receipt"])
        self.assertEqual(saved["receipt"], first["receipt"])
        self.assertNotIn(first["ticket"], result.text)
        self.assertNotIn(first["docx"], result.text)
        self.assertIn("no-store", result.headers.get("cache-control", ""))
        self.user["email"] = "other@example.org"
        self.assertEqual(self.c.get(self.path).status_code, 403)

    def test_stale_project_changed_template_and_access(self):
        raw = template("{{client}}")
        body = accept(self.inspect(raw), raw)
        self.assertEqual(self.c.put(self.project, json={"client_name": "Nouveau"}).status_code, 200)
        self.save(body, 409)
        body = accept(self.inspect(raw), raw)
        asyncio.run(self.db.contract_templates.insert_one({"_id": self.user["id"], "data": template("Autre")}))
        self.save(body, 409)
        self.assertEqual(self.c.get(self.path).json()["versions"], [])
        self.user["email"] = "other@example.org"
        self.save(body, 403)
        self.assertEqual(self.c.post(self.path + "/preview", content=raw).status_code, 403)


@unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL not set")
class ConcurrentConfirmation(unittest.IsolatedAsyncioTestCase):
    async def test_only_one_confirmation_wins_in_mongo(self):
        from motor.motor_asyncio import AsyncIOMotorClient
        client = AsyncIOMotorClient(os.environ["SMK_TEST_MONGO_URL"], serverSelectionTimeoutMS=5000)
        self.addCleanup(client.close)
        db = client["smk_contract_" + uuid4().hex]

        async def cleanup():
            await client.drop_database(db.name)

        self.addAsyncCleanup(cleanup)
        user = {"id": "owner", "email": "test@example.org"}
        project = dict(id="p", owner_id=user["id"], name="Test", client_name="A", fees_mad="100")
        await db.projects.insert_one(project.copy())
        with patch.dict(os.environ, FOUNDER_EMAIL=user["email"]):
            raw = template("{{client}}")
            v = await contracts.preview(db, project, user, raw, "test")
            body = json.dumps(accept(v, raw)).encode()
            self.assertEqual(await db.contracts.count_documents({}), 0)
            self.assertEqual(await db.contract_templates.count_documents({}), 0)
            if "setName" in await db.command("hello"):
                # Force the second write to fail and verify rollback of the first.
                from pymongo.errors import WriteError
                await db.create_collection("contract_templates", validator={"deliberately_missing": True})
                with self.assertRaises(WriteError):
                    await contracts.confirm(db, project, user, body, "test")
                self.assertEqual(await db.contracts.count_documents({}), 0)
                self.assertEqual(await db.contract_writers.count_documents({}), 0)
                await db.command("collMod", "contract_templates", validator={})
            calls = [contracts.confirm(db, project, user, body, "test") for _ in range(6)]
            result = await asyncio.gather(*calls, return_exceptions=True)
            self.assertEqual(sum(isinstance(r, dict) for r in result), 1, result)
            self.assertEqual(sum(isinstance(r, HTTPException) and r.status_code == 409 for r in result), 5)
            self.assertEqual(await db.contracts.count_documents({}), 1)
            self.assertEqual(await db.contract_writers.count_documents({}), 0)
            self.assertEqual((await db.contract_templates.find_one({}))["data"], raw)
