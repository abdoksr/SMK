"""Offline tests for P12 follow-up instructions and lot plan evidence."""
import unittest
import guide
from guide_revision import parse_change, InvalidReply

BRIEF = "logement résidentiel R+2 avec cour au fond à gauche de 3 x 4 m. Terrain : 8 x 10 m"
ANSWERS = [dict(key=k,value=v) for k,v in [("street","8"),("side","left"),("rooms","3"),("section","yes")]]
MATCH = dict(fields=dict(size=[8,10],court=[3,4],side="left"), conflicts=[], warnings=[],warnings_en=[])

class GuidedRevisions(unittest.TestCase):
    def test_recognises_full_clauses_and_rejects_unhandled(self):
        cases = [
            ("Je veux deux chambres", {"rooms":"2"}),
            ("Déplacer la cour au fond à droite", {"side":"right"}),
            ("Réduis la cour à 3 x 3 m", {"court":"3 × 3 m"}),
            ("Terrain : 8 m sur 10 m", {"site":"8 × 10 m"}),
            ("façade sur rue de 10 m", {"street":"10"}),
            ("4 chambres et cour 3 × 4 m au fond à droite", {"rooms":"4","court":"3 × 4 m","side":"right"}),
        ]
        for clause,expected in cases:
            self.assertEqual(parse_change(clause), expected)
        for clause in ["3 chambres et un garage","2 chambres et 4 chambres","cour 0 x 3 m","4 chambres dont une au RDC"]:
            with self.assertRaises(InvalidReply):
                parse_change(clause)

    def test_changes_rooms_and_keeps_geometry_requires_reapproval(self):
        for balanced in (True,False):
            adj,replayed = guide.revision(BRIEF, ANSWERS, {}, "Je veux deux chambres", None,"fr",balanced)
            self.assertEqual(adj, {"rooms":"2"})
            self.assertEqual([a["key"] for a in replayed], ["street","side"])
            result,plans = guide.Conversation(BRIEF,replayed,None,"fr",balanced,adjustments=adj).run()
            self.assertEqual(result["question"]["key"],"section")
            self.assertFalse(result["ready"] or plans)
            self.assertIn("2 chambre(s)", " ".join(result["summary"]))

    def test_relative_bedroom_change_uses_existing_confirmed_count(self):
        adj,replayed = guide.revision(BRIEF,ANSWERS,{},"Rajoute une chambre",None,"fr",False)
        self.assertEqual(adj["rooms"],"4")
        self.assertNotIn("section",[a["key"] for a in replayed])
        with self.assertRaises(InvalidReply):
            parse_change("ajoute une chambre")

    def test_change_court_with_conflicting_impact(self):
        answers = ANSWERS[:2]+[dict(key="impact_source",value="yes")]+ANSWERS[2:]
        adj,replayed = guide.revision(BRIEF,answers,{},"cour 4x4",None,"fr",False,impact=MATCH)
        result,plans = guide.Conversation(BRIEF,replayed,None,"fr",False,impact=MATCH,adjustments=adj).run()
        self.assertEqual(adj["rooms"],"3")
        self.assertEqual(result["impact_comparison"]["status"],"conflict")
        self.assertFalse(plans or result["ready"])
        self.assertFalse(any(a["key"]=="impact_source" for a in replayed))

    def test_change_corner_and_keep_bedrooms_without_document(self):
        adj,replayed = guide.revision(BRIEF, ANSWERS, {}, "cour au fond à droite",None,"fr",False)
        result,plans = guide.Conversation(BRIEF,replayed,None,"fr",False,adjustments=adj).run()
        self.assertEqual(result["question"]["key"],"section")
        self.assertFalse(plans)
        self.assertIn("Au fond à droite", " ".join(result["summary"]))
        self.assertIn("3 chambre(s)", " ".join(result["summary"]))

    def test_existing_unsupported_instruction_never_lost(self):
        adj,replayed = guide.revision(BRIEF+" avec garage",ANSWERS,{},"2 chambres",None,"fr",False)
        result,plans = guide.Conversation(BRIEF+" avec garage",replayed,None,"fr",False,adjustments=adj).run()
        self.assertFalse(plans or result["ready"])
        self.assertIn("hors du gabarit", " ".join(result["warnings"]))

    def test_impact_matches_but_source_confirmation_is_required(self):
        result,plans = guide.Conversation(BRIEF,ANSWERS[:2],None,"fr",False,impact=MATCH).run()
        self.assertEqual(result["question"]["key"],"impact_source")
        self.assertEqual(result["impact_comparison"]["status"],"match")
        self.assertFalse(plans)
        result,plans = guide.Conversation(BRIEF,ANSWERS[:2]+[dict(key="impact_source",value="no")],
                                         None,"fr",False,impact=MATCH).run()
        self.assertFalse(plans or result["ready"])

if __name__=="__main__": unittest.main()
