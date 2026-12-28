"""Synthetic end-to-end P23 build gate. No account, external service or lot file."""
from io import BytesIO, StringIO
import json
import os
import re
from secrets import token_hex
from zipfile import ZipFile

import ezdxf
from reportlab.pdfgen import canvas

import guide_service as service
from plan_circulation import walkable, links
from studio_sheets import scene
from verify_building21 import BRIEF
from verify_sheets22 import audit
from verify_stairs20 import require


def fixture():
    data = BytesIO()
    c = canvas.Canvas(data)
    for page in ([
        "Hauteur maximale des constructions",
        "10m50, pour les R+2, toutes superstructures comprises.",
        "13m00, pour les R+2 commerciaux, toutes superstructures comprises.",
        "Les terrasses des lots en R+2 seront accessibles avec cage d'escalier et",
        "une buanderie de 9 m2, d'une hauteur totale de 2m80.",
        "Les cours sont implantées selon le plan d'impact."],
        ["Tranche 2", "Lot 35 de 80 m² R+2", "Lot 36 de 80 m² R+2 C"]):
        for i, line in enumerate(page):
            c.drawString(20, 790-24*i, line)
        c.showPage()
    c.save()
    return data.getvalue()


def study(document, balanced=False, **extra):
    answers = [dict(key=k, value=v) for k, v in (
        ("lot","35"), ("line","yes"), ("impact","draft"), ("privacy","no"), ("section","yes"))]
    return service.Review(document=document, text=BRIEF, balanced=balanced, stair_kind="l",
                          answers=answers, **extra)


def measure(stacks, report):
    require(len(stacks)==3, "Missing option")
    routes, spans = set(), set()
    tables = beds = 0
    for i, stack in enumerate(stacks):
        record = report["choices"][i]["height_check"]
        require(record["total_mm"]==10480 and record["limit_mm"]=="10500" and
                record["remaining_mm"]=="20", "Height evidence")
        require([p["elevation_mm"] for p in stack]==[0,2560,5120,7680] and
                [p["height_mm"] for p in stack]==[2560]*3+[2800], "Roof levels")
        review = report["choices"][i]["coordination"]
        require(review["risers"]==16 and review["rise_mm"]==160 and
                review["going_mm"]==280, "Stair")
        spans.add((review["width_mm"],review["depth_mm"]))
        for j,p in enumerate(stack):
            require(list(p["court_mm"])==[5000,6000,8000,10000], "Court")
            d = scene(p)
            require(d.scale==50 and not d.callouts, "Room label or paper scale")
            objects = [o["kind"] for o in d.plan["objects"]]
            if j==0:
                require("coffee_table" in objects and "dining_table" in objects, "Table")
                tables+=1
                network = walkable(d.plan)
                require(network==links(d.plan), "Obstructed link")
                routes.add(network)
            if j in (1,2):
                beds+=objects.count("bed")
                require(objects.count("nightstand")>=objects.count("bed"), "Bedside")
                require({"MONTÉE","DESCENTE"}<={txt for _,txt,*_ in d.texts+d.vertical}, "Direction")
    require(len(routes)==3 and beds==9, "Access or bedroom count")
    return routes, spans, dict(variants=len(stacks), tables=tables, beds=beds, routes=len(routes),
                               margin_mm=20, total_mm=10480, flights=len(spans))


def verify_zip(data, stack):
    counts = audit(data, stack)
    with ZipFile(BytesIO(data)) as z:
        require(json.loads(z.read("Manifeste.json"))["height_check"]["total_mm"]==10480, "Manifest")
        for name in z.namelist():
            if name.endswith(".dxf"):
                require(b"10,48 m" in z.read(name) and b"10,50 m" in z.read(name), "DXF height")
        section = ezdxf.read(StringIO(z.read("Coupe.dxf").decode()))
        dims = [round(d.get_measurement()) for d in section.modelspace().query("DIMENSION")]
        require(dims.count(2560)==3 and 2800 in dims and 10480 in dims and 11800 not in dims, "DXF section")
    return counts


def run():
    rev = os.environ.get("SMK_P15_BENCH", "plates:local")
    require(re.fullmatch("plates:(local|[a-f0-9]{40})",rev), "Revision")
    key, scope = token_hex(), dict(project_id="synthetic", owner_id="test")
    doc = service.document(fixture(),key,scope)["document"]
    all_routes, all_spans = set(), set()
    for mode in ("standard","balanced"):
        request = study(doc,mode=="balanced")
        review, designs = service.evaluate(request,key,scope)
        routes, spans, metrics = measure(designs,review)
        all_routes.update(routes)
        all_spans.update(spans)
        signed = service.Choice(**request.model_dump(), index=0, confirmed=True, token=review["token"])
        for style in ("presentation","technique"):
            signed = signed.model_copy(update={"sheet_style":style})
            view = service.serve(signed,key,scope,"preview")
            require(view.get("sheet_style")==style and len(view["floors"])==4 and
                    all("10,48 m" in p["svg"] for p in view["floors"]) and
                    "10,48 m" in view["section_svg"], "SVG height")
        data = service.serve(signed,key,scope,"building")
        metrics.update(verify_zip(data,designs[0]))
        check = service.serve(signed,key,scope,"check",data)
        require(check["ok"] and len(check["levels"])==4, "DXF readback")
        print("SMK-P23",json.dumps(dict(revision=rev,mode=mode,returned=4,**metrics),separators=(",",":")),flush=True)
    require(len(all_routes)==6 and len(all_spans)==3, "Cross-mode diversity")
    print("SMK-P23",json.dumps(dict(revision=rev,routes=len(all_routes),flights=len(all_spans))),flush=True)


if __name__=="__main__":
    run()
