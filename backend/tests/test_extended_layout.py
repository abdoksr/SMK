"""Offline, synthetic, end-to-end geometry checks across layout families."""
from copy import deepcopy
from io import StringIO
from pathlib import Path
import unittest

import ezdxf
from shapely import Polygon, box, union_all

from architecture_brief import interpret
from architecture_engine import MAX_TRIALS, evaluate
from architecture_files import dxf, pdf
from extended_geometry import envelope_shapes
from plan_quality import audit


OFFICE = """Professional office. Single story.
Exterior envelope: 11.1 m x 8.5 m.
Exterior walls: 25 cm. Partitions: 10 cm.
Rooms:
- Reception: 12 m²
- Office 1: 19 m²
- Office 2: 16 m²
- Meeting room: 20 m²
- WC: 4 m²
- Corridor: 10 m²
Constraints: Reception to the north."""

STEPPED = """Maison de plain-pied. Enveloppe extérieure : 11 x 9 m.
Forme en L. Retrait de 3 x 2 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Programme :
- Entrée : 5 m²
- Séjour : 18 m²
- Cuisine : 9 m²
- Chambre 1 : 14 m²
- Chambre 2 : 12 m²
- Salle de bain : 6 m²
- WC : 4 m²
- Dégagement : 10 m²
Contraintes : entrée au nord, séjour au sud, cuisine ouverte sur le séjour.
Chaque chambre a un accès par le dégagement."""

COURT = """Villa marocaine avec patio, de plain-pied.
Enveloppe extérieure : 12 m x 12 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Pièces :
- Entrée : 5 m²
- Séjour : 30 m²
- Cuisine : 13 m²
- Chambre parentale : 16 m²
- Chambre 2 : 13 m²
- Chambre 3 : 12 m²
- Salle de bain : 8 m²
- WC : 3 m²
- Dégagement : 12 m²
- Patio : 16 m²
Contraintes : entrée au nord. Séjour au sud. Cuisine ouverte sur le séjour.
Chaque chambre a un accès par le dégagement. Patio central à ciel ouvert. Style marocain."""


def study(text, lang="fr"):
    brief = interpret(text, lang)
    return evaluate(text, brief["rooms"], brief["envelope"], lang, balanced=True)


class ExtendedLayout(unittest.TestCase):
    def accepted(self, text, family, lang="fr"):
        report, plans = study(text, lang)
        self.assertTrue(report["feasible"], report)
        self.assertLessEqual(report["attempts"], MAX_TRIALS)
        self.assertIn(len(plans), (1, 2, 3))
        self.assertEqual(len(plans), len(set(p["id"] for p in plans)))
        for summary, plan in zip(report["variants"], plans, strict=True):
            self.assertEqual(plan["extended"], family)
            self.assertEqual(summary["extended"], family)
            self.assertEqual(summary["metrics"], plan["metrics"])
            self.assertNotIn("geometry", summary)
            self.assertNotIn("polygon", summary["cells"][0])
            self.assertTrue(all(not c["mandatory"] or c["status"] == "applied" for c in plan["requirements"]))
            self.assertFalse(audit(plan))
            self.assertTrue(all(o["clear"] >= 800 for o in plan["openings"] if o["kind"] == "door"))
            for c in plan["cells"]:
                self.assertLessEqual(abs(Polygon(c["polygon"]).area/1e6/c["requested"]-1), .05000001)
        return plans[0]

    def blocked(self, text, lang="fr"):
        report, plans = study(text, lang)
        self.assertEqual((report["token"], report["feasible"], report["variants"], plans), (None, False, [], []))
        self.assertTrue(any(e["severity"] == "critical" and e["suggestion"] for e in report["issues"]))

    def drawing(self, plan):
        doc = ezdxf.read(StringIO(dxf(plan).decode("utf-8")))
        result = doc.audit()
        self.assertFalse(result.errors or result.fixes)
        self.assertEqual(doc.header["$INSUNITS"], 4)
        layers = doc.modelspace().groupby("layer")
        for shape, room in zip(layers["SMK-SURFACES"], plan["cells"], strict=True):
            self.assertTrue(shape.closed)
            self.assertTrue(Polygon(shape.get_points("xy")).equals(Polygon(room["polygon"])))
        self.assertTrue(pdf(plan).startswith(b"%PDF"))
        return layers

    def test_stepped_envelopes_cut_real_walls_and_dimensions(self):
        for text, family, origin, length in [
            (STEPPED, "L", 8000, 3000),
            (STEPPED.replace("de 3 x 2 m", "nord-ouest de 280 x 200 cm"), "L", 0, 2800),
            (STEPPED.replace("en L", "en U").replace(": 18 m²", ": 19 m²"), "U", 4000, 3000),
        ]:
            with self.subTest(family=family, origin=origin):
                plan = self.accepted(text, family)
                layers = self.drawing(plan)
                footprint, inner = envelope_shapes(plan)
                cut = box(origin, 7000, origin+length, 9000)
                self.assertTrue(footprint.equals(box(0, 0, 11000, 9000).difference(cut)))
                self.assertTrue(all(inner.covers(Polygon(c["polygon"])) for c in plan["cells"]))
                walls = union_all([Polygon(s.get_points("xy")) for s in layers["SMK-MURS"]])
                self.assertEqual(walls.intersection(cut).area, 0)
                self.assertTrue(walls.intersects(cut))
                native = {round(obj.get_measurement()) for obj in layers["SMK-COTES"]}
                self.assertTrue({11000, 9000, length, 2000}.issubset(native))
                altered = deepcopy(plan)
                altered["footprint"]["notch_width_mm"] += 150
                self.assertTrue(audit(altered))

    def test_courtyard_is_outside_net_floor_and_has_real_access(self):
        plan = self.accepted(COURT, "patio")
        self.drawing(plan)
        patio = next(c for c in plan["cells"] if c["number"] == plan["courtyard"])
        outdoor = Polygon(patio["polygon"])
        self.assertTrue(outdoor.contains(box(5999, 5999, 6001, 6001)))
        self.assertAlmostEqual(plan["outdoor"], outdoor.area/1e6, delta=.005)
        indoor = sum(c["area_mm2"] for c in plan["cells"] if c["role"] != "patio")
        self.assertAlmostEqual(plan["indoor_area"], indoor/1e6, delta=.005)
        self.assertTrue(any(o["kind"] == "door" and o["sliding"] and o["b"] == patio["number"]
                            and o["clear"] >= 800 for o in plan["openings"]))
        self.assertTrue(any(r["status"] == "review" and not r["mandatory"] for r in plan["requirements"]))
        altered = deepcopy(plan)
        self.assertTrue(any(o["kind"] == "window" and o["b"] == patio["number"] for o in plan["openings"]))
        altered["courtyard"] = 1
        self.assertTrue(audit(altered))

    def test_courtyard_gallery_uses_existing_area_tolerance(self):
        # A proportional area fit leaves the gallery just short of the
        # lower bedroom; varying its allocation must not change the brief.
        from coordination_checks import inspect_plan
        from extended_layout import _rows
        from extended_patio import _options
        from furnishing import dining_valid
        from plan_quality import private_route

        text = COURT.replace("Séjour : 30 m²", "Séjour : 31 m²")
        parsed = interpret(text)
        size = [round(parsed["envelope"][k]*1000)
                for k in ("width", "depth", "wall", "partition")] + [800]
        self.assertFalse(list(_options(_rows(parsed["rooms"]), size)))
        for balanced in (False, True):
            report, plans = evaluate(text, parsed["rooms"], parsed["envelope"], balanced=balanced)
            self.assertTrue(report["feasible"], report)
            self.assertEqual(len(plans), 3)
            expected = {r["name"]: r["area"] for r in parsed["rooms"]}
            for plan in plans:
                for cell in plan["cells"]:
                    target = expected[cell["name"]]
                    self.assertEqual(cell["requested"], target)
                    self.assertLessEqual(abs(Polygon(cell["polygon"]).area/1e6 - target),
                                         target * .05)
                issues, _ = inspect_plan(plan, parsed["program"]["requirements"], "fr")
                self.assertFalse([i for i in issues if i["severity"] == "critical"], issues)
                self.assertTrue(private_route(plan))
                self.assertTrue(dining_valid(plan))

    def test_office_real_furniture_facade_and_reversal(self):
        for facing, side in [("north", 3), ("south", 1)]:
            plan = self.accepted(OFFICE.replace("north", facing), "office", "en")
            items = [obj["kind"] for obj in plan["objects"]]
            self.assertEqual(items.count("desk"), 2)
            self.assertTrue({"meeting_table", "toilet", "basin", "reception_desk", "chair"} <= set(items))
            door = next(o for o in plan["openings"] if o["kind"] == "door" and not o["b"])
            self.assertEqual(door["box"][side], 8500 if facing == "north" else 0)
        self.drawing(plan)

    def test_fitout_requires_open_shell(self):
        text = "Aménagement intérieur.\n"+Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")
        self.accepted(text, "interior")
        self.blocked("Conserver les murs existants. "+text)

    def test_villa_site_and_unmet_requirements(self):
        text = "Villa moderne sur terrain de 300 m².\n"+Path(__file__).with_name("appartement_b.txt").read_text(encoding="utf-8").replace("appartement", "villa")
        self.accepted(text, "villa")
        self.blocked(text.replace("300 m²", "65 m²"))

    def test_ambiguous_unknown_and_infeasible_briefs(self):
        for sub in ["", "Retrait de 3 x 2", "Retrait sud de 3 x 2 m", "Retrait de 12 x 4 m",
                    "Retrait de 3,0001 x 2 m", "Retrait de 3 x 2 m. Retrait de 2 x 2 m",
                    "Retrait de 3 x 2 m sur façade ouest"]:
            with self.subTest(sub=sub):
                self.blocked(STEPPED.replace("Retrait de 3 x 2 m", sub))
        self.blocked(COURT.replace("- Patio : 16 m²", ""))
        self.blocked(COURT.replace("de plain-pied", "sur 2 niveaux"))
        self.blocked(COURT+"\n- Ajouter un ascenseur.")
        self.blocked(OFFICE.replace("north", "west"), "en")
        self.blocked(OFFICE.replace("11.1 m", "6 m"), "en")
