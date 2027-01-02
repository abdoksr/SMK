"""Exercise the real API on a disposable MongoDB, standalone or replica set."""
import asyncio
import os
import secrets
import shutil
import subprocess
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx
from bson import ObjectId
from fastapi import FastAPI
from motor.motor_asyncio import AsyncIOMotorClient

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin"):
    import auth
    import billing
    import numbering
    import routes
    import studio_security


@unittest.skipUnless(os.getenv("SMK_TEST_MONGO_URL"), "SMK_TEST_MONGO_URL required")
class Billing(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        mongo = AsyncIOMotorClient(os.environ["SMK_TEST_MONGO_URL"])
        self.addCleanup(mongo.close)
        self.db = mongo["smk_billing_test_" + uuid4().hex]
        self.addAsyncCleanup(mongo.drop_database, self.db.name)
        secret = secrets.token_urlsafe(40)
        for ctx in (patch.dict(os.environ, JWT_SECRET=secret), patch.object(routes, "db", self.db),
                    patch.object(auth, "db", self.db)):
            ctx.start()
            self.addCleanup(ctx.stop)
        await numbering.prepare(self.db)
        await billing.prepare(self.db)
        app = FastAPI()
        app.include_router(routes.router)
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://example.org/api/")
        self.addAsyncCleanup(self.http.aclose)
        for role in ("admin", "viewer"):
            uid = (await self.db.users.insert_one({"role": role})).inserted_id
            token = await studio_security.issue(self.db, str(uid), "finance", secret)
            setattr(self, role, {"Authorization": "Bearer " + token})
        self.cid = str((await self.db.clients.insert_one({"raison_sociale": "Client test", "ville": "Test"})).inserted_id)
        self.pid = str((await self.db.projects.insert_one({"nom": "Villa test", "client_id": self.cid})).inserted_id)
        self.fields = dict(montant_ht=100, tva_pct=20, client_id=self.cid, project_id=self.pid, objet="Études & plans")
        self.quote = dict(self.fields, date="2026-11-01", statut="Accepté")
        self.dates = dict(date_emission="2026-11-20", date_echeance="2026-12-21")
        self.invoice = dict(self.fields, **self.dates)

    async def api(self, method, path, body=None, status=200, headers=None):
        response = await self.http.request(method, path, json=body, headers=self.admin if headers is None else headers)
        self.assertEqual(response.status_code, status, response.content[:230])
        if path.endswith("/pdf") and status == 200:
            self.assertEqual(response.headers["content-type"], "application/pdf")
            self.assertIn("attachment", response.headers["content-disposition"])
            self.assertIn(b"/Subtype /Image", response.content)
            return response.content
        return response.json()

    async def test_fee_schedule_confirmation_and_double_click(self):
        base = "honoraires/" + self.pid
        path = base + "/" + str(uuid4())
        plan = dict(revision=0, objet="APS", date="2026-12-21", montant_ht="115.15", tva_pct=0, client_id=self.cid)
        await self.api("PUT", path, plan, 403, self.viewer)
        for bad in ({"montant_ht": 0}, {"date": "2026-02-30"}, {"montant_ht": 0.001}, {"objet": " "}):
            await self.api("PUT", path, {**plan, **bad}, 422)
        first = await self.api("PUT", path, plan)
        self.assertEqual(first, await self.api("PUT", path, plan))
        await self.api("DELETE", "projects/" + self.pid, status=409)
        await self.api("PUT", "projects/" + self.pid, {"nom": "Villa test", "type_projet": "Architecture", "client_id": str(ObjectId())}, 409)
        await self.api("PUT", path, dict(plan, revision=1, montant_ht=125))
        await self.api("PUT", path, plan, 409)
        self.assertEqual(await self.api("GET", "factures"), [])
        post = path + "/facturer"
        issue = dict(**self.dates, revision=2, type_facture="Facture d'acompte", confirmed=True)
        await self.api("POST", post, dict(issue, revision=1), 409)
        await self.api("POST", post, dict(issue, confirmed=False), 422)
        await self.api("POST", post, dict(issue, confirmed="true"), 422)
        await self.api("POST", post, issue, 403, self.viewer)
        invoices = await asyncio.gather(*(self.api("POST", post, issue) for _ in range(5)))
        self.assertEqual(len({x["id"] for x in invoices}), 1)
        self.assertEqual(invoices[0]["montant_ht"], 125)
        self.assertEqual((await self.api("GET", base))[0]["facture_id"], invoices[0]["id"])
        await self.api("POST", post, dict(issue, date_echeance="2026-12-26"), 409)
        await self.api("PUT", path, dict(plan, revision=2), 409)
        await self.api("PUT", "factures/" + invoices[0]["id"], self.invoice, 409)
        await self.api("GET", "factures/" + invoices[0]["id"] + "/pdf")

    async def create_invoice(self):
        return (await self.api("POST", "factures", self.invoice))["id"]

    def payment(self, fid, amount):
        return dict(date="2026-12-01", facture_id=fid, montant=amount)

    async def test_concurrent_conversion_and_locked_source(self):
        did = (await self.api("POST", "devis", self.quote))["id"]
        path = "devis/" + did
        original = await self.db.devis.find_one({})
        invoices = await asyncio.gather(*(self.api("POST", path + "/convertir", self.dates) for _ in range(8)))
        self.assertEqual(len({row["id"] for row in invoices}), 1)
        self.assertEqual(await self.db.factures.count_documents({}), 1)
        self.assertEqual(await self.db.paiements.count_documents({}), 0)
        invoice = invoices[0]
        for key, value in {**self.fields, **self.dates}.items():
            self.assertEqual(invoice[key], value)
        self.assertEqual(invoice["devis_numero"], original["numero"])
        self.assertEqual(original, await self.db.devis.find_one({}))
        self.assertEqual((await self.api("GET", "devis"))[0]["facture_id"], invoice["id"])
        self.assertTrue((await self.create_invoice()))
        self.assertTrue((await self.db.factures.find_one({"devis_id": {"$exists": False}}))["numero"].endswith("002"))
        await self.api("DELETE", path, status=409)
        await self.api("PUT", path, self.quote, 409)
        await self.api("PUT", "factures/" + invoice["id"], self.invoice, 409)
        await self.api("POST", path + "/convertir", dict(self.dates, date_emission="2026-12-11"), 409)

    async def test_quote_revision_and_amount_tampering(self):
        path = "devis/" + (await self.api("POST", "devis", self.quote))["id"]
        await self.api("PUT", path, dict(self.quote, montant_ht=40))
        await self.api("POST", path + "/convertir", self.dates, 409)
        await self.api("POST", path + "/convertir", dict(self.dates, montant_ht=1), 422)
        await self.api("POST", path + "/convertir", dict(self.dates, date_echeance="2020-01-01"), 422)
        self.assertEqual(await self.db.factures.count_documents({}), 0)
        doc = await self.api("POST", path + "/convertir", dict(self.dates, revision=1))
        self.assertEqual(doc["montant_ht"], 40)

    async def test_no_overpayment_even_with_independent_workers(self):
        fid = await self.create_invoice()
        # Skip the in-process queue, as if two web workers hit the database.
        with patch.object(billing, "write", billing._write):
            results = await asyncio.gather(*(self.http.post("paiements", headers=self.admin,
                json=self.payment(fid, 80)) for _ in range(3)))
        self.assertEqual(sorted(r.status_code for r in results), [200, 409, 409])
        self.assertEqual(await self.db.paiements.count_documents({}), 1)
        await self.api("POST", "paiements", self.payment(fid, 40.01), 409)
        await self.api("POST", "paiements", self.payment(fid, 39.99))
        row, = await self.api("GET", "factures")
        self.assertEqual((row["solde_du"], row["statut"]), (.01, "Partiellement payée"))
        await self.api("POST", "paiements", self.payment(fid, .01))
        self.assertEqual((await self.api("GET", "factures"))[0]["statut"], "Payée")
        await self.api("POST", "paiements", self.payment(fid, .01), 409)

    async def test_replay_edit_and_reassign(self):
        first, second = await self.create_invoice(), await self.create_invoice()
        entry = dict(self.payment(first, 90), request_id=str(uuid4()))
        a, b = await asyncio.gather(*(self.api("POST", "paiements", entry) for _ in range(2)))
        self.assertEqual(a["id"], b["id"])
        await self.api("POST", "paiements", dict(entry, montant=10), 409)
        await self.api("POST", "paiements", self.payment(first, 10))
        await self.api("POST", "paiements", self.payment(second, 80))
        path = "paiements/" + a["id"]
        await self.api("PUT", path, self.payment(first, 110))
        await self.api("PUT", path, self.payment(first, 110.01), 409)
        await self.api("PUT", path, self.payment(second, 40.01), 409)
        await self.api("PUT", path, self.payment(second, 40))
        rows = {r["id"]: r["solde_du"] for r in await self.api("GET", "factures")}
        self.assertEqual(rows, {first: 110, second: 0})

    async def test_invoice_payment_and_links_preserved(self):
        fid = await self.create_invoice()
        await self.api("DELETE", "factures/" + fid, status=409)
        await self.api("POST", "paiements", self.payment(fid, 45))
        await self.api("DELETE", "factures/" + fid, status=409)
        await self.api("PUT", "factures/" + fid, dict(self.invoice, montant_ht=1), 409)
        await self.api("DELETE", "projects/" + self.pid, status=409)
        await self.api("DELETE", "clients/" + self.cid, status=409)
        self.assertEqual((await self.api("GET", "paiements"))[0]["montant"], 45)
        self.assertEqual((await self.api("GET", "factures"))[0]["solde_du"], 75)

    async def test_malformed_entries_and_missing_references(self):
        missing = str(ObjectId())
        for value in (0, -1, 1.001, "NaN", "Infinity", True):
            await self.api("POST", "paiements", self.payment(missing, value), 422)
        await self.api("POST", "paiements", self.payment("invalid", 5), 422)
        await self.api("POST", "paiements", self.payment(missing, 5), 404)
        await self.api("POST", "factures", dict(self.invoice, project_id=missing), 422)
        await self.api("POST", "factures", dict(self.invoice, client_id=missing), 409)
        await self.api("POST", "factures", dict(self.invoice, montant_ht=-1), 422)
        await self.api("POST", "factures", dict(self.invoice, date_emission="2026-02-31"), 422)
        self.assertEqual(await self.db.paiements.count_documents({}), 0)

    async def test_pdf_roles_and_frozen_identity(self):
        settings = dict(adresse="Adresse fictive", ice="TEST")
        await self.api("PUT", "studio-emetteur", settings, 403, self.viewer)
        await self.api("PUT", "studio-emetteur", settings)
        self.assertEqual(await self.api("GET", "studio-emetteur"), settings)
        path = "devis/" + (await self.api("POST", "devis", self.quote))["id"]
        await self.api("GET", path + "/pdf", status=401, headers={})
        await self.api("POST", path + "/convertir", self.dates, 403, self.viewer)
        await self.db.clients.update_one({}, {"$set": {"raison_sociale": "Nouveau client"}})
        invoice = await self.api("POST", path + "/convertir", self.dates)
        await self.api("PUT", "studio-emetteur", dict(settings, adresse="Nouvelle adresse"))
        await self.api("POST", "paiements", self.payment(invoice["id"], 20))
        for ref in (path, "factures/" + invoice["id"]):
            pdf = await self.api("GET", ref + "/pdf", headers=self.viewer)
            if shutil.which("pdftotext"):
                text = subprocess.check_output(["pdftotext", "-", "-"], input=pdf).decode()
                self.assertIn("Adresse fictive", text)
                self.assertIn("Client test", text)
                self.assertIn(invoice["devis_numero"], text)
                if ref.startswith("factures"):
                    self.assertIn("100,00 DH", text)
        await self.api("GET", "factures/" + str(ObjectId()) + "/pdf", status=404)

    async def verify_direct_retry(self, path, original):
        payload = dict(original, request_id=str(uuid4()))
        await self.api("POST", path, payload, 403, self.viewer)
        # Simulate the missing acknowledgement and five independent workers.
        with patch.object(billing, "write", billing._write):
            results = await asyncio.gather(*(self.api("POST", path, payload) for _ in range(5)))
        first = results[0]
        self.assertEqual(len({row["numero"] for row in results}), 1)
        self.assertEqual(len({row["id"] for row in results}), 1)
        self.assertEqual(await self.db[path].count_documents({}), 1)
        self.assertEqual(await self.api("POST", path, payload), first)
        await self.api("POST", path, dict(payload, montant_ht=500), 409)
        await self.api("POST", path, dict(payload, request_id="not-a-uuid"), 422)
        self.assertEqual(await self.db[path].count_documents({}), 1)
        # Normal correction is still available, but an old request cannot undo it.
        await self.api("PUT", path + "/" + first["id"], dict(original, objet="Nouvel objet"))
        await self.api("POST", path, payload, 409)
        self.assertEqual((await self.api("GET", path))[0]["objet"], "Nouvel objet")
        self.assertTrue((await self.api("POST", path, dict(original, request_id=str(uuid4()))))["numero"].endswith("002"))
        self.assertTrue((await self.api("POST", path, original))["numero"].endswith("003"))
        await self.api("GET", path + "/" + first["id"] + "/pdf")

    async def test_direct_invoice_retry(self):
        await self.verify_direct_retry("factures", self.invoice)

    async def test_direct_quote_retry(self):
        await self.verify_direct_retry("devis", self.quote)

    async def test_direct_form_key_is_scoped_to_author_and_document_kind(self):
        uid = (await self.db.users.insert_one({"role": "admin"})).inserted_id
        token = await studio_security.issue(self.db, str(uid), "finance", os.environ["JWT_SECRET"])
        key = str(uuid4())
        payload = dict(self.invoice, request_id=key)
        a = await self.api("POST", "factures", payload)
        b = await self.api("POST", "factures", payload, headers={"Authorization": "Bearer " + token})
        c = await self.api("POST", "devis", dict(self.quote, request_id=key))
        self.assertEqual(len({a["id"], b["id"], c["id"]}), 3)
        self.assertEqual(await self.api("POST", "factures", payload), a)
        for row in (a, b, c):
            self.assertNotIn("request_id", row)
