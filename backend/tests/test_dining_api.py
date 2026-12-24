"""A dining requirement must survive confirmation, storage and reprinting."""

from io import StringIO
import unittest

import ezdxf
from shapely import LineString, Polygon, union_all

from architecture_cad import _strokes
import test_space_program


BRIEF = """Enveloppe extérieure : 9 m x 7,2 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Programme (surfaces utiles) :
- Entrée : 4 m²
- Séjour : 22 m²
- Cuisine : 8 m²
- Chambre : 12 m²
- Salle de bain : 5 m²
- WC : 1,5 m²
- Dégagement : 3,5 m²
Contraintes :
- Entrée au nord.
- Séjour au sud.
- Table à manger de 6 places obligatoire."""


class DiningHistory(unittest.TestCase):
    def test_six_seats_reprinted_from_validated_variant(self):
        fixture = test_space_program.Studies()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        client = fixture.c

        def post(path, payload):
            response = client.post("p/design/" + path, json=payload)
            self.assertEqual(response.status_code, 200, path)
            return response

        parsed = post("analyse", {"text": BRIEF}).json()
        body = dict(engine="2.8", balanced=True, text=BRIEF, rooms=parsed["rooms"], **parsed["envelope"])
        report = post("feasibility", body).json()
        self.assertTrue(report["feasible"], report["issues"])
        self.assertEqual(len({v["id"] for v in report["variants"]}), 3)
        for variant in report["variants"]:
            self.assertNotIn("DINING_MISSING", {u["id"] for u in variant["usage"]})
        selected = report["variants"][-1]["id"]
        choice = dict(body, confirmed=True, variant=selected, token=report["token"])
        key = post("save", choice).json()["id"]
        restored = client.get("p/design/history/" + key).json()
        self.assertEqual(restored["study"]["text"], BRIEF)
        plan = restored["plan"]
        self.assertEqual(plan["id"], selected)
        (table,) = [Polygon(o["polygon"]) for o in plan["objects"] if o["kind"] == "dining_table"]
        chairs = [Polygon(o["polygon"]) for o in plan["objects"] if o["kind"] == "dining_chair"]
        self.assertEqual(len(chairs), 6)
        blob = post("history/" + key + "/export/dxf", {"confirmed": True}).content
        doc = ezdxf.read(StringIO(blob.decode("utf-8")))
        self.assertFalse(doc.audit().has_errors)
        symbols = doc.modelspace().groupby("layer")["SMK-MOBILIER"]
        strokes = union_all([LineString(path) for path in _strokes(symbols)])
        for part in [table, *chairs]:
            self.assertTrue(strokes.covers(part.boundary))
