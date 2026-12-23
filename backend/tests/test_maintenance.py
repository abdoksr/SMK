import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from pymongo import MongoClient

import maintenance


@unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL required")
class Maintenance(unittest.TestCase):
    def test_verified_snapshot(self):
        client = MongoClient(os.environ["SMK_TEST_MONGO_URL"])
        self.addCleanup(client.close)
        prefix = "smk_cycle_test_" + uuid4().hex
        fin, org = client[prefix + "_f"], client[prefix + "_o"]
        for db in (fin, org):
            self.addCleanup(client.drop_database, db.name)
            db.users.insert_one({"id": "user"})
            db.auth_sessions.insert_one({"uid": "transient"})
            db.mail_leases.insert_one({"nonce": "transient"})
        fin.factures.create_index("phase_id", unique=True, partialFilterExpression={"phase_id": {"$type": "string"}})
        fin.factures.insert_one({"phase_id": "test", "numero": "FA-2026-001"})
        fin.depenses.insert_one({"justificatif": {"content": b"fictitious receipt"}})
        org.meetings.insert_one({"site": {"final": True, "pdf": b"locked"}})
        key = Fernet.generate_key()
        with tempfile.TemporaryDirectory() as target, patch.dict(os.environ, MONGO_URL=os.environ["SMK_TEST_MONGO_URL"],
                DB_NAME=fin.name, DB_NAME_ORG=org.name, SMK_BACKUP_DIR=target, SMK_BACKUP_KEY=key.decode()):
            if not client.admin.command("hello").get("setName"):
                with self.assertRaisesRegex(ValueError, "snapshots"):
                    maintenance.cycle()
                self.assertFalse(list(Path(target).iterdir()))
                return
            self.assertTrue(shutil.which(os.getenv("MONGOD", "mongod")))
            name, count = maintenance.cycle()
            path = Path(target) / name
            self.assertTrue(path.with_suffix(".verified").exists())
            self.assertEqual(count, 5)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(b"fictitious receipt", path.read_bytes())
            with self.assertRaises(InvalidToken):
                maintenance.rehearse(path, Fernet.generate_key())
            self.assertEqual(org.meetings.count_documents({"site.final": True}), 1)
            self.assertEqual(fin.auth_sessions.count_documents({}), 1)
