"""Private project catalogue, ZIP and opt-in copies. No connections to Google."""
from hashlib import sha256
from io import BytesIO
import os
from pathlib import PurePosixPath, PureWindowsPath
import re
import secrets
import unittest
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from docx import Document
from fastapi import FastAPI
import httpx
from mongomock_motor import AsyncMongoMockClient
from motor.motor_asyncio import AsyncIOMotorClient
from reportlab.pdfgen.canvas import Canvas

if __package__:
    from . import test_drive_files as google_fixture
else:
    import test_drive_files as google_fixture

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import drive_transfers
    import org_routes as org
    import project_files as filing
    import studio_security


URL = os.getenv("SMK_TEST_MONGO_URL", "")
BASE = "projects/p/drive/"
SCOPE = {"owner_id": "u", "project_id": "p"}


class ProjectFiles(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if re.fullmatch(r"mongodb://(?:127\.0\.0\.1|localhost)(?::[0-9]+)?/?(?:[?]replicaSet=[a-zA-Z0-9_-]+)?", URL):
            client = AsyncIOMotorClient(URL, directConnection=True, serverSelectionTimeoutMS=4000)
        else:
            client = AsyncMongoMockClient()
        self.addCleanup(client.close)
        self.db = client["smk_export_test_" + uuid4().hex]

        async def cleanup():
            await client.drop_database(self.db.name)

        self.addAsyncCleanup(cleanup)
        app = FastAPI()
        app.include_router(org.org_router)
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver/api/org/")
        self.addAsyncCleanup(self.api.aclose)
        self.google = google_fixture.DriveFiles()
        self.google.addCleanup = self.addCleanup
        await self.google.asyncSetUp()
        for name in ("drive_tokens", "drive_folders", "drive_jobs"):
            await self.db[name].insert_many(await self.google.db[name].find().to_list(None))
        self.google.job["fid"] = "document"
        self.google.content = b"AC1027 synthetic plan"
        secret = secrets.token_urlsafe(42)
        for ctx in (patch.object(org, "db", self.db), patch.object(org, "JWT_SECRET_ORG", secret)):
            ctx.start()
            self.addCleanup(ctx.stop)
        await drive_transfers.indexes(self.db)
        await self.db.projects.insert_many([dict(self.google.project, name="Projet fictif"),
                                            dict(id="q", owner_id="u", name="Autre projet"),
                                            dict(id="r", owner_id="other", name="Privé")])
        self.auth = {}
        for row in (self.google.user, dict(id="other", email="team@example.org", role="collaborator"),
                    dict(id="read", email="readonly@example.org", role="viewer")):
            await self.db.users.insert_one(dict(row, name="Test"))
            token = await studio_security.issue(self.db, row["id"], "org", secret)
            self.auth[row["id"]] = {"Authorization": "Bearer " + token}

    async def call(self, method, path, status=200, *, who="u", **kwargs):
        response = await self.api.request(method, path, headers={**self.auth.get(who, {}), **kwargs.pop("headers", {})},
                                          **kwargs)
        self.assertEqual(response.status_code, status, response.content[:160])
        if response.headers.get("content-type") == "application/zip":
            self.assertEqual(int(response.headers["content-length"]), len(response.content))
            self.assertIn("no-store", response.headers["cache-control"])
            self.assertIn("attachment", response.headers["content-disposition"])
            return ZipFile(BytesIO(response.content))
        for forbidden in ('"fid"', '"session"', "secret-token", "fake-refresh", "secret-location",
                          "upload_id=", "googleapis.com", "Bearer ", "gAAAAA"):
            self.assertNotIn(forbidden, response.text)
        return response.json()

    async def inventory(self):
        return await self.call("GET", BASE + "files")

    async def archive(self, keys, status=200):
        return await self.call("POST", BASE + "archive", status, json={"keys": keys})

    async def document(self, ref="plan", name="Plan.dwg", content=None, **fields):
        raw = self.google.content if content is None else content
        blob = uuid4().hex
        data = {**SCOPE, "id": ref, "category": "dwg", "title": ref, "status": "brouillon", **fields}
        data["attachment"] = dict(name=name, size=len(raw), blob_id=blob, sha256=sha256(raw).hexdigest())
        await self.db.documents.insert_one(data)
        await self.db.document_files.insert_one(dict(_id=blob, owner_id=data["owner_id"], id=ref, content=raw))
        return blob

    async def visit(self, final):
        response = await self.call("POST", "meetings", json=dict(type="visite_chantier", title="Essai",
                                                                   project_id="p", date="2026-12-01"))
        key = response["id"]
        path = "meetings/" + key + "/site"
        snapshot = await self.call("GET", path)
        for check in snapshot["checks"].values():
            check["result"] = "ok"
        body = dict(revision=snapshot["revision"], checks=snapshot["checks"], follow=snapshot["follow"],
                    participants="Équipe fictive", phase="Finitions", finalize=final)
        saved = await self.call("PUT", path, json=body)
        self.assertEqual(saved["final"], final)
        return key

    async def test_scope_selected_archive_and_legacy_names(self):
        legacy = "C:\\..\\../dossier:plan.dwg"
        await self.document("a", legacy, b"AC1027-A")
        await self.document("b", legacy, b"AC1027-B")
        await self.document("excluded")
        await self.document("archived", status="archive")
        await self.document("finance", category="facture")
        await self.document("pending", awaiting_file=True)
        await self.document("foreign-project", project_id="q")
        await self.document("foreign-owner", owner_id="other")
        await self.db.documents.insert_one(dict(**SCOPE, id="link", external_link="https://external.example.org"))
        with patch.dict(os.environ, SMK_DRIVE_CLIENT_ID=""):
            rows = await self.inventory()
            self.assertEqual(rows["state"], "disabled")
            by_title = {r["title"]: r for r in rows["items"]}
            self.assertEqual(set(by_title), {"a", "b", "excluded"})
            keys = [by_title[t]["id"] for t in ("a", "b", "a")]
            with await self.archive(keys) as zipped:
                self.assertIsNone(zipped.testzip())
                self.assertEqual(len(set(zipped.namelist())), 2)
                self.assertEqual(len(zipped.namelist()), 2)
                self.assertEqual({zipped.read(k) for k in zipped.namelist()}, {b"AC1027-A", b"AC1027-B"})
                for name in zipped.namelist():
                    self.assertTrue(name.startswith(filing.PATHS["dwg"]))
                    self.assertFalse(PurePosixPath(name).is_absolute())
                    self.assertFalse(PureWindowsPath(name).drive)
                    self.assertNotIn("..", PurePosixPath(name).parts)
                    self.assertNotIn("\\", name)
                    self.assertNotIn(":", name)
        self.assertEqual(self.google.calls, [])

    async def test_contract_versions_word_and_pdf_are_preserved(self):
        expected = {}
        for version in (1, 2):
            word, pdf = BytesIO(), BytesIO()
            doc = Document()
            doc.add_paragraph(f"Essai V{version}")
            doc.save(word)
            page = Canvas(pdf, invariant=1)
            page.drawString(10, 10, f"Essai V{version}")
            page.save()
            await self.db.contracts.insert_one(dict(**SCOPE, version=version, docx=word.getvalue(), pdf=pdf.getvalue()))
            for ext, buf in (("docx", word), ("pdf", pdf)):
                expected[f"SMK-Contrat-V{version}.{ext}"] = buf.getvalue()
        await self.db.contracts.insert_many([dict(owner_id="other", project_id="p", version=4),
                                             dict(owner_id="u", project_id="q", version=3)])
        rows = (await self.inventory())["items"]
        self.assertCountEqual([r["name"] for r in rows], expected.keys())
        self.assertEqual(len({r["id"] for r in rows}), 4)
        with await self.archive([r["id"] for r in rows]) as zipped:
            self.assertEqual(len(zipped.namelist()), 4)
            for row in rows:
                self.assertEqual(row["kind"], "contract")
                self.assertEqual(row["path"], filing.PATHS["original"])
                self.assertEqual(zipped.read(filing.zip_name(row)), expected[row["name"]])
        self.assertEqual(self.google.calls, [])

    async def test_only_final_minutes_are_exported_reproducibly(self):
        await self.visit(False)
        self.assertEqual((await self.inventory())["items"], [])
        final_id = await self.visit(True)
        before = await self.db.meetings.find_one({"id": final_id})
        row, = (await self.inventory())["items"]
        self.assertEqual(row["kind"], "pv")
        self.assertIn(final_id[:8], row["name"])
        self.assertEqual(row["path"], filing.PATHS["reports"])
        with await self.archive([row["id"]]) as first, await self.archive([row["id"]]) as second:
            blob = first.read(filing.zip_name(row))
            self.assertTrue(blob.startswith(b"%PDF"))
            self.assertEqual(blob, second.read(filing.zip_name(row)))
        self.assertEqual(await self.db.meetings.find_one({"id": final_id}), before)

    async def test_wrong_keys_invalid_size_and_changed_files_fail_closed(self):
        await self.document("keep")
        missing = await self.document("gone")
        by_name = {r["title"]: r["id"] for r in (await self.inventory())["items"]}
        keep, gone = by_name["keep"], by_name["gone"]
        for keys in ([], ["../bad"], [keep]*501):
            await self.archive(keys, 422)
        await self.archive([keep, "a"*64], 409)
        with patch.object(filing, "MAX_ARCHIVE", 2):
            await self.archive([keep], 413)
        await self.db.document_files.update_one({"_id": missing}, {"$set": {"content": b"damaged"}})
        await self.archive([keep, gone], 409)
        await self.db.document_files.delete_one({"_id": missing})
        await self.archive([gone], 409)
        await self.call("POST", BASE + "files/" + gone, 409)
        await self.db.documents.update_one({"id": "keep"}, {"$set": {"status": "archive"}})
        await self.archive([keep], 409)
        await self.call("POST", BASE + "files/" + keep, 409)
        self.assertEqual(self.google.calls, [])

    async def test_direction_and_project_scope_required_for_every_action(self):
        await self.document()
        row, = (await self.inventory())["items"]
        body = {"keys": [row["id"]]}
        for method, suffix, data in (("GET", "files", None), ("POST", "files/" + row["id"], None),
                                     ("POST", "archive", body), ("PUT", "automatic", {"enabled": True})):
            await self.call(method, BASE + suffix, 401, who="missing", json=data)
            await self.call(method, BASE + suffix, 404, who="other", json=data)
            await self.call(method, BASE.replace("/p/", "/r/") + suffix, 403, who="other", json=data)
        await self.call("PUT", BASE + "automatic", 403, who="read", json={"enabled": True})
        await self.call("POST", BASE.replace("/p/", "/q/") + "archive", 409, json=body)
        self.assertEqual(await self.db.drive_preferences.count_documents({}), 0)
        self.assertEqual(self.google.calls, [])

    async def test_copy_lost_reply_retry_and_duplicate(self):
        await self.document()
        item, = (await self.inventory())["items"]
        path = BASE + "files/" + item["id"]
        self.google.lost = True
        await self.call("POST", path, 502)
        self.assertEqual((await self.inventory())["items"][0]["status"], "retry")
        result = await self.call("POST", path)
        self.assertTrue(result["complete"])
        self.assertEqual(result["url"], self.google.url.split("?")[0])
        self.assertEqual(result, await self.call("POST", path))
        self.assertEqual(self.google.posts, 1)
        self.assertEqual(await self.db.drive_transfers.count_documents({"kind": "copy"}), 1)
        self.assertEqual((await self.inventory())["items"][0]["status"], "copied")
        with await self.archive([item["id"]]) as backup:
            self.assertEqual(backup.read(filing.zip_name(item)), self.google.content)

    async def test_automatic_copy_disabled_by_default_then_scoped_to_new_attachments(self):
        await self.document("old")
        self.assertFalse((await self.inventory())["automatic"])
        await filing.after_save(self.db, self.google.user, "p", "document", "old")
        self.assertFalse(self.google.calls)
        await self.call("PUT", BASE + "automatic", 422, json={"enabled": "true"})
        await self.call("PUT", BASE.replace("/p/", "/q/") + "automatic", 409, json={"enabled": True})
        await self.call("PUT", BASE + "automatic", json={"enabled": True})
        self.assertTrue((await self.inventory())["automatic"])
        self.assertFalse(self.google.calls)

        async def attach(title):
            doc = await self.call("POST", "documents", json=dict(project_id="p", title=title, category="dwg",
                                                                folder="aps", awaiting_file=True))
            await self.call("PUT", "documents/" + doc["id"] + "/file",
                            headers={"X-File-Name": "Plan.dwg"}, content=self.google.content)

        await attach("nouveau")
        statuses = {r["title"]: r["status"] for r in (await self.inventory())["items"]}
        self.assertEqual(statuses, {"old": "local", "nouveau": "copied"})
        calls = list(self.google.calls)
        with patch.dict(os.environ, SMK_DRIVE_EMAIL="changed@example.org"):
            await filing.after_save(self.db, self.google.user, "p", "document", "old")
        await self.db.users.update_one({"id": "u"}, {"$set": {"disabled": True}})
        await filing.after_save(self.db, self.google.user, "p", "document", "old")
        await self.db.users.update_one({"id": "u"}, {"$set": {"disabled": False}})
        await self.call("PUT", BASE + "automatic", json={"enabled": False})
        await attach("après retrait")
        self.assertFalse((await self.inventory())["automatic"])
        self.assertEqual(self.google.calls, calls)

    async def test_archive_spools_larger_file_and_rejects_refiled_selection(self):
        content = b"AC1027" + b"f" * (2 * 1024 * 1024)
        await self.document(content=content)
        row, = (await self.inventory())["items"]
        with await self.archive([row["id"]]) as zipped:
            self.assertEqual(zipped.read(filing.zip_name(row)), content)
        await self.db.documents.update_one({"id": "plan"}, {"$set": {"folder": "execution"}})
        await self.archive([row["id"]], 409)
        moved, = (await self.inventory())["items"]
        self.assertNotEqual(moved["id"], row["id"])
        self.assertEqual(moved["path"], filing.PATHS["execution"])
        self.assertFalse(self.google.calls)

    async def test_failed_background_transfer_keeps_attachment_for_manual_retry(self):
        await self.call("PUT", BASE + "automatic", json={"enabled": True})
        doc = await self.call("POST", "documents", json=dict(title="Essai", category="dwg", project_id="p",
                                                            awaiting_file=True))
        self.google.lost = True
        path = "documents/" + doc["id"] + "/file"
        with self.assertLogs("smk.filing", level="WARNING") as logs:
            await self.call("PUT", path, headers={"X-File-Name": "Plan.dwg"}, content=self.google.content)
        self.assertNotIn("secret-", "".join(logs.output))
        saved = await self.api.get(path, headers=self.auth["u"])
        self.assertEqual(saved.content, self.google.content)
        item, = (await self.inventory())["items"]
        self.assertEqual(item["status"], "retry")
        self.assertTrue((await self.call("POST", BASE + "files/" + item["id"]))["complete"])
        self.assertEqual(self.google.posts, 1)
