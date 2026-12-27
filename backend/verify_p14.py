"""Frozen comparison of the guided service. Use --backend to evaluate another checkout.
No account, network, project, database or paid service. Do not log prompts in staging.
"""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import sys
from time import perf_counter

from shapely import Polygon, box, union_all
from habitat_cases import CASES, DIGEST, ORIGINAL
from verify_p13 import study, assess, sedari


def links(p):
    by_id = {c["number"]:c["role"] for c in p["cells"]}
    def role(i,o):
        return by_id[i] if i else ("street" if o["box"][1]==0 else "court")
    return frozenset(tuple(sorted((role(o["a"],o),role(o["b"],o)))) for o in p["openings"]
                     if o["kind"] in ("open","door"))


def compare_document(c):
    # Anonymous output of a lot reader. The rules themselves go through the existing extractor.
    from guide_rules import extract
    rules = extract([dict(page=2, source="text", text=(
        "Hauteur maximale des constructions 11m20, pour les R+2, toutes superstructures comprises. "
        "Les terrasses des lots en R+2 seront accessibles, avec cage d'escalier et une buanderie de 9 m2, "
        "d'une hauteur totale de 2m80. Les cours sont implantées selon le plan d'impact."))])
    return dict(lots=[dict(number="17",area=c.w*c.d,kind="R+2",phase="1",source="text",evidence="Lot fictif",
                            page=1,box=None,flags=[])],rules=rules,warnings=[],warnings_en=[])


def converse(guide,c,b):
    if c.key.startswith("D") and int(c.key[1:])<=9:
        return study(guide,ORIGINAL[int(c.key[1:])-1],b)
    data = compare_document(c) if c.document else None
    turns = []
    support = dict(street=str(c.w),side=c.side,use=c.use,section="yes",privacy="no",
                   rooms=str(c.beds),line="yes",impact="draft",garage=str(c.garage),units=c.units)
    if c.refuse:
        support.update(reception="modern",kitchen="open")
    for _ in range(17):
        r,plans=guide.Conversation(c.text,turns,data,"fr",b).run()
        if not r["question"]:
            return r,plans,{a["key"] for a in turns}
        key=r["question"]["key"]
        if key not in support or any(a["key"]==key for a in turns):
            raise ValueError("Question inattendue "+key)
        turns.append(dict(key=key,value=support[key]))
    raise ValueError("Dialogue sans fin")


def geometry(c,stack,summary):
    if len(stack)!=4:
        yield "niveaux"
        return
    w,d=round(1000*c.w),round(1000*c.d)
    a,b=(round(1000*x) for x in c.court)
    x=0 if c.side=="left" else w-a
    plot=box(0,0,w,d)
    well=box(x,d-b,x+a,d)
    ground=stack[0]
    roles = Counter(room["role"] for p in stack for room in p["cells"])
    if roles["bedroom"]!=c.beds:
        yield "chambres"
    if len({tuple(p["level"]["stairs"]["box"]) for p in stack})!=1:
        yield "cage décalée"
    for i,p in enumerate(stack):
        pieces=[Polygon(room["polygon"]) for room in p["cells"]]
        pieces.extend(Polygon(poly) for layer in ("walls","partitions") for poly in p["geometry"][layer])
        for o in p["openings"]:
            if o["kind"]!="open":
                pieces.append(box(*o["box"]))
            if o["kind"]=="door" and not 800<=o["clear"]<=max(o["box"][2]-o["box"][0],o["box"][3]-o["box"][1])-100:
                yield "passage libre"
        expected=plot if i==0 and (c.garage or c.use=="shop") else plot.difference(well)
        if not union_all(pieces).equals(expected) or sum(z.area for z in pieces)!=expected.area:
            yield "emprise ou recouvrement"
        if any(q["severity"]=="critical" for q in p.get("issues",[])):
            yield "conflit critique"
        if any(r["role"]=="living" for r in p["cells"]):
            seats=[Polygon(o["polygon"]) for o in p["objects"] if o["kind"]=="sofa"]
            if not seats or sedari(seats)!=("salon marocain" in c.text):
                yield "salon"
            access=links(p)
            opened=any(o["kind"]=="open" and {next((z["role"] for z in p["cells"] if z["number"]==i),None)
                       for i in (o["a"],o["b"])}=={"kitchen","living"} for o in p["openings"])
            if "cuisine fermée" in c.text and (opened or not any("kitchen" in l for l in access)):
                yield "cuisine fermée"
            if "cuisine ouverte" in c.text and not opened:
                yield "cuisine ouverte"
            if "semi-ouverte" in c.text and not (opened and 1000<=summary["residential"]["kitchen_opening_mm"]<=1500):
                yield "semi-ouverte"
    if c.garage:
        garage = [Polygon(r["polygon"]) for r in ground["cells"] if r["role"]=="garage"]
        cars = [Polygon(o["polygon"]) for o in ground["objects"] if o["kind"]=="car"]
        gates = [o for o in ground["openings"] if o.get("vehicle_access") and o["box"][1]==0 and not o["b"]]
        if (len(garage)!=1 or len(cars)!=c.garage or sum(o["clear"] for o in gates)<2600*c.garage or
                any(not garage[0].covers(s) or s.area<6000000 for s in cars) or
                sum(s.area for s in cars)!=union_all(cars).area or ("entry","street") not in links(ground)):
            yield "accès ou emprise du garage"
    if c.use=="shop" and not ({("retail","street"),("entry","street")}<=links(ground)):
        yield "accès du commerce"
    if c.units!="family":
        levels=stack[1:3] if c.use=="shop" or c.garage else stack[:3]
        homes=2 if c.units=="duplex" else len(levels)
        groups={p["quality"].get("unit_id") for p in levels}
        if None in groups or len(groups)!=homes:
            yield "identification logements"
        for uid in groups:
            own=[p for p in levels if p["quality"].get("unit_id")==uid]
            if not {"kitchen","living","wc","bedroom"}<={z["role"] for p in own for z in p["cells"]}:
                yield "programme privatif"
        if sum(bool(o.get("unit_access")) for p in stack for o in p["openings"])<homes:
            yield "accès privatif"
    if c.front:
        out=summary.get("climate",{})
        street=sum(o["box"][2]-o["box"][0] for p in stack for o in p["openings"]
                   if o["kind"]=="window" and o["box"][1]==0)
        if not (out.get("city")=="Marrakech" and out.get("frontage")==c.front and
                out.get("boundary_openings")==0 and out.get("street_mm")==street and street>0 and
                out.get("court_m2")==a*b/1e6 and out.get("site_m2")==c.w*c.d and
                out.get("solar") and out["solar"]["altitude_noon_deg"]["summer"]>
                out["solar"]["altitude_noon_deg"]["winter"]>0):
            yield "analyse du site"
        if c.document and (not any(s.get("page")==2 for s in out.get("sources",[])) or
                           stack[-1]["level"]["section"]["top_mm"]>11200):
            yield "source ou hauteur"


def run(guide,c,balanced):
    now=perf_counter()
    reasons=set()
    plans=[]
    groups=0
    try:
        r,plans,keys=converse(guide,c,balanced)
        if c.refuse:
            if (plans or r["ready"] or r.get("token") or r.get("question") or
                    not re.search(c.refuse," ".join(r["warnings"]),re.I)):
                reasons.add("refus manquant ou imprécis")
        else:
            if not r["ready"] or len(plans)!=3 or len(r["choices"])!=3:
                reasons.add(f"{len(plans)}/3 · "+" ".join(r["warnings"][-1:]))
            if c.key.startswith("D") and int(c.key[1:])<=9:
                reasons.update(assess(ORIGINAL[int(c.key[1:])-1],r,plans,keys))
            else:
                for stack,choice in zip(plans,r["choices"]):
                    reasons.update(geometry(c,stack,choice))
            groups=len({links(stack[0]) for stack in plans})
            fingerprints={tuple((z["role"],tuple(map(tuple,z["polygon"]))) for p in stack
                                for z in p["cells"]) for stack in plans}
            if len(fingerprints)!=len(plans):
                reasons.add("géométrie dupliquée")
    except Exception as error:
        reasons.add(type(error).__name__+" "+str(error)[:90])
    return dict(mode="balanced" if balanced else "standard",case=c.key,
                target="refusal" if c.refuse else "plan",passed=int(not reasons),
                variants=len(plans),ground_networks=groups,seconds=round(perf_counter()-now,3),
                reason=" / ".join(sorted(reasons)),corpus=DIGEST)


def summary(rows):
    return dict(passed=sum(r["passed"] for r in rows),total=len(rows),
                plans=sum(r["passed"] for r in rows if r["target"]=="plan"),
                refusals=sum(r["passed"] for r in rows if r["target"]=="refusal"),
                trios=sum(r["ground_networks"]==3 and r["passed"] for r in rows if r["case"]<="D09" and r["case"].startswith("D")),
                failed=",".join(r["case"] for r in rows if not r["passed"]) or "none")


def preview(log):
    import guide
    for b in (False,True):
        rows=[]
        for c in CASES:
            rows.append(run(guide,c,b))
            if len(rows)%12==0:
                log.info("SMK-H14 %s %s %s %s",rows[-1]["mode"],DIGEST[:12],len(rows),
                         " ".join(f"{r['case']}={r['passed']}/{r['variants']}/{r['ground_networks']}" for r in rows[-12:]))
        log.info("SMK-H14 %s %s result %s",rows[-1]["mode"],DIGEST[:12],summary(rows))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--backend",type=Path,default=Path("backend"))
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if not (args.backend/"guide.py").is_file():
        parser.error("missing guide.py")
    sys.path.insert(0,str(args.backend.resolve()))
    import guide
    with args.output.open("x",encoding="utf-8-sig",newline="") as f:
        writer=None
        for balanced in (False,True):
            rows=[]
            for c in CASES:
                row=run(guide,c,balanced)
                rows.append(row)
                if not writer:
                    writer=csv.DictWriter(f,fieldnames=row.keys())
                    writer.writeheader()
                writer.writerow(row)
                f.flush()
            print(row["mode"],summary(rows),flush=True)


if __name__=="__main__":
    main()
