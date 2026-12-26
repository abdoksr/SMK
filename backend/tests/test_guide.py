"""Offline, synthetic acceptance of the guided programme and its consent boundary."""
from io import BytesIO
from pathlib import Path
import secrets
import unittest

from fastapi import HTTPException
from reportlab.pdfgen import canvas

import guide
from guide_rules import extract, lookup
from guide_service import Choice, Review, document, evaluate, serve, worker

BRIEF = "Une maison R+2, avec cour dans le coin gauche au fonds 3/4. Dimension terrain :8*10 M"
RULES = """Hauteur maximale des constructions
11m20, pour les R+2, toutes superstructures comprises.
13,10 m pour les R+2 C, toutes superstructures comprises.
Lots fictifs avec RDC commercial de 5m de hauteur (HSP) avec mezzanine, habitat en R+2.
Les terrasses des lots en R+2 seront accessibles, avec cage d'escalier et une buanderie de 9 m2,
d'une hauteur totale de 2m80.
Les cours sont implantées selon le plan d'impact.
Les cours des lots commerciaux débuteront au 1er étage."""


def fixture():
    buf = BytesIO()
    pdf = canvas.Canvas(buf)
    for lines in (RULES, "Tranche 8\nLot 21 de 80 m² R+2\nLot 22 de 80 m² R+2 C\nLot 23 de 70 m² R+2",
                  "Lot 24 de 80 m² R+2\nLot 24 de 80 m² R+2\nLot E8 de 80 m² R+3"):
        for i, line in enumerate(lines.splitlines()):
            pdf.drawString(10, 700-25*i, line)
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


class Guided(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.secret = secrets.token_hex()
        cls.scope = dict(project_id="demo", owner_id="test")
        cls.receipt = document(fixture(), cls.secret, cls.scope)["document"]

    def play(self, lot="21", text=BRIEF, balanced=False, **overrides):
        data = dict(document=self.receipt if lot else None, text=text, answers=[], balanced=balanced)
        values = dict(lot=lot, line="yes", street="8", side="left", slash="yes", impact="draft",
                      rooms="2", section="yes", use="home", site="8 sur 10 m", court="3 x 4")
        values.update(overrides)
        for _ in range(17):
            r, p = evaluate(Review(**data), self.secret, self.scope)
            if not r["question"]:
                return data, r, p
            self.assertFalse(r["ready"] or p or r["token"] or r["choices"])
            key = r["question"]["key"]
            data["answers"].append(dict(key=key, value=values[key]))
        self.fail("conversation loop")

    def test_measurements_and_suffixes(self):
        for text in (BRIEF, "R+2 sur 8 × 10 m, cour 3/4", "R + 2 sur 8 m sur 10 m, cour 3 m x 4 m"):
            f = guide.parse(text)
            self.assertEqual(((8, 10), (3, 4), 2), (f["site"], f["court"], f["storeys"]))
        for text in ("lot 80 m²", "lot 8 x 10"):
            self.assertNotIn("lot", guide.parse(text))
        for text in ("R+2 C", "R+2 résidentiel avec commerce au RDC"):
            self.assertEqual("shop", guide.parse(text)["use"])
        self.assertEqual(2, guide.parse("a three-storey home")["storeys"])
        self.assertEqual("E8", guide.parse("lot e8")["lot"])
        self.assertTrue(guide.parse("lot 34 et lot 55")["ambiguous"])

    def test_rules_are_scoped_and_conflicts_not_overwritten(self):
        rows = extract([dict(page=3, source="text", text=RULES)])
        self.assertEqual((11.2, 13.1), tuple(lookup(rows,"maximum",k) for k in ("R+2", "R+2 C")))
        rows += extract([dict(page=4, source="text", text=RULES.replace("13,10", "14,50").replace(" C,", " avec commerce,"))])
        self.assertIsNone(lookup(rows, "maximum", "R+2 C"))
        self.assertEqual(11.2, lookup(rows, "maximum", "R+2"))

    def test_first_question_and_direct_brief(self):
        r, _ = evaluate(Review(text=BRIEF, document=self.receipt), self.secret, self.scope)
        self.assertEqual("lot", r["question"]["key"])
        self.assertIn("8 × 10 m", " ".join(r["summary"]))
        data, r, p = self.play(lot=None)
        self.assertEqual(3, len(p))
        self.assertIn("slash", [turn["key"] for turn in data["answers"]])
        self.assertNotIn("geometry", str(r))
        self.assertTrue(self.play(text="")[1]["ready"])

    def test_commercial_void_and_roof_in_both_modes(self):
        for balanced in (True, False):
            for lot in ("21", "22"):
                _, r, plans = self.play(lot, balanced=balanced)
                self.assertTrue(r["ready"], r)
                self.assertEqual(3, len(plans))
                self.assertIn("unknown", {row["status"] for row in r["rules"]})
                for stack in plans:
                    self.assertEqual(4, len(stack))
                    self.assertEqual([80 if lot == "22" else 68,68,68,68], [p["footprint_area"] for p in stack])
                    self.assertEqual(lot == "22", stack[0]["court_mm"] is None)
                    self.assertEqual([0,6000,3000,10000], stack[1]["court_mm"])
                    self.assertLessEqual(sum(p["height_mm"] for p in stack), 13100 if lot == "22" else 11200)

    def test_manual_survey_mismatch(self):
        for values in (dict(survey="10x8"), dict(survey="8x10", void="4x3"),
                       dict(survey="8x10", void="3x4", corner="right")):
            _, r, p = self.play(impact="verify", **values)
            self.assertFalse(p)
            self.assertIn("blocked", [row["status"] for row in r["rules"]])

    def test_refuse_without_changing_a_brief(self):
        for lot in ("23", "24", "E8", "9999"):
            _, r, p = self.play(lot)
            self.assertFalse(p or r["ready"] or r["token"])
        for addition in (" avec garage", " et deux appartements", " WC séparé",
                         " commerce", " 3 chambres dont une au RDC", " 3 chambres et deux chambres"):
            self.assertFalse(self.play(text=BRIEF+addition)[2], addition)
        self.assertFalse(self.play(section="no")[2])
        self.assertFalse(self.play(line="no")[2])

    def test_receipt_and_turns_are_bound(self):
        with self.assertRaises(HTTPException):
            evaluate(Review(document=self.receipt), self.secret, dict(self.scope, owner_id="other"))
        with self.assertRaises(HTTPException):
            evaluate(Review(document=self.receipt), self.secret, dict(self.scope, project_id="other"))
        with self.assertRaises(HTTPException):
            evaluate(Review(text=BRIEF, answers=[dict(key="section", value="yes")]), self.secret, self.scope)
        for invalid in (b"dummy", b"%PDF-invalid"):
            with self.assertRaises(HTTPException):
                worker(invalid)

    def test_confirmed_space_model(self):
        for balanced in (False, True):
            d, r, variants = self.play(balanced=balanced)
            self.assertNotIn("space_model", r)
            for i, stack in enumerate(variants):
                choice = Choice(**d, token=r["token"], confirmed=True, index=i)
                model = serve(choice, self.secret, self.scope, "preview")["space_model"]
                self.assertEqual(set(model), {"unit", "floors"})
                self.assertEqual(model["unit"], "mm")
                self.assertEqual(len(model["floors"]), 4)
                for floor, p in zip(model["floors"], stack):
                    self.assertEqual(set(floor), {"label", "elevation_mm", "height_mm", "cells"})
                    for key in ("label", "elevation_mm", "height_mm"):
                        self.assertEqual(floor[key], p[key])
                    self.assertEqual(floor["cells"], [
                        {k: c[k] for k in ("name", "role", "polygon")}
                        for c in p["cells"] if c["role"] != "terrace"])
            with self.assertRaises(HTTPException):
                serve(choice.model_copy(update={"confirmed": False}), self.secret, self.scope, "preview")

    def test_preview_export_and_invalidation(self):
        d, r, _ = self.play()
        c = Choice(**d, token=r["token"], confirmed=True, index=0)
        self.assertEqual(4, len(serve(c, self.secret, self.scope, "preview")["floors"]))
        self.assertTrue(serve(c, self.secret, self.scope, "pdf").startswith(b"%PDF-"))
        for key, value in (("confirmed",False), ("text",BRIEF+" "), ("balanced",True), ("token","0"*64)):
            with self.assertRaises(HTTPException):
                serve(c.model_copy(update={key:value}), self.secret, self.scope, "dxf")

    def test_existing_programmes_still_work(self):
        for name in ("studio.txt", "levels2.txt"):
            text = Path(__file__).with_name(name).read_text()
            r, p = evaluate(Review(text=text), self.secret, self.scope)
            self.assertTrue(p, r)
            self.assertNotIn("polygon", str(r))
