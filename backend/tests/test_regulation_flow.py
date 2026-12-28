"""Public registry, source lineage, noncompliance boundary and staging probe."""
import asyncio
from hashlib import sha256
from io import BytesIO
import os
import secrets
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from reportlab.pdfgen.canvas import Canvas
import guide_service as api
import regulation_catalog as catalog
import regulation_probe
import verify_p15
import verify_p16


class TestRegulations(unittest.TestCase):
    def test_register_and_alternatives(self):
        rows = catalog.items()
        self.assertEqual(len(rows),36)
        self.assertEqual(len(catalog.IDS),36)
        self.assertEqual(len(verify_p15.PAGES),30)
        self.assertTrue(all(r['url'].startswith("https://") for r in rows))
        self.assertEqual(len({r['sha256'] for r in rows if r.get('sha256')}),30)
        self.assertEqual(rows[10]['sha256'],rows[12]['sha256'])
        self.assertEqual(rows[20]['scope'],'Casablanca')
        self.assertEqual(len([r for r in rows if not r.get("sha256")]),5)

    def test_french_arabic_hints_are_only_leads(self):
        for text in ("Article 19. Hauteur maximale de 8,5 m. Décret n° 2-18-577.",
                     "المادة 19 من قانون رقم 12.90 البناء 8 متر"):
            hints = catalog.signals(text)
            self.assertTrue({"article","dimension","reference"} <= {r["kind"] for r in hints})
            for r in hints:
                self.assertIn(r['excerpt'],text)
                self.assertTrue(text.startswith(r["reference"],r["offset"]))
                self.assertFalse(r['verified'])
        self.assertFalse(catalog.signals("Ordinary prose only"))
        self.assertLessEqual(len(catalog.signals(" ".join(f"article {i}" for i in range(500)))),24)

    def test_unknown_upload_never_inherits_a_municipal_rule(self):
        file = BytesIO()
        pdf = Canvas(file)
        pdf.drawString(20,600,"Casablanca. Article 3. Hauteur 77 m.")
        pdf.save()
        result = api.read_regulation(file.getvalue(),1,1,"fra")
        self.assertEqual(result['matches'],[])
        self.assertGreater(len(result['pages'][0]['signals']),1)
        self.assertNotIn('rules',result)
        with self.assertRaises(HTTPException):
            api.read_regulation(b'invalid',1,2,'fra')

    def test_bad_context_rejected(self):
        for ctx in (dict(measurements={'max_height': True}),dict(source_ids=['00']),
                    dict(measurements={'road_width':float('nan')}),dict(confirmed='yes'),
                    dict(usage="R+6"),dict(note="n"*141)):
            with self.assertRaises(ValidationError):
                api.Review(territory=ctx)

    def test_scope_changes_require_new_confirmation(self):
        text = "Maison R+2, terrain 8 x 10 m, cour 3 x 4 m au fond à droite, deux chambres."
        choices = dict(street="8",side="right",use="home",rooms="2",section="yes",
                       privacy="yes",reception="moroccan",kitchen="closed",garage="0",units="family")
        turns=[]
        for _ in range(16):
            req=api.Review(text=text,territory={"city":"Marrakech","source_ids":["21"]},answers=turns)
            report = api.serve(req,"fixture",{},"review")
            if not report["question"]:
                break
            q=report["question"]
            turns.append(dict(key=q["key"],value=choices[q["key"]]))
        self.assertTrue(report["token"])
        self.assertTrue(any(r["status"]=="excluded" for r in report['regulation']['checks']))
        payload = req.model_dump()
        payload['territory']['zone']="CHANGED"
        with self.assertRaises(HTTPException) as exc:
            api.serve(api.Choice(**payload,index=0,confirmed=True,token=report["token"]),"fixture",{},"preview")
        self.assertEqual(exc.exception.status_code,409)

    def test_staging_is_explicit_and_only_pinned_files_are_read(self):
        app=FastAPI()
        path="/api/_preview/regulations"
        token=secrets.token_hex(32)
        pin="regulations:"+sha256(token.encode()).hexdigest()
        with patch("preview_check.selected",return_value=False):
            regulation_probe.arm(app,pin)
            self.assertFalse(any(r.path==path for r in app.routes))
        async def check():
            with patch.dict(os.environ,RENDER_GIT_COMMIT="a"*40), patch("preview_check.selected",return_value=True), patch.object(verify_p16,"housing",return_value=[]):
                regulation_probe.arm(app,pin)
                await app.state.regulation_bench
                client=TestClient(app)
                self.assertEqual(client.get(path).status_code,404)
                auth={"Authorization":"Bearer "+token}
                self.assertEqual(client.post(path,content=b'%PDF-not-approved',headers=auth).status_code,404)
                self.assertFalse(client.get(path,headers=auth).json()["busy"])
        asyncio.run(check())
