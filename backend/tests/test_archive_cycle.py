"""Daily encrypted staging vault on a disposable MongoDB replica set."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from gridfs import GridFSBucket
import mongomock
from pymongo import MongoClient

import archive_cycle as vault
import backup


class ArchivePolicy(unittest.TestCase):
    def test_no_operational_state_in_either_portal(self):
        client = mongomock.MongoClient()
        sources = {"finance": client.fin, "org": client.org}
        for db in sources.values():
            for name in ("smk_vault", "smk_vault.days", "smk_vault.files", "smk_vault.chunks", "smk_vault.any",
                         "mfa_enrollments", "smk_jobs", "smk_notifications", "auth_sessions"):
                db[name].insert_one({"private": "exclude"})
            db.users.insert_one({"password_hash": "hashed", "mfa_secret": "sealed"})
        rows = list(backup.records(sources))
        self.assertEqual([r["name"] for r in rows if r["kind"] == "collection"], ["users", "users"])
        self.assertNotIn("exclude", str(rows))
        self.assertIn("sealed", str(rows))
        self.assertIn("hashed", str(rows))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "limit.smkbackup"
            with self.assertRaises(backup.ArchiveTooLarge):
                backup.save(sources, path, Fernet.generate_key(), max_bytes=200)
            self.assertFalse(list(Path(folder).iterdir()))

    def test_day_and_key_guards(self):
        for day in ("20260201", "2026-02-30", "2026-1-1", "../bad", None):
            with self.assertRaises(ValueError):
                vault.daily(day)
        same = Fernet.generate_key().decode()
        with patch.dict(os.environ, SMK_BACKUP_KEY=same, SMK_MFA_KEY=same):
            with self.assertRaises(ValueError):
                vault._key()
        self.assertEqual(vault.LIMIT, 48 * 1024 * 1024)


@unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL needed")
class VaultReplica(unittest.TestCase):
    def setUp(self):
        client = MongoClient(os.environ["SMK_TEST_MONGO_URL"], serverSelectionTimeoutMS=5000)
        self.addCleanup(client.close)
        if not client.admin.command("hello").get("setName"):
            self.skipTest("Snapshot tests require a replica set")
        self.assertTrue(shutil.which(os.getenv("MONGOD", "mongod")))
        prefix = "smk_vault_test_" + uuid4().hex
        self.fin, self.org = client[prefix + "_fin"], client[prefix + "_org"]
        for db in (self.fin, self.org):
            self.addCleanup(client.drop_database, db.name)
            db.users.insert_one({"password_hash": "fictitious", "mfa_secret": "sealed"})
            db.smk_jobs.insert_one({"internal": True})
            db.smk_notifications.insert_one({"internal": True})
            db.mfa_enrollments.insert_one({"internal": True})
        self.fin.factures.create_index("numero", unique=True)
        self.fin.factures.insert_one({"numero": "FA-TEST"})
        self.org.meetings.insert_one({"site": {"final": True, "pdf": b"synthetic" * 52000}})
        self.key = Fernet.generate_key()
        ctx = patch.dict(os.environ, DB_NAME=self.fin.name, DB_NAME_ORG=self.org.name,
                         SMK_BACKUP_KEY=self.key.decode(), MONGO_URL=os.environ["SMK_TEST_MONGO_URL"])
        ctx.start()
        self.addCleanup(ctx.stop)
        self.days = self.org[vault.DAYS]
        self.files = self.org[vault.BUCKET + ".files"]
        self.chunks = self.org[vault.BUCKET + ".chunks"]
        self.day = "2026-12-23"

    def test_concurrent_writers_verified_download_and_no_recursion(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(vault.daily, [self.day] * 4))
        self.assertEqual({r["status"] for r in results}, {"busy", "verified"})
        answer = vault.daily(self.day)
        self.assertEqual(answer["count"], 4)
        self.assertEqual(self.files.count_documents({}), 1)
        self.assertGreater(self.chunks.count_documents({}), 1)
        self.assertEqual(self.days.find_one({"_id": self.day})["attempts"], 1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "download.smkbackup"
            with patch.dict(os.environ, SMK_BACKUP_KEY=Fernet.generate_key().decode()):
                with self.assertRaises(InvalidToken):
                    vault.download(self.day, path)
            self.assertFalse(path.exists())
            subprocess.run([sys.executable, "archive_cycle.py", "download", self.day, str(path)],
                           cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=20, check=True)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.stat().st_size, answer["bytes"])
            self.assertNotIn(b"synthetic", path.read_bytes())
            with self.assertRaises(FileExistsError):
                vault.download(self.day, path)
            with path.open("rb") as stream:
                tables = [r["name"] for _, r in backup.read(stream, Fernet(self.key)) if r["kind"] == "collection"]
            self.assertEqual(sorted(tables), ["factures", "meetings", "users", "users"])
        second = vault.daily("2026-12-24")
        self.assertEqual(second["count"], 4)
        self.assertEqual(self.files.count_documents({}), 2)
        self.assertEqual(self.org[vault.CONTROL].find_one()["reserved"], answer["bytes"] + second["bytes"])

    def test_failed_restore_retries_existing_readback_even_at_cap(self):
        with patch.dict(os.environ, MONGOD="/no/such/test/binary"):
            with self.assertRaises(FileNotFoundError):
                vault.daily(self.day)
        first = self.days.find_one()
        self.assertEqual(first["status"], "failed")
        self.assertNotIn("verified_at", first)
        self.assertEqual(self.files.count_documents({}), 1)
        self.org.meetings.insert_one({"extra": "should not be captured on retry"})
        with patch.object(vault, "LIMIT", first["bytes"]):
            self.assertEqual(vault.daily(self.day)["count"], 4)
            self.assertEqual(self.days.find_one({"_id": self.day})["file_id"], first["file_id"])
            with self.assertRaises(vault.ArchiveFull):
                vault.daily("2026-12-24")
            self.assertEqual(self.days.find_one({"_id": "2026-12-24"})["error"], "capacity")
        self.assertEqual(self.files.count_documents({}), 1)

    def test_interrupted_writer_can_be_resumed_after_lease_expiry(self):
        self.org[vault.CONTROL].insert_one({"_id": "writer", "until": 1, "lease": "stale", "reserved": 0})
        self.days.insert_one({"_id": self.day, "status": "running", "lease": "stale", "attempts": 1})
        self.assertEqual(vault.daily(self.day)["status"], "verified")
        self.assertEqual(self.days.find_one()["attempts"], 2)
        self.assertEqual(self.files.count_documents({}), 1)

    def test_cap_counts_orphans_and_never_purges(self):
        self.chunks.insert_one({"files_id": "interrupted", "n": 0, "data": bytes(512)})
        with patch.object(vault, "LIMIT", 768):
            with self.assertRaises(vault.ArchiveFull):
                vault.daily(self.day)
        self.assertEqual(self.org[vault.CONTROL].find_one()["reserved"], 512)
        self.assertEqual(self.chunks.count_documents({}), 1)
        self.assertEqual(self.files.count_documents({}), 0)
        self.assertEqual(self.days.find_one()["error"], "capacity")

    def test_damaged_readback_cannot_be_marked_verified(self):
        with patch.dict(os.environ, MONGOD="/no/such/test/binary"):
            with self.assertRaises(FileNotFoundError):
                vault.daily(self.day)
        row = self.days.find_one()
        self.chunks.update_one({"files_id": row["file_id"], "n": 0}, {"$set": {"data": bytes(255 * 1024)}})
        with self.assertRaisesRegex(ValueError, "changed"):
            vault.daily(self.day)
        self.assertEqual(self.days.find_one()["status"], "failed")
        self.assertEqual(self.files.count_documents({}), 1)
        self.assertTrue(GridFSBucket(self.org, bucket_name=vault.BUCKET).open_download_stream(row["file_id"]).length)
