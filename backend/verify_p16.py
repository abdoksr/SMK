"""P16 product acceptance. No network, database or user input required.
The 60 historical briefs and scoring function remain in verify_p14.
The 30 extensions are positive requests: a safe refusal is still a miss.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
from collections import Counter
import json
from time import perf_counter
from shapely import Polygon, box, union_all
from verify_p14 import links
from verify_p13 import sedari

@dataclass(frozen=True)
class Request:
    key: str
    w: float
    d: float
    beds: int
    level: int
    space: str
    shop: bool
    side: str
    text: str


def homes():
    groups = {
        'H':[(9,11,3),(10,12,4),(11,12,5),(12,13,4),(10,11,3),(12,12,5)],
        'B':[(10,12,3),(11,12,4),(12,13,2),(11,13,3),(12,12,4),(13,13,3)],
        'P':[(12,13,3),(11,13,2),(13,14,3),(12,14,4),(13,15,3),(12,13,4)],
        'M':[(11,12,2),(12,12,1),(13,12,2),(12,13,2),(11,11,1),(13,13,2)],
        'A':[(9,11,3),(10,12,2),(11,12,3),(12,12,4)],
        'I':[(11,12,3),(12,13,3)]}
    for group, points in groups.items():
        for i,(w,d,beds) in enumerate(points,1):
            level=3 if group in 'HB' or group=='P' and i>4 else 2
            shop=group in 'BM'
            side='center' if group=='P' else ('right' if i%2 else 'left')
            court='patio central de 3 × 3 m' if group=='P' else 'cour de 3 × 4 m au fond à '+('droite' if i%2 else 'gauche')
            extra={'A':"terrain d’angle, fenêtre sur la deuxième rue à "+('gauche' if i%2 else 'droite'),
                   'M':"garage simple et commerce au RDC avec accès séparés",
                   'I':"terrain trapézoïdal, limite latérale droite oblique, fond de "+str(w-2)+" m",
                   'B':"commerce au RDC"}.get(group,'habitation')
            salon="salon marocain" if i%2 else "séjour moderne"
            kitchen="cuisine ouverte" if i%3==0 else "cuisine fermée"
            text=(f"Maison marocaine R+{level}, terrain {w} × {d} m, {court}, "
                  f"{extra}, {beds} chambres, {salon}, {kitchen}.")
            yield Request(f'{group}{i:02}',w,d,beds,level,group,shop,side,text)

CASES=tuple(homes())
DIGEST=sha256(json.dumps([asdict(r) for r in CASES],sort_keys=True).encode()).hexdigest()


def inspect(c, stack):
    if len(stack)!=c.level+2:
        return 'niveaux'
    w,d=round(c.w*1000),round(c.d*1000)
    plot=box(0,0,w,d) if c.space!='I' else Polygon([(0,0),(w,0),(w-2000,d),(0,d)])
    g=stack[0]
    roles=Counter(z['role'] for p in stack for z in p['cells'])
    if roles['bedroom']!=c.beds or not roles['living'] or not roles['kitchen']:
        return 'programme'
    if len({tuple(p['level']['stairs']['box']) for p in stack})!=1:
        return 'escalier décalé'
    if ('entry','street') not in links(g) or c.shop != (('retail','street') in links(g)):
        return 'accès rue'
    if c.space=='M':
        if ('garage','street') not in links(g) or ('garage','retail') in links(g):
            return 'accès distincts'
        cars=[Polygon(o['polygon']) for o in g['objects'] if o['kind']=='car']
        garages=[Polygon(z['polygon']) for z in g['cells'] if z['role']=='garage']
        if len(cars)!=1 or len(garages)!=1 or not garages[0].covers(cars[0]) or cars[0].area<6e6:
            return 'voiture'
    if c.space=='A' and not any(o['kind']=='window' and 0 in (o['a'],o['b']) and
        (o['box'][0]==0 if c.side=='right' else o['box'][2]==w) for p in stack[:-1] for o in p['openings']):
        return 'seconde façade absente'
    x=0 if c.side=='left' else w-3000
    well=box(x,d-4000,x+3000,d)
    if c.space=='P':
        well=box(*g['court_mm']) if g.get('court_mm') else None
        if well is None or not plot.contains_properly(well) or well.area!=9000000 or well.length!=12000:
            return 'patio intérieur'
    elevation=0
    for i,p in enumerate(stack):
        if elevation!=p['elevation_mm'] or p['height_mm']<=0:
            return 'coupe'
        elevation+=p['height_mm']
        parts=[Polygon(r['polygon']) for r in p['cells']]
        parts.extend(Polygon(x) for layer in ('walls','partitions') for x in p['geometry'][layer])
        for o in p['openings']:
            if o['kind']!='open':
                parts.append(box(*o['box']))
            if o['kind']=='door' and not 800<=o['clear']<=max(o['box'][2]-o['box'][0],o['box'][3]-o['box'][1])-100:
                return 'passage'
        zone=plot if i==0 and c.shop else plot.difference(well)
        if not union_all(parts).equals(zone) or sum(s.area for s in parts)!=zone.area:
            return 'contour ou recouvrement'
        if any(z['severity']=='critical' for z in p.get('issues',[])):
            return 'conflit'
        if any(r['role']=='living' for r in p['cells']):
            sofas=[Polygon(o['polygon']) for o in p['objects'] if o['kind']=='sofa']
            if not sofas or sedari(sofas)!=('salon marocain' in c.text):
                return 'salon'
            rooms={r['number']:r['role'] for r in p['cells']}
            joined=any(o['kind']=='open' and {rooms.get(o['a']),rooms.get(o['b'])}=={'living','kitchen'} for o in p['openings'])
            if joined!=('cuisine ouverte' in c.text):
                return 'cuisine'
    return ''


def run(c, balanced):
    import guide_service as api
    now=perf_counter()
    error=''
    plans=[]
    try:
        turns=[]
        answers=dict(street=str(c.w),side=c.side,section='yes',use='shop' if c.shop else 'home',
                     rooms=str(c.beds),privacy='no')
        for _ in range(16):
            req=api.Review(text=c.text,answers=turns,balanced=balanced)
            result,plans=api.evaluate(req,'synthetic',{'project_id':'acceptance'})
            if not result.get('question'):
                break
            key=result['question']['key']
            turns.append(dict(key=key,value=answers[key]))
        if not result['ready'] or not result.get('token') or len(plans)!=3:
            error=' '.join(result.get('warnings',[])[-1:])[:170] or 'trois variantes requises'
        else:
            forms=set()
            for p in plans:
                error=inspect(c,p)
                if error:
                    break
                forms.add(tuple((z['role'],tuple(map(tuple,z['polygon']))) for s in p for z in s['cells']))
            if not error and len(forms)!=3:
                error='variantes identiques'
    except Exception as ex:
        error=type(ex).__name__+' '+str(ex)[:90]
    return dict(case=c.key,mode='balanced' if balanced else 'standard',passed=int(not error),
                variants=len(plans),target='plan',ground_networks=len({links(s[0]) for s in plans}),
                seconds=round(perf_counter()-now,3),reason=error,corpus=DIGEST)


def extra():
    for balanced in (False,True):
        for c in CASES:
            yield run(c,balanced)


if __name__=="__main__":
    for row in extra():
        print(json.dumps(row,ensure_ascii=False),flush=True)


def housing():
    from verify_p15 import housing as historical
    yield from historical()
    yield from extra()


def document(key, data, balanced):
    """Preserve the original page test. Also read two consecutive pages
    via the cursor, including OCR continuation. Never persist source text.
    """
    import regulation_catalog as catalog
    import verify_p15
    row = verify_p15.document(key, data, balanced)
    page = row['page']
    started = perf_counter()
    batches = list(catalog.progressive(data, page, 2, "ara" if key == "04" else "fra"))
    pages = [p for part in batches for p in part['pages']]
    records = []
    for p in pages:
        signals, rows = p['signals'], p['rows']
        text = p['text']
        records.append(dict(page=p['page'], source=p['source'], chars=len(text.strip()),
                            hints=len(signals), rows=len(rows),
                            trace=all(text.startswith(r['excerpt'],r['offset']) and not r['verified'] for r in rows)
                            and all(text.startswith(s['reference'],s['offset']) and s['excerpt'] in text
                                    and not s['verified'] for s in signals)))
    row.update(pages=records, pair=([p['page'] for p in pages]==[page,page+1] and
               all(part['fingerprint']==sha256(data).hexdigest() for part in batches) and
               all(p['chars']>100 and p['trace'] for p in records)),
               progressive_seconds=round(perf_counter()-started,2))
    return row
