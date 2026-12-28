"""Opt-in preproduction construction check. Uses only a synthetic two-page PDF."""
import json
import os
import re
from io import BytesIO, StringIO
from secrets import token_hex
from zipfile import ZipFile

import ezdxf
import pypdfium2 as pdfium
from shapely import Polygon

from building_readback import signature
import guide_service as api
from verify_sheets23 import study, fixture, measure, require


def audit(data, stack):
    expected = 2*len(stack)+2
    with ZipFile(BytesIO(data)) as z:
        require(z.testzip() is None, "Damaged archive")
        meta = json.loads(z.read("Manifeste.json"))
        require(meta["sheets"]==expected and len(meta["levels"])==len(stack), "Inventory")
        require(meta["clearance"]==stack[0]["clearance"] and meta["household"]==stack[0]["household"], "Stale report")
        model = z.read("Maquette.ifc")
        require(b"IFC4" in model and model.count(b"=IFCBUILDINGSTOREY(")==len(stack), "Storeys")
        with pdfium.PdfDocument(z.read("Planches.pdf")) as file:
            require(len(file)==expected,"Missing page")
            for i in range(expected):
                w,h=file.get_page_size(i)
                require(abs(w*25.4/72-420)<.02 and abs(h*25.4/72-297)<.02,"Incorrect A3")
        drawings={n for n in z.namelist() if n.endswith(".dxf")}
        required={"Facade-Coupe.dxf","Coupe.dxf"}
        for p,m in zip(stack,meta["levels"],strict=True):
            require((m["elevation_mm"],m["height_mm"])==(p["elevation_mm"],p["height_mm"]),"Level mismatch")
            n=m["file"]
            required.update([n,"Presentation/"+n])
            require(signature(z.read(n))==signature(z.read("Presentation/"+n)), "Overlays")
        require(drawings==required,"DXF inventory")
        count=0
        for n in sorted(drawings):
            raw=z.read(n)
            require(b"10,48 m" in raw and b"10,50 m" in raw,"Height stamp "+n)
            doc=ezdxf.read(StringIO(raw.decode("utf-8")))
            test=doc.audit()
            require(doc.units==4 and not test.errors and not test.fixes,"Invalid DXF "+n)
            if n in ("Coupe.dxf","Facade-Coupe.dxf"):
                mm=[round(d.get_measurement()) for d in doc.modelspace().query("DIMENSION")]
                require(10480 in mm and 11800 not in mm,"Total height "+n)
                if n=="Coupe.dxf":
                    require(mm.count(2560)==3 and 2800 in mm, "Stair levels")
            elif "/" not in n:
                p=stack[int(n[:2])-1]
                ds=doc.modelspace().query('DIMENSION[layer=="SMK-COTES"]')
                require(len(ds)==len(p["dimensions"]),"Counts")
                for d in ds:
                    vert=d.dxf.angle==90
                    pos=d.dxf.defpoint[0 if vert else 1]
                    require(pos<0 or pos>p["width" if vert else "depth"]*1000,"Interior dimension")
                count+=len(ds)
        require(count>=90, "Fewer than P21")
        return dict(a3=expected,dxf=len(drawings),dimensions=count)


def run():
    revision=os.environ.get("SMK_P15_BENCH","studio:local")
    require(re.fullmatch(r"studio:(local|[a-f0-9]{40})",revision), "Revision")
    key=token_hex()
    scope={"owner_id":"test","project_id":"synthetic"}
    doc=api.document(fixture(),key,scope)["document"]
    all_routes=set()
    all_spans=set()
    for balanced in (False,True):
        req=study(doc,balanced)
        r,v=api.evaluate(req,key,scope)
        routes, spans, metrics=measure(v,r)
        all_routes.update(routes)
        all_spans.update(spans)
        for s,c in zip(v,r["choices"],strict=True):
            ground=s[0]
            area=sum(Polygon(t["polygon"]).area for t in ground["cells"] if t["role"] in ("kitchen","living"))
            require(c["household"]["living_kitchen_m2"]==round(area/1e6,3) and area>30e6,"Day space")
            require(c["clearance"]["lowest"]["free_mm"]==2380 and c["clearance"]["status"]=="review","Height")
            require(c["household"]["upper_patterns"]>=2,"Upper floors")
        chosen=api.Choice(**req.model_dump(),token=r["token"],index=0,confirmed=True,
                          building_views=True,sheet_style="presentation")
        for style in ("presentation","technique"):
            view=api.serve(chosen.model_copy(update={"sheet_style":style}),key,scope,"preview")
            require(view["sheet_style"]==style and len(view["floors"])==4 and
                    all("10,48 m" in p["svg"] for p in view["floors"]) and
                    all("10,48 m" in view[k] for k in ("section_svg","building_svg")),"Views")
        raw=api.serve(chosen,key,scope,"building")
        metrics.update(audit(raw,v[0]))
        result=api.serve(chosen,key,scope,"check",raw)
        require(result["ok"] and len(result["levels"])==4,"Return")
        no,blocked=api.evaluate(study(doc,balanced,territory=dict(finish_mm=60,min_clear_mm=2321)),key,scope)
        require(not blocked and not no.get("token") and "2320 mm" in no["warnings"][-1],"One mm")
        print("SMK-P24",json.dumps(dict(revision=revision,balanced=balanced,**metrics)),flush=True)
    require(len(all_routes)==6 and len(all_spans)==3,"Lost diversity")


if __name__=="__main__":
    run()
