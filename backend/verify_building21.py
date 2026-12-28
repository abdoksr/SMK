"""Offline synthetic acceptance run in the preproduction build only."""
import json
import os
import re
from secrets import token_hex

from fastapi import HTTPException
from shapely import Polygon, box
import guide_service as service
from verify_stairs20 import exercise as workshop, require
from verify_exchange21 import exercise as exchange
from verify_rules21 import details, exercise as rules

BRIEF = ("Maison marocaine R+2 à Marrakech sur terrain de 8 × 10 m, façade sur rue de 8 m, "
         "cour de 3 × 4 m au fond à droite, 3 chambres, salon moderne et cuisine ouverte.")
ANSWERS = [dict(key=k,value=v) for k,v in (("use","home"),("privacy","no"),("section","yes"))]


def study(balanced, **options):
    return service.Review(text=BRIEF, answers=ANSWERS, balanced=balanced, **options)


def inspect(stack):
    require(len(stack)==4 and [p["elevation_mm"] for p in stack]==[0,3000,6000,9000], "Floors")
    wet=[]
    count=0
    for i,p in enumerate(stack):
        s=p["level"]["stairs"]
        require(s["kind"]=="l" and len(s["steps"])==17 and s["risers"]==18 and
                s["going_mm"]==280 and s["flight_width_mm"]==1000,"Stair bounds")
        require((s["down"],s["up"])==(i>0,i<3),"Direction")
        require(list(p["court_mm"])==[5000,6000,8000,10000],"Court")
        court=box(*p["court_mm"])
        for c in p["cells"]:
            poly=Polygon(c["polygon"])
            require(poly.is_valid and not poly.intersection(court).area, "Court crossing")
            if c["role"]=="bedroom":
                count+=1
            if c["role"] in ("wc","laundry"):
                wet.append(poly)
            if c["role"]=="stairs":
                require(poly.area==5480000 and (not i or Polygon(s["opening_polygon"]).equals(poly)),"Void")
    require(count==3 and len(wet)==4 and wet[0].equals(wet[1]) and wet[0].equals(wet[2])
            and wet[0].intersection(wet[-1]).area>0, "Rooms and services")


def project(balanced):
    key,scope=token_hex(),dict(project_id="synthetic",owner_id="local")
    proposal=study(balanced,stair_kind="l")
    result,variants=service.evaluate(proposal,key,scope)
    require(len(variants)==3,"L proposal count")
    for plan in variants:
        inspect(plan)
    report=result["choices"][0]["coordination"]
    require(not report["beams_checked"] and report["clearance_mm"]==2620,"Beam status")
    accepted=service.Choice(**proposal.model_dump(),token=result["token"],index=0,confirmed=True)
    preview=service.serve(accepted,key,scope,"preview")
    require(len(preview["floors"])==4 and "COUPE DÉVELOPPÉE" in preview["section_svg"],"Preview")
    beam=dict(level=1,x=420,y=6400,right=750,top=6850,drop=350)
    try:
        service.evaluate(study(balanced,stair_kind="l",beams=[beam]),key,scope)
    except HTTPException as error:
        require(error.status_code==422 and "Poutre" in error.detail,"Beam message")
    else:
        raise ValueError("Beam not detected")
    verified=exchange(variants[0])
    require(verified["returned_dxf"]==4 and verified["rejected_offsets"]==15,"CAD")
    return dict(variants=len(variants),levels=sum(map(len,variants)),headroom=report["clearance_mm"],
                beam_rejected=True,**verified)


def run():
    rev=os.environ.get("SMK_P15_BENCH","building:local")
    require(re.fullmatch("building:(local|[a-f0-9]{40})",rev),"Missing preproduction reference")
    corpus=workshop(all_exports=True)
    safety=rules()
    require(not safety["rules"]["failures"],"PDF evidence")
    for mode,counts in corpus["modes"].items():
        require(not counts["failures"] and counts["pairs"]==counts["checked"],"P20 workshop")
        balanced=mode=="balanced"
        permitted=details(balanced)
        withheld=details(balanced,strict=True)
        require(permitted["passed"] and withheld["passed"],"Local threshold")
        metrics=dict(revision=rev,mode=mode,workshop=counts["passed"],pairs=counts["pairs"],
                     pdf_rules=safety["rules"]["passed"],compared=permitted["measured"],
                     blocked=withheld["blocked"],i01=safety["i01"][mode]["historical_passed"],
                     **project(balanced))
        print("SMK-P21",json.dumps(metrics,separators=(",",":")),flush=True)


if __name__=="__main__":
    run()
