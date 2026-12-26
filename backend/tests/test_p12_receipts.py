"""Synthetic service-boundary checks: no database, no client PDF, no network."""
import secrets
import unittest
from fastapi import HTTPException
from guide_service import Review, impact, document, impact_evidence, evidence, cipher
from tests.test_impact_document import vector_pdf
from tests.test_guide import fixture
import zlib


class P12Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.secret = secrets.token_hex(32)
        cls.scope = {"owner_id": "synthetic", "project_id": "p12"}
        cls.site = impact(vector_pdf(), cls.secret, cls.scope)
        cls.rules = document(fixture(), cls.secret, cls.scope)

    def test_purpose_and_scope_bound_receipts(self):
        body = Review(impact=self.site['impact'], document=self.rules['document'])
        self.assertEqual(impact_evidence(body, self.secret, self.scope)['fields']['size'], [8, 10])
        self.assertGreater(len(evidence(body, self.secret, self.scope)['lots']), 0)
        for resolver, candidate, scope in (
            (impact_evidence, body, dict(self.scope, project_id='other')),
            (impact_evidence, body, dict(self.scope, owner_id='other')),
            (impact_evidence, Review(impact=self.rules['document']), self.scope),
            (evidence, Review(document=self.site['impact']), self.scope),
            (impact_evidence, Review(impact={'receipt': 'forged'}), self.scope),
        ):
            with self.subTest(resolver=resolver.__name__, scope=scope):
                with self.assertRaises(HTTPException) as err:
                    resolver(candidate, self.secret, scope)
                self.assertEqual(err.exception.status_code, 409)

    def test_bounded_decompression(self):
        receipt = cipher(self.secret, self.scope, 'impact').encrypt(zlib.compress(b'x'*2500001)).decode()
        with self.assertRaises(HTTPException) as err:
            impact_evidence(Review(impact={'receipt': receipt}), self.secret, self.scope)
        self.assertEqual(err.exception.status_code, 409)

    def test_revision_invalidates_consent_even_when_same_project(self):
        from guide_service import Choice, Revision, evaluate, revise, serve
        base = dict(text="logement résidentiel R+2 avec cour au fond à gauche de 3 x 4 m. Terrain : 8 x 10 m",
                    impact=self.site["impact"], balanced=True,
                    answers=[dict(key=k,value=v) for k,v in
                             (("street","8"),("side","left"),("impact_source","yes"),("rooms","3"),("section","yes"))])
        initial, plans = evaluate(Review(**base), self.secret, self.scope)
        self.assertEqual(len(plans), 3)
        old = Choice(**base, token=initial["token"], confirmed=True, index=0)
        self.assertIn("svg", serve(old,self.secret,self.scope,"preview")["floors"][0])
        self.assertIn("Diagramme", serve(old,self.secret,self.scope,"preview")["section_svg"])
        revised = revise(Revision(**base, change="Je veux deux chambres"), self.secret, self.scope)
        self.assertFalse(revised["report"]["ready"])
        self.assertFalse(revised["report"]["token"])
        change = dict(base, adjustments=revised["adjustments"],
                      answers=revised["answers"]+[dict(key="section",value="yes")])
        with self.assertRaises(HTTPException) as err:
            serve(Choice(**change, token=initial["token"], confirmed=True, index=0), self.secret, self.scope, "dxf")
        self.assertEqual(err.exception.status_code, 409)
