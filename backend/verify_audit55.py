"""Offline regression and reserved challenge cases, no uploaded client files.

Run in backend with optional local PyMuPDF and IfcOpenShell installed:
  python -B verify_audit55.py --jobs 2 > result.json
Those two readers are not server dependencies. Do not feed external files.
No architectural grade is inferred from this mechanical interchange test.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO, StringIO
import json
from time import perf_counter
from zipfile import ZipFile

import ezdxf
from shapely import Polygon
from verify_levels35 import _custom, corpus, controls, geometry, require
import audit_openings
import level_edits
import level_exchange
import studio_sheets
import site_review


def cases():
    for name, lang, text in corpus():
        yield "regression", name, lang, text
    # Width, depth, extra storeys, corridor budget, first-floor bedrooms,
    # entry to south, English, closed kitchen, wall, partition. Fixed before testing.
    regression = [
        (10.1,8.7,1,1.10,2,True,False,True,.2,.1),
        (10.5,9.3,2,1.15,3,False,True,False,.2,.1),
        (10.9,9.4,1,1.3,3,True,True,True,.25,.1),
        (11.4,9.2,2,1.15,2,False,False,False,.25,.1),
        (11.8,9.7,2,1.35,3,True,False,True,.2,.15),
        (12.2,9.9,1,1.4,3,False,True,True,.25,.15),
        (12.6,10.2,2,1.45,3,False,True,True,.2,.1),
        (13.7,10.7,1,1.55,4,True,False,False,.25,.1),
    ]
    reserved = [
        (10.3,8.7,2,1.10,2,True,True,False,.2,.1),
        (10.7,9.1,1,1.20,3,False,False,True,.25,.1),
        (11.3,9.6,2,1.25,3,True,False,True,.2,.15),
        (11.9,9.3,1,1.15,2,True,True,False,.25,.1),
        (12.4,10.1,2,1.4,3,False,False,False,.25,.15),
        (13.8,10.6,1,1.55,4,False,True,True,.2,.1),
    ]
    for group, matrix in (("regression", regression), ("reserved", reserved)):
        for idx, args in enumerate(matrix, 1):
            yield group, f"{group}-{idx:02d}", "en" if args[6] else "fr", _custom(*args)


def read_ifc(raw, plans, records):
    import ifcopenshell as ifc
    import ifcopenshell.geom as geom
    import ifcopenshell.validate as validation
    import ifcopenshell.util.placement as placement
    import numpy as np
    model = ifc.file.from_string(raw.decode("ascii"))
    logger = validation.json_logger()
    validation.validate(model,logger)
    require(not logger.statements,"IFC schema")
    settings = geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)

    def extents(element):
        result = geom.create_shape(settings, element)
        a = np.asarray(result.geometry.verts).reshape(-1,3)*1000
        return np.r_[a.min(axis=0), a.max(axis=0)]

    require(len(model.by_type("IfcRoof")) == 1, "roof")
    require(len(model.by_type("IfcStair")) == len(plans)-1, "stairs")
    tagged = {o["tag"]:o for o in records}
    for panel in model.by_type("IfcDoor")+model.by_type("IfcWindow"):
        require(panel.Tag in tagged, "unknown or duplicate IFC tag")
        item = tagged.pop(panel.Tag)
        plan = plans[item["level"]]
        door = item["kind"] == "door"
        require(bool(panel.is_a("IfcDoor")) == door, "IFC type")
        x,y,r,t = item["box"]
        z = plan["level"]["elevation_mm"] + (0 if door else 900)
        top = z + (2100 if door else 1200)
        opening = panel.FillsVoids[0].RelatingOpeningElement
        require(opening.VoidsElements[0].RelatingBuildingElement.is_a("IfcWall"), "host")
        require(np.max(np.abs(extents(opening)-[x,y,z,r,t,top])) < .01, "IFC void")
        centre = (y+t)/2
        require(np.max(np.abs(extents(panel)-[x,centre-25,z,r,centre+25,top])) < .01, "IFC panel")
        if door:
            p = next(o for o in plan["openings"] if o["box"] == item["box"])
            h, last = p["swing"][0], p["swing"][-1]
            matrix = placement.get_local_placement(panel.ObjectPlacement)
            axis = matrix[:2,1]
            require(np.allclose(axis*p["clear"],np.subtract(last,h)), "IFC +Y")
            left = np.dot(matrix[:2,0],np.subtract(h,[(x+r)/2,centre])) < 0
            require(panel.OperationType == ("SINGLE_SWING_LEFT" if left else "SINGLE_SWING_RIGHT"), "hinge")
    require(not tagged, "omitted IFC panels")


def read_pdf(page, plan, lang, style):
    d = studio_sheets.scene(plan, lang, style)
    require(abs(page.rect.width*25.4/72-420)<.01 and abs(page.rect.height*25.4/72-297)<.01, "A3")
    def model(pt):
        return (round((pt.x*25.4/72-d.ox)*d.scale), round(((page.rect.height-pt.y)*25.4/72-d.oy)*d.scale))
    lines = set()
    for path in page.get_drawings():
        if not path["color"] or path["width"] <= 0:
            continue
        for segment in path["items"]:
            if segment[0] == "l":
                lines.add(tuple(sorted(map(model, segment[1:]))))
    for op in plan["openings"]:
        if op["kind"] == "door":
            pts = op["swing"]
            require(tuple(sorted([tuple(pts[0]),tuple(pts[-1])])) in lines, "PDF leaf")
            require(all(tuple(sorted([tuple(a),tuple(b)])) in lines for a,b in zip(pts[1:], pts[2:])), "PDF swing")
        if op["kind"] == "window":
            x,y,r,t = op["box"]
            require(((x, (y+t)//2), (r, (y+t)//2)) in lines, "PDF glazing")


def read_interiors(book, plans, records, row):
    """Check projected dimensions against the source rather than the drawing helper."""
    import fitz
    from bim_geometry import SLAB
    pairs = [(p, c) for p in plans for c in p["cells"] if c["role"] == "bath"]
    require(len(book) == len(pairs), "interior page count")
    row.update(interior_pages=len(book), elevations=0, measured_gaps=0)
    for page, (p, cell) in zip(book, pairs):
        require(abs(page.rect.width*25.4/72-420)<.01 and abs(page.rect.height*25.4/72-297)<.01, "interior A3")
        text = page.get_text()
        height = str(p["level"]["stairs"]["floor_height_mm"]-SLAB)
        require(text.count(height) >= 2, "wall height")
        left, bottom, right, top = Polygon(cell["polygon"]).bounds
        for distance in (right-left, top-bottom):
            require(str(round(distance)) in text, "room dimension")
        for r in records:
            if r["level"] == p["level"]["index"] and cell["number"] in (r["a"], r["b"]):
                require(r["tag"] in text, "bathroom door tag")
        fixtures = {o["kind"]:Polygon(o["polygon"]) for o in p["objects"] if o["cell"] == cell["number"]}
        for kind in ("basin","shower"):
            x, y, u, v = fixtures[kind].bounds
            w, d = sorted((round(u-x), round(v-y)), reverse=True)
            require(f"{w} × {d} mm" in text, "fixture footprint")
            row["elevations"] += 1
        if "toilet" in fixtures:
            a, b = fixtures["basin"], fixtures["toilet"]
            if max(a.bounds[1],b.bounds[1]) < min(a.bounds[3],b.bounds[3]):
                require(str(round(a.distance(b))) in text, "fixture interval")
                row["measured_gaps"] += 1
        require(not page.get_images(), "vector-only bathroom plate")
        # Reject clipped or overlapping words. A point of font leading may
        # overlap even where the printed glyphs do not.
        boxes = []
        for *coords, word, _, _, _ in page.get_text("words"):
            current = fitz.Rect(*coords)
            require(page.rect.contains(current), "interior text outside page")
            for other in boxes:
                overlap = other & current
                require(min(overlap.width, overlap.height) < 1.5, "interior text overlap "+word)
            boxes.append(current)


def run_case(item):
    import fitz
    start = perf_counter()
    group, name, lang, text = item
    row = dict(group=group, case=name, lang=lang, ok=False)
    try:
        result = level_edits.generate(text,lang,optimize=True)
        require(result["feasible"], "no proposal")
        plans = json.loads(json.dumps(result["floors"], allow_nan=False))
        measures = geometry(plans, text)
        row.update(levels=len(plans), width_m=plans[0]["width"], depth_m=plans[0]["depth"],
                   **measures)
        south = "Entrée au sud" in text or "facing south. Living room facing north" in text
        party = [[],["west"],["east"],["east","west"]][sum(map(ord,name)) % 4]
        site = dict(width=round(plans[0]["width"]*1000),depth=round(plans[0]["depth"]*1000)+3000,
                    north=1500, south=1500, east=0, west=0, parking=0,
                    street="south" if south else "north",party=party)
        require(not site_review.assess(plans,site,lang)[0],"plot")
        invalid = dict(site,width=site["width"]-1,party=[site["street"]])
        codes = {e["id"] for e in site_review.assess(plans,invalid,lang)[0]}
        require(codes == {"SITE_WIDTH", "SITE_"+site["street"].upper()},"invalid plot")
        row.update(street=site["street"],party=party,rejected_plot=1)
        raw = level_exchange.exchange(plans,lang)
        with ZipFile(BytesIO(raw)) as z:
            require(z.testzip() is None, "corrupt ZIP")
            meta = json.loads(z.read("Manifeste.json"))
            access = meta["access"]
            require(access["ok"] and access["reachable"] == sum(len(p["cells"])-1 for p in plans), "access")
            read_ifc(z.read("Maquette.ifc"), plans, access["openings"])
            row.update(unresolved=meta["services"]["unresolved"],
                       swing_conflicts=meta["furniture"]["swing_conflicts"],
                       wet_rooms=len(meta["services"]["rooms"]), shafts=len(meta["services"]["shafts"]))
            with fitz.open(stream=z.read("Toiture.pdf"), filetype="pdf") as roof:
                require(len(roof) == 1 and len(roof[0].get_drawings()) >= 10, "roof sheet")
            with fitz.open(stream=z.read("Coordination.pdf"), filetype="pdf") as coordination:
                require(len(coordination) == 1 and len(coordination[0].get_drawings()) >= 10, "services sheet")
            row.update(branches=len(meta["services"]["branches"]), screens=int(meta["services"]["divider"] is not None),
                       tagged=0, opening_rows=0, usages=len(plans))
            with fitz.open(stream=z.read("Usages.pdf"), filetype="pdf") as study:
                require(len(study)==len(plans), "study page count")
                for i,page in enumerate(study):
                    require(abs(page.rect.width*25.4/72-420)<.01 and abs(page.rect.height*25.4/72-297)<.01, "study A3")
                    text=page.get_text()
                    for obj in access["openings"]:
                        if obj["level"]==i:
                            require(text.count(obj["tag"])==1,"missing tag "+obj["tag"])
                            row["opening_rows"]+=1
            with fitz.open(stream=z.read("Interieurs.pdf"), filetype="pdf") as interior:
                read_interiors(interior, plans, access["openings"], row)
            with fitz.open(stream=z.read("Planches.pdf"), filetype="pdf") as pdf:
                require(len(pdf) == 2*len(plans), "page count")
                for i, plan in enumerate(plans):
                    for j, style in enumerate(("presentation","technique")):
                        read_pdf(pdf[i+j*len(plans)],plan,lang,style)
                        text=pdf[i+j*len(plans)].get_text()
                        row["tagged"]+=sum(o["tag"].split("-")[-1] in text for o in access["openings"] if o["level"]==i)
                        path = ("Presentation/" if not j else "")+meta["levels"][i]["file"]
                        doc = ezdxf.read(StringIO(z.read(path).decode("utf-8-sig")))
                        audit_openings.mark_dxf(plan,doc,verify=True)
                        require(doc.units==4 and not doc.audit().has_errors, "DXF integrity")
            row.update(ok=True, doors=sum(access["doors"]), windows=sum(access["windows"]),
                       reachable=access["reachable"], dxf=2*len(plans), plan_pages=2*len(plans),
                       roof_pages=1, coordination_pages=1, ifc=1)
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
    row["ms"] = round((perf_counter()-start)*1000)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=range(1,5), default=1)
    args = parser.parse_args()
    start = perf_counter()
    probes = list(cases())
    require(len(probes) == len(set(t for _,_,_,t in probes)) == 26, "duplicate brief")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(run_case, probes))
    refusals = {}
    for name, text in controls():
        result = level_edits.generate(text, optimize=True)
        refusals[name] = bool(not result["feasible"] and not result["floors"] and
                              any(i["severity"]=="critical" for i in result["issues"]))
    summary = {}
    for group in ("regression","reserved"):
        rows = [r for r in results if r["group"]==group]
        summary[group] = dict(total=len(rows),passed=sum(r["ok"] for r in rows))
        for key in ("interior_pages","elevations","measured_gaps","branches","screens","tagged","opening_rows","usages","levels","doors","windows","reachable","dxf","plan_pages","roof_pages","coordination_pages","ifc","rejected_plot","unresolved","wet_rooms","swing_conflicts","shafts"):
            summary[group][key] = sum(r[key] for r in rows if r["ok"])
    ok = all(r["ok"] for r in results) and all(refusals.values())
    print(json.dumps(dict(ok=ok, synthetic=True, seconds=round(perf_counter()-start,1),
                          summary=summary, refusals=refusals, results=results),ensure_ascii=False,indent=2))
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
