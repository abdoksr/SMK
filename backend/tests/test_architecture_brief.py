"""Deterministic local FR/EN interpretation and schema regressions."""
from pathlib import Path
import unittest

from pydantic import ValidationError

from architecture_brief import Program, interpret, parse_edit, structured_format
from brief_interpreter import analyse


def example(name):
    return Path(__file__).with_name(name + ".txt").read_text(encoding="utf-8")


class ArchitecturalBrief(unittest.TestCase):
    def test_spoken_flat_dimensions_are_not_room_dimensions(self):
        text = ("Je voudrais un T2 de 9 m sur 7,2 m avec une entrée de 4 m², un séjour de 22 m², "
                "une cuisine ouverte de 8 m², une chambre de 12 m², une salle de bain de 5 m², "
                "un WC de 1,5 m² et un dégagement de 3,5 m². L'entrée au nord.")
        for read in (analyse, interpret):
            data = read(text)
            self.assertEqual(data["envelope"], {"width": 9, "depth": 7.2})
            self.assertEqual([r["area"] for r in data["rooms"]], [4, 22, 8, 12, 5, 1.5, 3.5])
        self.assertEqual(interpret(text)["program"]["missing"], ["wall", "partition"])

    def test_dwelling_units_scope_and_ambiguity(self):
        for line in ("Un appartement de 1050 cm sur 8,1 m avec une chambre de 3 x 4 m.",
                     "F3 de 10,5 × 8,1 m. Terrain de 20 m sur 15 m.",
                     "An apartment 10.5 m by 8100 mm with a 4 m by 3 m kitchen."):
            self.assertEqual(analyse(line).get("envelope"), dict(width=10.5, depth=8.1), line)
        for line in ("Un T2 avec une cuisine de 3 m sur 2 m.",
                     "Terrain de 9 m sur 7,2 m pour un T3.", "Chambre T2 de 4 m sur 3 m.",
                     "T3 de 10 x 8 m. Enveloppe de 11 x 8 m.", "T2 de 35 m².",
                     "Un T2 de 9 m sur 7 m ou 8 m sur 8 m."):
            self.assertNotIn("envelope", analyse(line), line)

    def test_preserve_originals(self):
        for name, area, size, count in (
            ("studio", 30, (7, 5), 5),
            ("appartement_76", 76, (11, 8), 4),
            ("appartement_b", 100, (13, 8.5), 9),
        ):
            with self.subTest(name=name):
                brief = example(name)
                result = interpret(brief)
                program = result.pop("program")
                self.assertEqual(result, analyse(brief))
                self.assertEqual(program["missing"], [])
                self.assertEqual(program["levels"], 1)
                self.assertEqual(program["building_type"], "studio" if name == "studio" else "apartment")
                self.assertEqual(sum(r["area"] * r["count"] for r in program["rooms"]), area)
                self.assertEqual(tuple(program["envelope"][k] for k in ("width", "depth")), size)
                rules = program["requirements"]
                self.assertEqual(len(rules), count)
                self.assertEqual([r["id"] for r in rules], [f"R{i+1:02d}" for i in range(count)])
                self.assertFalse(any(r["kind"] == "review" for r in rules))
                self.assertEqual(interpret(brief.replace("\n", "\\\r\n"))["program"], program)

    def test_shared_subject_and_direction(self):
        rules = interpret(example("appartement_b"))["program"]["requirements"]
        self.assertEqual([(r["subject"], r["direction"]) for r in rules if r["kind"] == "orientation"],
                         [("entry", "north"), ("living", "south"), ("master", "south")])
        self.assertEqual([(r["subject"], r["target"]) for r in rules if r["kind"] == "no_access"],
                         [("wc", "living"), ("wc", "kitchen")])
        self.assertIn(("access", "bedroom", "corridor"), [(r["kind"], r["subject"], r["target"]) for r in rules])
        self.assertIn(("window", "bedroom"), [(r["kind"], r["subject"]) for r in rules])

    def test_coordinated_names_and_independent_areas(self):
        examples = (
            ("Salon et salle à manger : 20 m² et chambre parentale 15 m²",
             ["Salon et salle à manger", "chambre parentale"]),
            ("Séjour avec coin nuit et bureau : 18 m² avec salle d’eau et WC : 4 m²",
             ["Séjour avec coin nuit et bureau", "salle d’eau et WC"]),
            ("Living room with sleeping area 18 sqm and bathroom and WC 4 sqm",
             ["Living room with sleeping area", "bathroom and WC"]),
        )
        for text, labels in examples:
            self.assertEqual([r["name"] for r in interpret(text)["rooms"]], labels)
        result = interpret("Cuissine : 5 m² et Chmbre 2 : 10 m²")
        self.assertEqual([r["name"] for r in result["rooms"]], ["Cuisine", "Chambre 2"])
        self.assertIn("Cuissine : 5 m²", result["notes"])

    def test_english_and_wrapped(self):
        brief = ("Single-storey apartment.\nConstraints: entry to the north, large window facing south,"
                 " bathroom reached\nfrom the entry, minimum door width 80 cm.\n"
                 "- Each bedroom has a window and access from the corridor.\n"
                 "- Kitchen open to the living room.")
        program = interpret(brief, "en")["program"]
        self.assertEqual(program["levels"], 1)
        self.assertEqual([r["kind"] for r in program["requirements"]],
                         ["orientation", "orientation", "access", "min_door", "window", "access", "open_to"])
        self.assertEqual(program["requirements"][3]["value_mm"], 800)
        self.assertEqual(program["requirements"][2]["target"], "entry")

    def test_constraints_report_unknown_never_silently_inverted(self):
        result = interpret("Entrée au nord et séjour au sud.\nContraintes : pas de cuisine ouverte sur le séjour, "
                           "aucune fenêtre au nord, porte de 0,85 m minimum, aligner sur la rue.")
        self.assertFalse(result["rooms"])
        rules = result["program"]["requirements"]
        self.assertEqual([r["kind"] for r in rules], ["orientation", "orientation", "review", "review", "min_door", "review"])
        self.assertEqual(rules[4]["value_mm"], 850)
        self.assertEqual(rules[5]["source"], "aligner sur la rue")
        self.assertTrue(all(r["mandatory"] for r in rules))

    def test_conflicts_and_missing(self):
        program = interpret("Maison R+1. Enveloppe : 7 x 5 m. Enveloppe : 8 x 6 m.\n"
                            "Bureau\nContraintes : Les deux chambres sont desservies par le dégagement.")["program"]
        self.assertEqual(program["levels"], 2)
        self.assertEqual(program["missing"], ["width", "depth", "wall", "partition", "area:Bureau"])
        self.assertEqual(program["requirements"][0]["kind"], "review")
        for text in ("", None, "entrée" * 1000):
            self.assertIn("rooms", interpret(text)["program"]["missing"])

    def test_schema_is_closed_and_nullable_fields_required(self):
        fmt = structured_format()
        self.assertTrue(fmt["strict"])
        schema = fmt["schema"]
        for model in (schema, *schema["$defs"].values()):
            self.assertFalse(model["additionalProperties"])
            self.assertEqual(sorted(model["properties"]), sorted(model["required"]))
        program = interpret(example("studio"))["program"]
        self.assertEqual(Program.model_validate(program).model_dump(), program)
        program["requirements"][0]["unsupported"] = True
        with self.assertRaises(ValidationError):
            Program.model_validate(program)

    def test_edit_is_a_proposal(self):
        self.assertEqual(parse_edit("Passe le séjour à 18,5 m²"), dict(action="set_area", name="séjour", area=18.5))
        self.assertEqual(parse_edit("Verrouille la chambre 2"), dict(action="lock", name="chambre 2"))
        self.assertEqual(parse_edit("Unlock the bathroom"), dict(action="unlock", name="bathroom"))
        for edit in ("Supprime le bureau", "Change the kitchen to -10 sqm", "Passe la cuisine à 0 m²"):
            self.assertIsNone(parse_edit(edit))

    def test_access_verbs_and_coordination(self):
        for clause in (
            "Chaque chambre a un accès par le dégagement",
            "Chaque chambre dispose d'un accès depuis le couloir",
            "Les chambres ont chacune un accès par le dégagement",
            "Toutes les chambres doivent être accessibles depuis le couloir",
            "Each bedroom has access from the corridor",
            "All bedrooms must have access via the hallway",
            "Bedrooms are reached through the hallway",
        ):
            with self.subTest(clause=clause):
                items = interpret("Contraintes : " + clause)["program"]["requirements"]
                self.assertEqual([(r["kind"], r["subject"], r["target"]) for r in items],
                                 [("access", "bedroom", "corridor")])
        for line in ("Chaque chambre dispose d’un accès par le couloir et une fenêtre.",
                     "Every bedroom has access to the corridor and a window."):
            items = interpret(line)["program"]["requirements"]
            self.assertEqual([r["kind"] for r in items], ["access", "window"])

    def test_professional_premises_keep_contradictory_constraints(self):
        data = interpret("Cabinet professionnel de 48 m².\nProgramme :\n"
                         "Accueil : 9 m²\nSalle d’attente : 15 m²\nBureau : 24 m²\n"
                         "Contraintes : accueil au nord, cuisine ouverte sur le séjour.")
        self.assertEqual(data["program"]["building_type"], "office")
        self.assertEqual([r["name"] for r in data["rooms"]], ["Accueil", "Salle d’attente", "Bureau"])
        self.assertEqual([(r["kind"], r["subject"]) for r in data["program"]["requirements"]],
                         [("orientation", "reception"), ("open_to", "kitchen")])

    def test_descriptors_have_no_effect_on_dimensions(self):
        data = interpret("Maison contemporaine sur une parcelle de 456,5 m² avec patio central.\n"
                         "Patio : 12 m²\nSéjour : 30 m²\n"
                         "Contraintes : patio central à ciel ouvert. Éviter le vis-à-vis.")
        self.assertNotIn("envelope", data)
        self.assertEqual([r["name"] for r in data["rooms"]], ["Patio", "Séjour"])
        self.assertEqual({(r["kind"], r["subject"]) for r in data["program"]["requirements"]},
                         {("patio", "central"), ("style", "contemporary"), ("site", "456.5"), ("review", None)})
        self.assertEqual(interpret("Maison avec une chambre")["rooms"][0]["name"], "chambre")

    def test_soft_preference_is_explicit_and_local(self):
        for clause in ("Si possible, séjour à l’ouest", "De préférence séjour à l’ouest",
                       "Living room facing west if possible", "Preferably living room to the west"):
            items = interpret("Contraintes : " + clause + ". Entrée au nord. Façade sans vis-à-vis.")["program"]["requirements"]
            self.assertEqual([(r["kind"], r["mandatory"]) for r in items],
                             [("orientation", False), ("orientation", True), ("review", True)])
        items = interpret("Constraints: ideally protect the patio from wind.")["program"]["requirements"]
        self.assertEqual([(r["kind"], r["mandatory"]) for r in items], [("review", False)])
