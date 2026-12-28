"""P15. Independent, synthetic comparisons against the actual stepped plans."""
from copy import deepcopy
import unittest

from guide_rules import extract
from regulation_checks import assess
from stepped_levels import propose


FILE = dict(city='Marrakech', zone='Z test', lot='17', phase='1', usage='R+2',
            reference='Plan fictif p. 7', confirmed=True)
CLAUSES = """Hauteur maximale des constructions
11m80, pour les R+2, toutes superstructures comprises.
13,20 m pour les R+2 C, toutes superstructures comprises.
Les cours des lots commerciaux débuteront au 1er étage.
Les encorbellements et saillies seront de 1m pour les voies de 10m,
pour les voies plus larges seront de 1,2m."""


def evidence(kind='R+2'):
    row = dict(number='17',phase='1',page=7,kind=kind)
    return (dict(selected_lot=row),dict(lots=[dict(row,flags=[])],
            rules=extract([dict(page=5,source='text',text=CLAUSES)])))


def item(report, code, index=None):
    return next(r for r in report['checks'] if r['code']==code and r.get('variant')==index)


class RegulationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def floors(shop):
            options = dict(commercial=True,start=1,bedrooms=1,heights=(5.2,2.6,2.6)) if shop else dict(bedrooms=2)
            return [v['floors'] for v in propose(width=8,depth=10,court_width=3,court_depth=4,
                                                 side='right',**options)['variants']]
        cls.home = floors(False)
        cls.shop = floors(True)

    def test_native_height_exact_boundary_per_variant_and_no_mutation(self):
        out,doc = evidence()
        stacks = deepcopy(self.home)
        stacks[1][-1]['height_mm'] += 1
        stacks[2][-1]['height_mm'] -= 1
        before = deepcopy((out,doc,stacks))
        a = assess(FILE,out,stacks,doc,None)
        self.assertEqual([item(a,'height',i)['status'] for i in range(3)],['checked','warning','checked'])
        self.assertIn("11,801 m > 11,8 m",item(a,'height',1)['detail'])
        self.assertIn('p. 5',item(a,'height',2)['source'])
        self.assertEqual((out,doc,stacks),before)
        self.assertEqual(a['status'],'warning')
        self.assertEqual([item(a,'height',i)['blocking'] for i in range(3)], [False,True,False])

    def test_manual_limits_require_specific_confirmation(self):
        dims = dict(max_height=11.799,court_depth=4,court_width=3)
        c = dict(FILE,measurements=dims)
        r = assess(c,{},self.home,None,None)
        self.assertEqual(item(r,'height',0)['status'],'warning')
        self.assertEqual(item(r,'court',0)['status'],'checked')
        for patch in [dict(confirmed=False),dict(confirmed='yes'),dict(zone=' '),dict(reference=''),
                      dict(measurements=dict(dims,max_height=True)),dict(measurements=dict(dims,max_height=float('nan')))]:
            r = assess(dict(c,**patch),{},self.home,None,None)
            self.assertEqual(item(r,'height',0)['status'],'missing' if 'measurements' in patch else 'warning')
            self.assertFalse(r['blocking'])
            self.assertEqual(item(r,'evidence')['status'],'missing')

    def test_ocr_and_conflicting_limits_do_not_select_a_height(self):
        for a in ['ocr','second','manual']:
            out,doc = evidence()
            c = dict(FILE)
            if a=='ocr':
                doc['rules'][0]['read']='ocr'
            elif a=='second':
                doc['rules'].append(dict(doc['rules'][0],page=9,number=16))
            else:
                c['measurements']=dict(max_height=16)
            h = item(assess(c,out,self.home,doc,None),'height',0)
            self.assertEqual(h['status'],'warning')
            self.assertNotIn('≤',h['detail'])
            self.assertEqual(h['blocking'], a=='manual')

    def test_ambiguity_wrong_phase_type_and_survey_halt_comparison(self):
        for issue in ('lot','phase','kind','duplicate','survey'):
            out,doc = evidence()
            c = dict(FILE)
            survey = None
            if issue=='duplicate':
                doc['lots'] *= 2
            elif issue=='survey':
                survey = dict(fields=dict(lot='80'))
            else:
                c['usage' if issue=='kind' else issue]='R+2 C' if issue=='kind' else '12'
            r = assess(c,out,self.home,doc,survey)
            self.assertEqual(r['status'],'warning')
            self.assertTrue(r['blocking'])
            self.assertFalse(any(x['code']=='height' for x in r['checks']))

    def test_commercial_type_and_projection(self):
        out,doc = evidence('R+2 C')
        c = dict(FILE,usage='R+2 C')
        for road,projection in ((9,None),(10,'1 m.'),(11,'1.2 m.')):
            a = assess(dict(c,measurements=dict(road_width=road)),out,self.shop,doc,None,'en')
            self.assertIn('13.2 m ≤ 13.2 m', item(a,'height',0)['detail'])
            self.assertEqual(item(a,'mixed')['status'],'review')
            self.assertEqual(item(a,'court_start',0)['status'],'checked')
            self.assertEqual(item(a,'road',0)['status'],'review')
            if projection:
                self.assertIn(projection,item(a,'road',0)['detail'])
            else:
                self.assertNotIn('→',item(a,'road',0)['detail'])
        self.assertEqual(item(assess(c,out,self.home,doc,None),'usage',0)['status'],'warning')

    def test_court_orientation_and_continuity(self):
        a = assess(dict(FILE,measurements=dict(court_width=4,court_depth=3)),{},self.home,None,None)
        self.assertEqual(item(a,'court',0)['status'],'warning')
        self.assertTrue(item(a,'court',0)['blocking'])
        plans = deepcopy(self.home)
        plans[0][-1]['court_mm']=None
        plans[1][1]['elevation_mm']+=1
        a = assess(FILE,dict(impact_comparison=dict(status='match')),plans,None,dict(fields=dict(court=[3,4])))
        self.assertEqual(item(a,'court',0)['status'],'warning')
        self.assertEqual(item(a,'geometry',1)['status'],'review')
        self.assertEqual(item(a,'court',2)['status'],'checked')

    def test_no_unsourced_checks_and_no_global_approval(self):
        self.assertEqual(assess({}, {}, [], None, None)['status'],'missing')
        r = assess(dict(FILE,note='NRU fictive'),dict(impact_comparison=dict(status='match')),
                   self.home,None,dict(fields=dict(court=[3,4])))
        self.assertEqual(item(r,'height',0)['status'],'missing')
        self.assertNotEqual(r['status'],'checked')

    def test_city_scope_and_catalogue_never_supply_numeric_limits(self):
        for city,status in [('Marrakech','excluded'),('Casablanca','review'),('','excluded')]:
            r=assess(dict(FILE,city=city,source_ids=['21']),{},self.home,None,None)
            self.assertEqual(item(r,'source_21')['status'],status)
            self.assertEqual(item(r,'height',1)['status'],'missing')
        r=assess(dict(FILE,city='Casablanca',source_ids=['21']),{'choices':[dict(climate=dict(city='Marrakech'))]},
                 self.home,None,None)
        self.assertEqual(item(r,'source_21')['status'],'excluded')
        self.assertEqual(item(r,'scope')['status'],'warning')

    def test_contradictory_road_explicitly_suspends_projection(self):
        r,doc = evidence()
        r['choices']=[dict(climate=dict(road_m=11))]
        a=assess(dict(FILE,measurements=dict(road_width=10)),r,self.home,doc,None)
        q=item(a,'road',0)
        self.assertEqual(q['status'],'warning')
        self.assertNotIn('→',q['detail'])

    def test_correct_size_wrong_side(self):
        result=dict(impact_comparison=dict(status='match'))
        survey=dict(fields=dict(court=[3,4],side='left'))
        q=item(assess(FILE,result,self.home,None,survey),'court',0)
        self.assertEqual(q['status'],'warning')
        self.assertIn('opposé',q['detail'])
        self.assertTrue(q['blocking'])

    def test_prior_dialogue_block_reports_duplicate_without_a_selection(self):
        _,doc=evidence()
        doc['lots'] *= 2
        out=dict(rules=[dict(status='blocked')])
        r=assess({},out,[],doc,None)
        self.assertEqual(item(r,'lot')['status'],'warning')

    def test_contradictory_transcription_does_not_masquerade_as_a_pass(self):
        out,doc=evidence()
        result=dict(out,impact_comparison=dict(status='match'))
        survey=dict(fields=dict(court=[3,4]))
        c=dict(FILE,confirmed=False,measurements=dict(court_width=6,max_height=7))
        a=assess(c,result,self.home,doc,survey)
        self.assertFalse(a['blocking'])
        self.assertEqual(item(a,'height',1)['status'],'warning')
        self.assertEqual(item(a,'court',1)['status'],'missing')
        b=assess(dict(c,confirmed=True),result,self.home,doc,survey)
        self.assertTrue(item(b,'height',1)['blocking'])
        self.assertTrue(item(b,'court',1)['blocking'])

    def test_numbers_which_only_appear_on_an_unverified_scan_do_not_block(self):
        c=dict(FILE,measurements=dict(court_width=3,court_depth=4))
        survey=dict(fields=dict(court=[5,5],side='left'))
        q=item(assess(c,{},self.home,None,survey),'court',1)
        self.assertEqual(q['status'],'warning')
        self.assertFalse(q['blocking'])

    def test_confirmed_height_breach_blocks_guide_token_in_both_modes(self):
        import secrets
        import guide_service
        secret=secrets.token_hex()
        for b in (True,False):
            c=dict(FILE,measurements=dict(max_height=11.799))
            payload=dict(text='Maison marocaine R+2 à Marrakech, terrain 8 × 10 m, façade sur rue de 8 m, '
                         'cour 3 × 4 m au fond à droite, séjour moderne, entrée protégée, cuisine fermée, 2 chambres.',
                         answers=[dict(key='use',value='home'),dict(key='section',value='yes')],balanced=b)
            def run(territory):
                return guide_service.evaluate(guide_service.Review(**payload,territory=territory),secret,{'project':'test'})
            ok,stacks=run(dict(c,confirmed=False))
            self.assertTrue(ok['token'])
            self.assertEqual(len(stacks),3)
            blocked,stacks=run(c)
            self.assertTrue(item(blocked['regulation'],'height',0)['blocking'])
            self.assertFalse(stacks or blocked['token'] or blocked['choices'] or blocked['ready'])

    def test_confirmed_cap_still_applies_with_an_unrelated_ocr_uncertainty(self):
        res,doc=evidence()
        doc['rules'][0]['read']='ocr'
        for supplied,blocked in [(10,True),(13,False)]:
            context=dict(FILE,measurements=dict(max_height=supplied))
            q=item(assess(context,res,self.home,doc,None),'height',1)
            self.assertEqual(q['status'],'warning')
            self.assertEqual(q['blocking'],blocked)
