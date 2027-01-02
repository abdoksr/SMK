"""Reproducible fault injection. Mutate only copies of the synthetic R+2 drawing."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json
from fastapi import HTTPException
import audit_openings, bim_geometry, level_exchange, level_review, studio86, studio_cad


def _damage(plans, name):
    fs = deepcopy(plans)
    p = fs[0]
    k = 2+sum(o["kind"]!="open" for o in p["openings"])
    if name.startswith("dimension_"):
        idx = {"envelope":0,"door":2,"anchor":2,"room":k,"axis":k+1,"stair":-1}
        label = name.split("_")[1]
        if label == "extra":
            p["dimensions"].append(p["dimensions"][-1])
        elif label == "missing":
            p["dimensions"].pop()
        else:
            i=idx[label]
            row=list(p["dimensions"][i])
            if label == "anchor":
                row[1]+=40
                row[2]+=40
            elif label == "axis":
                row[0]=1-row[0]
            else:
                row[2]+=10
            p["dimensions"][i]=row
    elif name=="room_area":
        p["cells"][0]["area"]+=.52
    elif name=="usable":
        p["usable_area"]-=1
    elif name=="object_overlap":
        src=next(o for o in p["objects"] if o["kind"]=="sofa")
        next(o for o in p["objects"] if o["kind"]=="table")["polygon"]=deepcopy(src["polygon"])
    elif name=="wrong_room":
        next(o for o in p["objects"] if o["kind"]=="desk")["cell"]=1
    elif name=="leaf_collision":
        op=next(o for o in p["openings"] if o["kind"]=="door" and o["a"]==2)
        x,y=op["swing"][0]
        m=1 if op["swing"][1][0]>x else -1
        n=1 if op["swing"][-1][1]>y else -1
        next(o for o in p["objects"] if o["kind"]=="table")["polygon"]=[
            (x+a*m,y+b*n) for a,b in [(50,50),(350,50),(350,350),(50,350)]]
    else:
        raise AssertionError(name)
    return fs


def _zip(members):
    buf=BytesIO()
    with ZipFile(buf,"w",compression=ZIP_DEFLATED) as z:
        for name,value in members.items():
            z.writestr(name,value)
    return buf.getvalue()


def bench(plans, include_dxf=True):
    level_review.validate_stack(plans)
    report=audit_openings.require(plans)
    elements=bim_geometry.scene(plans)["elements"]
    audit_openings.compare_scene(report,elements)
    hits={}
    for name in ("dimension_envelope","dimension_door","dimension_anchor","dimension_room","dimension_axis",
                 "dimension_stair","dimension_extra","dimension_missing","room_area","usable",
                 "object_overlap","wrong_room","leaf_collision"):
        sample=_damage(plans,name)
        try:
            level_review.validate_stack(sample)
        except ValueError:
            hits[name]=True
        else:
            hits[name]=False
    for kind in ("door","window"):
        for attr in ("height","z","operation"):
            altered=deepcopy(elements)
            obj=next(o for o in altered if o["kind"]==kind)
            obj[attr]="INVALID" if attr=="operation" else obj[attr]+60
            try:
                audit_openings.compare_scene(report,altered)
            except ValueError:
                hits[kind+"_"+attr]=True
            else:
                hits[kind+"_"+attr]=False
    if include_dxf:
        tech={n:studio_cad.dxf(p,"fr","technique") for p,n in zip(plans,level_exchange._paths(plans))}
        extra={"Presentation/"+n:studio_cad.dxf(p,"fr","presentation") for p,n in zip(plans,tech)}
        for members in (tech,{**tech,**extra}):
            assert level_exchange.exchange(plans,"fr",_zip(members))["ok"]
        for name,src in (("technique",tech),("presentation",extra)):
            first,second,*_=src
            try:
                hits["swapped_"+name]=not level_exchange.exchange(plans,"fr",_zip({**tech,**extra,first:src[second]}))["ok"]
            except HTTPException as e:
                if e.status_code!=422:
                    raise
                hits["swapped_"+name]=True
    return dict(detected=sum(hits.values()),total=len(hits),details=hits)


if __name__=="__main__":
    text=Path(__file__).with_name("tests").joinpath("levels2.txt").read_text(encoding="utf-8")
    print(json.dumps(bench(studio86.generate(text)["floors"]),indent=2))
