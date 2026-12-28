"""Only synthetic thresholds. Dates here exercise the version checks."""
from datetime import date
from unittest import TestCase

from fastapi import HTTPException
import guide_service as gs
from regulation_zoning import verify, PLANS
from regulation_catalog import prescriptions
from regulation_local import decorate
from verify_local18 import form
from verify_zoning_flow19 import exercise, parcel, review
import verify_zoning19


class PlanAndNote(TestCase):
    def setUp(self):
        self.day = date(2026, 12, 28)
        self.site = parcel()
        self.source = dict(review(), plan="77", act="2.26.155", approved_on="2026-03-24",
                           note_date="2026-04-02", checked_on="2026-12-28")

    def test_agency_records_and_outside_area(self):
        self.assertEqual(len(PLANS), 6)
        for key, row in PLANS.items():
            case = dict(self.source, plan=key, act=row["act"], approved_on=row["approved_on"])
            site = dict(self.site, city=row["city"])
            self.assertEqual(verify(case, site, self.day), row)
            with self.assertRaises(HTTPException):
                verify(case, dict(site, city="Rabat"), self.day)
        self.assertIsNone(verify(review(), dict(self.site, city="Rabat"), self.day))

    def test_bad_input_never_confers_eligibility(self):
        for change in [
            dict(plan="999"), dict(act="2.26.1550"), dict(approved_on="2022-01-01"),
            dict(note_date="2026-02-30"), dict(checked_on="2027-01-01"),
            dict(note_date="2026-04-01"), dict(note_date="2025-12-10"),
            dict(checked_on="2026-04-01"), dict(expires_on="2026-12-27"),
            dict(note_zone="B20"), dict(note_lot="042"), dict(confirmed=False),
            dict(plan="other"),
        ]:
            with self.subTest(change=change), self.assertRaises(HTTPException) as err:
                verify(dict(self.source, **change), self.site, self.day)
            self.assertEqual(err.exception.status_code, 422)

    def test_act_also_checked_in_free_text(self):
        for key in ("note", "reference"):
            with self.assertRaises(HTTPException):
                verify(self.source, dict(self.site, **{key:"Décret 2-24-184"}), self.day)

    def candidate(self, extra=""):
        raw = extra+"\nArticle 8\nZone | Emprise maximale (%)\nB2 | 85\nZ1 | 88"
        page = dict(text=raw, page=1, source="text", prescriptions=prescriptions(raw,1,"text"))
        key = gs.cipher("synthetic", "isolated", "local-excerpt")
        decorate(dict(matches=[], fingerprint="b"*64, pages=[page]), key)
        return page

    def test_projection_requires_a_consistent_source(self):
        page = self.candidate("Décret 2.26.155")
        hint = page["zone_rows"][0]
        def bind(z, edition="Texte fictif 2026"):
            return gs.link_clause(form(hint, "coverage", zoning=z, plot=self.site, edition=edition),
                                  "synthetic", "isolated")
        self.assertEqual(bind(self.source)["value"], "85")
        for z in (None, review()):
            with self.assertRaises(HTTPException):
                bind(z)
        with self.assertRaises(HTTPException):
            bind(self.source, "Décret 2.24.184 de 2024")
        with self.assertRaises(HTTPException):
            bind(self.source, "Essai 2099")

    def test_mixed_instruments_drafts_and_ambiguous_pages(self):
        for header in ("Décret 2.24.184 et décret 2.26.155", "Projet de plan", "Enquête publique", "Abrogé"):
            self.assertTrue(self.candidate(header)["link_cautions"])

    def test_no_zoning_state_transfer(self):
        hint = self.candidate()["zone_rows"][0]
        data = form(hint,"coverage",zoning=self.source,plot=self.site)
        token = gs.link_clause(data,"synthetic","isolated")["receipt"]
        for val in (None, dict(self.source, note_date="2026-04-15")):
            with self.assertRaises(HTTPException):
                gs.regulation_local.resolve([token], dict(self.site,zoning=val),
                                             gs.cipher("synthetic","isolated","local-rule"))

    def test_new_pdf_workflow(self):
        results = list(exercise())
        self.assertEqual(len(results), 8)
        self.assertTrue(all(r["passed"] for r in results), results)

    def test_held_out_text(self):
        result=verify_zoning19.exercise()["total"]
        self.assertEqual((result["pages"],result["passed"],result["correct"],result["extra"]),
                         (60,60,58,0),result)
