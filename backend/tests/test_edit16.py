"""Revisions must keep the selected layout and never inherit approval."""
import io
import unittest
import ezdxf
from fastapi import HTTPException
import guide_service as api
from guide_revision import InvalidReply, parse_change
from verify_edits16 import EDITS, TEXT, REPLIES, trial


class Changes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body = api.Review(text=TEXT, answers=REPLIES)
        cls.before, cls.plans = api.evaluate(cls.body, "synthetic", {})

    def test_selected_delta_confirmation_and_exports(self):
        for i in (0,1,2):
            with self.subTest(variant=i):
                body, report, plans = trial(False,*EDITS[i],self.plans)
                data = dict(**body.model_dump(),confirmed=True,index=i)
                stale = api.Choice(**data,token=self.before['token'])
                with self.assertRaises(HTTPException) as exc:
                    api.serve(stale,'synthetic',{},'preview')
                self.assertEqual(exc.exception.status_code,409)
                if i!=1:
                    continue
                choice = api.Choice(**data,token=report['token'])
                self.assertTrue(api.serve(choice,'synthetic',{},'pdf').startswith(b'%PDF'))
                dxf = ezdxf.read(io.StringIO(api.serve(choice,'synthetic',{},'dxf').decode('utf8')))
                self.assertEqual(dxf.header['$INSUNITS'],4)
                self.assertFalse(dxf.audit().errors)
                self.assertAlmostEqual(report["choices"][i]["measures"]["salon_m2"],
                                       self.before["choices"][i]["measures"]["salon_m2"]+4,delta=.01)

    def test_unavailable_target_and_moved_stair_do_not_get_a_receipt(self):
        for changes in ({"salon_m2":"200"}, {"lock_stair":"10,10,20,20"},
                        {"lock_court":"0,7100,3000,12000"},{"lock_rooms":"2"}):
            body=api.Review(text=TEXT,answers=REPLIES,adjustments=changes)
            response,plans=api.evaluate(body,"synthetic",{})
            self.assertFalse(response['ready'] or plans or response.get("token"))
            self.assertTrue(response['warnings'])

    def test_compound_ambiguous_and_unknown_changes_rejected(self):
        for msg in ("Garde les trois chambres et ajoute une chambre",
                    "Garde la cour à droite","Garde les 2 chambres",
                    "Agrandis le salon de 2 m² et supprime le patio",
                    "Déplace l’escalier vers le nord","Réduis le salon de 100 m²"):
            with self.subTest(message=msg), self.assertRaises(HTTPException) as exc:
                api.revise(api.Revision(**self.body.model_dump(),change=msg),"synthetic",{})
            self.assertEqual(exc.exception.status_code,422)

    def test_keep_two_elements_and_check_anchor(self):
        from residential_edit import snapshot
        baseline = snapshot(self.plans[2])
        item = parse_change("Garde la cour et l’escalier",3,baseline)
        self.assertEqual(item['lock_stair'],baseline['stair'])
        self.assertEqual(item['lock_court'],baseline['court'])
        with self.assertRaises(InvalidReply):
            parse_change("Agrandis le salon de 5 m²")
        self.assertTrue(any(c['measures']['preferred'] for c in self.before["choices"]))
