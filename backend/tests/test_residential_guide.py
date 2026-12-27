"""SMK P13. Synthetic Moroccan family/retail studies and the revision contract."""
import secrets
import unittest

from fastapi import HTTPException

import guide
import guide_service as service
import residential_brief as profile
from guide_rules import norm
from tests.test_guide import fixture


HOME = ("Maison familiale marocaine R+2 sur terrain de 80 m², 8 x 10 m, "
        "façade sur rue de 8 m, cour 3 x 4 m au fond à droite, trois chambres")
PREFS = (", salon marocain et séjour familial, cuisine fermée avec accès direct à la cour, "
         "entrée préservant l’intimité")


def answers(**items):
    return [dict(key=k, value=v) for k,v in items.items()]


class GuidedResidence(unittest.TestCase):
    def setUp(self):
        self.key, self.scope = secrets.token_hex(32), {"project_id": "synthetic"}

    def test_ask_only_unspecified(self):
        data = dict(text=HOME+", sans garage", answers=[])
        for k,v in (("reception", "moroccan"), ("kitchen", "semi"), ("privacy", "yes"), ("section","yes")):
            r, p = service.evaluate(service.Review(**data), self.key, self.scope)
            self.assertFalse(p)
            self.assertEqual(r["question"]["key"], k)
            data["answers"].extend(answers(**{k:v}))
        r, plans = service.evaluate(service.Review(**data), self.key, self.scope)
        self.assertEqual(len(plans), 3)
        self.assertTrue(all(c["residential"]["kitchen_opening_mm"] >= 1000 for c in r["choices"]))

    def test_declared_street_exposure_measured_on_real_windows(self):
        s = HOME+PREFS+", façade sur rue orientée à l’ouest"
        report, stacks = guide.Conversation(s, answers(section="yes"), None, "fr", True).run()
        self.assertEqual(len(stacks), 3, report["warnings"])
        for choice, stack in zip(report["choices"], stacks):
            for level, drawing in zip(choice["floors"], stack):
                self.assertEqual(level["quality"]["frontage"], "west")
                windows = {o["a"] for o in drawing["openings"] if
                           o["kind"]=="window" and o["box"][1]==0 and not o["b"]}
                self.assertEqual(level["quality"]["street_window_rooms"],
                                 [c["name"] for c in drawing["cells"] if c["number"] in windows])

    def test_road_width_is_not_frontage(self):
        doc = service.document(fixture(), self.key, self.scope)
        evidence = service.evidence(service.Review(document=doc["document"]), self.key, self.scope)
        evidence["rules"].append(dict(code="road", kind="", number=[8,.8,1.2],
            label="Test", en="Test", value="Test", page=1, source="Test"))
        r, plans = guide.Conversation(HOME+PREFS+", voie de 12 m, lot 21",
            answers(line="yes",impact="draft"), evidence, "fr", False).run()
        self.assertIn("Voie de 12 m · saillie de référence 1.2 m", " ".join(r["summary"]))
        self.assertEqual(r["question"]["key"],"section")
        self.assertFalse(plans)

    def test_unsatisfied_or_ambiguous_requests(self):
        for extension in ("sans séjour familial", "et séjour familial au RDC", "en U",
                          "pour 12 invités", "avec entrée à gauche", "et salon moderne",
                          "avec garage", "et cuisine ouverte et cuisine fermée",
                          "et un appartement indépendant par étage", "et voie de 8 m, rue de 10 m"):
            with self.subTest(extension=extension):
                r, stacks = guide.Conversation(HOME+", salon marocain "+extension, [], None, "fr", False).run()
                self.assertFalse(stacks or r["question"] or r["token"], r)
                self.assertTrue(r["warnings"])
        self.assertIsNone(profile.court_side(norm("cour 3 x 4 m, cuisine à gauche")))
        self.assertEqual(profile.read(norm("cuisine fermée, accès direct à la cour depuis la cuisine"), {})[0],
                         {"kitchen":"courtyard"})

    def test_conflicting_area_and_orientation(self):
        for extra in (", terrain de 77 m²", ", façade sur rue ouest, façade sur rue nord"):
            r, plans = guide.Conversation(HOME+extra, [], None, "fr", False).run()
            self.assertFalse(plans or r["question"] or r["token"])
            self.assertIn("contr", r["warnings"][-1])

    def test_amendment_invalidates_earlier_consent(self):
        data = dict(text=HOME+PREFS, answers=answers(section="yes"))
        r = service.serve(service.Review(**data), self.key, self.scope, "review")
        edit = service.Revision(**data, change="Je veux deux chambres et une cour de 3 × 4 m au fond à gauche.")
        updated = service.revise(edit, self.key, self.scope)
        self.assertEqual(updated["report"]["question"]["key"], "section")
        self.assertIsNone(updated["report"]["token"])
        data["adjustments"] = updated["adjustments"]
        choice = service.Choice(**data, index=0, token=r["token"], confirmed=True)
        with self.assertRaises(HTTPException) as error:
            service.serve(choice, self.key, self.scope, "dxf")
        self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(HTTPException):
            service.revise(service.Revision(**data, change="Cuisine fermée et agrandir le garage"),
                           self.key, self.scope)

    def test_shop_housing_does_not_put_courtyard_on_street_floor(self):
        s = ("Maison marocaine R+2 C, terrain 8 x 10 m, cour 3 x 4 m au fond à gauche, "
             "2 chambres, salon marocain, cuisine fermée avec accès direct à la cour, entrée protégée.")
        report, plans = guide.Conversation(s, answers(street="8",section="yes"), None, "fr", False).run()
        self.assertEqual(len(plans), 3, report["warnings"])
        for choice, stack in zip(report["choices"], plans):
            self.assertTrue(choice["residential"]["shop_independent_entry"])
            self.assertIsNone(stack[0]["court_mm"])
            self.assertTrue(stack[1]["court_mm"])
