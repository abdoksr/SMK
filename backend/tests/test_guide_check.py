"""The optional preproduction acceptance harness never delegates app permissions."""
import hashlib
import json
import os
import secrets
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import guide_check
from test_guide import RULES, BRIEF
from test_lot_document import fixture


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Probe(unittest.TestCase):
    def test_exact_host_build_bearer_and_packet_only(self):
        key = secrets.token_hex()
        packet = json.dumps(dict(text=BRIEF, pages=2,
                                 cases=[dict(number="7", duplicate=True, page=2)])).encode()+b"\n"+fixture(
                                     [RULES, "Lot 7 de 90 m² R+2\nLot 7 de 90 m² R+2"])
        pin = "guide:"+sha(key.encode())+":"+sha(packet)
        app = FastAPI()
        path = "/api/_preview/guide"
        client = TestClient(app)
        auth = {"Authorization":"Bearer "+key}
        with patch.dict(os.environ, {"RENDER_EXTERNAL_HOSTNAME":"local.invalid"}):
            guide_check.arm(app,pin)
            self.assertFalse(any(route.path == path for route in app.routes))
        commit = secrets.token_hex(20)
        with patch.dict(os.environ, dict(SMK_PREVIEW_PROBE=commit, RENDER_GIT_COMMIT=commit,
                                        RENDER_EXTERNAL_HOSTNAME="smk-preprod-backend.onrender.com",
                                        DB_NAME="smk_preprod_finance", DB_NAME_ORG="smk_preprod_organisation")):
            guide_check.arm(app, pin)
            self.assertEqual(404, client.get(path).status_code)
            self.assertEqual(404, client.post(path, content=packet).status_code)
            self.assertEqual(404, client.post(path, headers=auth, content=packet+b"x").status_code)
            self.assertEqual(202, client.post(path, headers=auth, content=packet).status_code)
            self.assertEqual(404, client.post(path, headers=auth, content=packet).status_code)
            data = client.get(path, headers=auth).json()
            self.assertEqual("complete",data["status"])
            self.assertEqual(1,data["metrics"]["balanced"]["duplicates"])
            self.assertNotIn("Lot 7",json.dumps(data))
        self.assertEqual(404, client.get(path,headers=auth).status_code)
