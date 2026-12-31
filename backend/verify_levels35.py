"""Offline R+1/R+2 benchmark. Run with python -B verify_levels35.py > result.json.

Synthetic acceptance cases only. These probes are not unseen customer briefs,
professional CAD imports, measured site clearances or a market score. Inputs
are predetermined, not taken from a solver's returned drawing. A failure stays
in the denominator and exits with a non-zero status after writing the report.
"""
from io import BytesIO
from itertools import combinations
import json
from pathlib import Path
from statistics import mean
import sys
from time import perf_counter

from pypdf import PdfReader
from shapely import Polygon, box, union_all

import level_edits
import levels
import plan_sheets
import spatial_ifc

MODES = ("standard", "compact", "balanced")


def _text(stem):
    return Path(__file__).with_name("tests").joinpath(stem+".txt").read_text(encoding="utf-8")


def _custom(w, d, n, upper, bedrooms, south=False, en=False, closed=False, wall=.20, part=.10):
    """Nominal rectangular budgets split between two bands. Areas to 0.1 m²."""
    def t(fr, english):
        return english if en else fr
    inside = w-2*wall
    rear = d-2*wall-2*part-3.24-upper
    rest = inside-2.1-3*part-2.0-1.6
    def area(name, value):
        return f"- {name} {value:.1f} m²"
    bath = area(t("Salle de bain avec WC", "Bathroom with WC"), 2*3.24)
    kitchen = t("Cuisine fermée", "Closed kitchen") if closed else t("Cuisine ouverte","Open kitchen")
    lines = [t("Maison", "House")+f" R+{n}",
             t("Enveloppe extérieure", "Outer dimensions")+f" {w:.2f} × {d:.2f} m",
             t("Murs extérieurs","Outer walls")+f" {round(100*wall)} cm. "+
             t("Cloisons","Partitions")+f" {round(100*part)} cm.",
             t("Hauteur d’étage 3 m", "Floor height 3 m"), t("RDC :", "Ground floor:"),
             area(t("Entrée", "Entry"),1.6*3.24),
             area(t("Séjour", "Living room"),(inside-3.1-(part if closed else 0))*rear),
             area(kitchen,3.1*rear), area(t("Bureau","Office"),rest*3.24), bath]
    for i in range(1,n+1):
        lines.append(f"R+{i}:")
        count = bedrooms if i == 1 else 2
        width = (inside-(count-1)*part)/count
        for j in range(count):
            role = t("Chambre","Bedroom") if (i == 1 or j == 0) else t("Bureau","Office")
            lines.append(area(f"{role} {j+1} :", width*rear))
        lines += [area(t("Chambre parentale","Master bedroom"),rest*3.24), bath, area("Dressing",1.6*3.24)]
    lines.append(t("Contraintes :", "Constraints:"))
    if south:
        lines.append(t("- Entrée au sud. Séjour au nord.", "- Entry facing south. Living room facing north."))
    else:
        lines.append(t("- Entrée au nord. Séjour au sud.", "- Entry facing north. Living room facing south."))
    lines.append(t("- Chaque chambre a une fenêtre et un accès par le dégagement.",
                   "- Every bedroom has a window and access via the corridor."))
    return "\n".join(lines)


def corpus():
    a, b = _text("levels1"), _text("levels2")
    yield "reference", "fr", b
    yield "lower-storeys", "fr", (a.replace("10,60", "10,50").replace("3 m\nRDC","2,80 m\nRDC")
                                   .replace("Entrée au nord. Séjour au sud.","Entrée au sud. Séjour au nord."))
    yield "specified-core", "fr", a.replace("R+1 :", "- Dégagement 11 m²\n- Escalier 7 m²\nR+1 :")
    yield "separate-wc", "fr", (a.replace("Salle de bain avec WC 6,7 m²", "Salle de bain 5,2 m²\n- WC 2 m²")
                                 .replace("Dressing 5 m²", "Dressing 4,2 m²").replace("Cuisine ouverte","Cuisine fermée"))
    yield "south-two-offices", "en", (_text("levels2_en").replace("10.60", "10.80").replace("8.80", "9.20")
                                       .replace("Entry facing north. Living room facing south.",
                                                "Entry facing south. Living room facing north."))
    yield "small-front", "fr", _custom(9.8,8.4,1,1.10,2)
    yield "enclosed-kitchen", "fr", _custom(10.2,9.0,2,1.20,2,closed=True)
    yield "south-three", "en", _custom(10.4,8.9,1,1.25,3,south=True,en=True)
    yield "deep-three", "fr", _custom(11.5,9.7,2,1.30,3,south=True)
    yield "wider-walls", "en", _custom(11.8,9.6,1,1.40,3,en=True,wall=.25)
    yield "thick-partitions", "fr", _custom(12.1,10.2,2,1.45,3,part=.15,closed=True)
    yield "wide-four", "fr", _custom(13.6,10.5,1,1.50,4,south=True)


def controls():
    a = _text("levels2")
    yield "height-missing", a.replace("Hauteur d’étage 3 m", "")
    yield "floor-missing", a.replace("R+2 :", "R+3 :")
    yield "oversized-programme", a.replace("Salon 25 m²","Salon 95 m²")
    yield "conflicting-facades", a.replace("Séjour au sud.", "Séjour au nord.")
    yield "conflicting-partitions", a.replace("Cloisons 10 cm.", "Cloisons 10 cm. Cloisons 15 cm.")
    yield "unhandled-space", a.replace("Rangement 5 m²", "Piscine 5 m²")


def require(valid, label):
    if not valid:
        raise ValueError(label)


def geometry(plans, text):
    """Use polygon and opening coordinates, independently of SMK's audit/metrics."""
    require(len(plans) == (3 if "R+2" in text else 2), "storeys")
    envelope, stair, landing, stack = None, None, None, None
    offsets, wet_rooms, errors = [], [], []
    opposed = hall = area = 0
    for i, p in enumerate(plans):
        level = p["level"]
        stairs = level["stairs"]
        require(level["index"] == i and level["elevation_mm"] == i*stairs["floor_height_mm"], "elevations")
        require(abs(stairs["rise_mm"]*stairs["risers"]-stairs["floor_height_mm"]) < .02, "stair rise")
        outer = box(0,0,round(p["width"]*1000),round(p["depth"]*1000))
        shapes = {c["number"]: Polygon(c["polygon"]) for c in p["cells"]}
        core, corridor = (shapes[stairs["cell"]], shapes[level["landing_cell"]])
        if i:
            require(outer.equals(envelope) and core.equals(stair) and corridor.equals(landing), "misaligned")
        envelope, stair, landing = outer, core, corridor
        require(core.equals(box(*stairs["box"])) and core.intersection(corridor).length >= 2000, "core")
        width = corridor.bounds[3]-corridor.bounds[1]
        require(width == level["landing_depth_mm"] and width >= stairs["flight_width_mm"], "landing")
        fabric = list(shapes.values()) + [Polygon(v) for key in ("walls","partitions") for v in p["geometry"][key]]
        fabric.extend(box(*op["box"]) for op in p["openings"] if op["kind"] != "open")
        require(sum(poly.area for poly in fabric)==outer.area and union_all(fabric).equals(outer), "coverage")
        hall += corridor.area
        wet = []
        origin = core.bounds[2]-stairs["flight_width_mm"]/2 if i else None
        entry = None
        for c in p["cells"]:
            poly = shapes[c["number"]]
            require(poly.is_valid and poly.area == c["area_mm2"] and poly.area > 0, "room")
            if c["role"] == "entry":
                entry = c["number"]
            if c["role"] in ("bath","wc"):
                wet.append(poly)
            if c["role"] != "stairs":
                area += poly.area
                if not c.get("automatic"):
                    errors.append(abs(poly.area/(1e6*c["requested"])-1))
                    require(errors[-1] <= .050001, "target")
        wet_rooms.extend(wet)
        stack = union_all(wet) if i == 0 else stack.intersection(union_all(wet))
        doors = []
        for o in p["openings"]:
            if o["kind"] != "door":
                continue
            x, y, right, u = o["box"]
            require(right-x == 100+o["clear"] and o["clear"] >= 800, "clear width")
            if o["b"] == 0:
                south = "Entrée au sud" in text or "facing south. Living room facing north" in text
                require(not i and (y == 0 if south else u == outer.bounds[3]), "orientation")
                continue
            require(o["b"] == level["landing_cell"], "door support")
            if o["a"] == entry:
                origin = (x+right)/2
            doors.append((x+50,right-50,y,o["a"]))
        require(origin is not None, "arrival")
        offsets += [abs((l+r)/2-origin) for l,r,_,n in doors if n != entry]
        for (l,r,y,_),(a,b,v,_) in combinations(doors,2):
            if y != v:
                opposed += max(0, min(b,r)-max(a,l))
    require(all(p.intersection(stack).area >= .65*p.area for p in wet_rooms), "wet alignment")
    return dict(corridor_m2=round(hall/1e6,2), rooms_m2=round((area-hall)/1e6,2),
                opposed_mm=opposed, mean_path_m=round(mean(offsets)/1000,3),
                max_error_pct=round(max(errors)*100,2), landing_mm=int(width))


def exports(plans, lang):
    """Read back canonical content. Ignore creation dates, GUIDs and compressed bytes."""
    pdf = PdfReader(BytesIO(plan_sheets.dossier(plans,lang)))
    require(len(pdf.pages) == 2*len(plans), "page count")
    titles = ("PLAN MEUBLÉ","PLAN COTÉ") if lang == "fr" else ("FURNISHED PLAN","DIMENSIONED PLAN")
    for j,page in enumerate(pdf.pages):
        style, index = divmod(j,len(plans))
        size = page.mediabox
        require(abs(float(size.width)*25.4/72-420)<.02 and abs(float(size.height)*25.4/72-297)<.02, "A3")
        body = " ".join(page.extract_text().split())
        value = f"{plans[index]['usable_area']:.2f}"
        value = value.replace(".",",") if lang == "fr" else value
        require(titles[style] in body and value+" m²" in body, "page content")
    raw = spatial_ifc.export(plans)
    require(raw.count(b"=IFCBUILDINGSTOREY(") == len(plans), "IFC storeys")
    require(raw.count(b"=IFCSPACE(") == sum(len(p["cells"])-1 for p in plans), "IFC spaces")
    return len(pdf.pages)


def benchmark():
    start = perf_counter()
    cases, negatives = [], []
    for name, lang, text in corpus():
        row = dict(id=name, lang=lang)
        for key in MODES:
            t = perf_counter()
            try:
                result = (level_edits.generate(text,lang,optimize=True) if key == "balanced"
                          else levels.generate(text,lang,compact=(key=="compact")))
                elapsed = round((perf_counter()-t)*1000)
                require(result["feasible"], "no proposal")
                plans = json.loads(json.dumps(result["floors"], allow_nan=False))
                measures = geometry(plans,text)
                require(all(level_edits.metrics(plans)[k] == v for k,v in measures.items()),"measures")
                row[key] = dict(ms=elapsed, floors=len(plans), **measures)
                if key == "balanced":
                    row[key]["a3_pages"] = exports(plans,lang)
            except Exception as exc:
                row[key] = dict(error=f"{type(exc).__name__}: {exc}")
        cases.append(row)
        print(name, {k:v.get("error") for k,v in row.items() if isinstance(v,dict) and v.get("error")}, file=sys.stderr)
    for name, text in controls():
        negative = dict(id=name)
        for key in MODES:
            result = level_edits.generate(text, compact=(key=="compact"), optimize=(key=="balanced"))
            negative[key] = (result["issues"][0]["id"] if not result["feasible"] and not result["floors"]
                             and result["issues"] and result["issues"][0]["severity"]=="critical" else None)
        negatives.append(negative)
    paired = [r for r in cases if all("error" not in r[k] for k in MODES)]
    summary = {}
    for key in MODES:
        valid = [r[key] for r in cases if "error" not in r[key]]
        summary[key] = dict(passed=len(valid), floors=sum(r["floors"] for r in valid),
                            rejected=sum(bool(r[key]) for r in negatives))
        if paired:
            summary[key]["average"] = {field:round(mean(r[key][field] for r in paired),3)
                                      for field in ("corridor_m2","rooms_m2","opposed_mm","mean_path_m",
                                                    "max_error_pct","landing_mm","ms")}
    summary["paired"] = len(paired)
    summary["balanced_booklet_pages"] = sum(r["balanced"].get("a3_pages",0) for r in cases)
    summary["more_room_area"] = sum(r["balanced"]["rooms_m2"] > r["standard"]["rooms_m2"] for r in paired)
    summary["less_door_overlap"] = sum(r["balanced"]["opposed_mm"] < r["standard"]["opposed_mm"] for r in paired)
    summary["shorter_offsets"] = sum(r["balanced"]["mean_path_m"] < r["standard"]["mean_path_m"] for r in paired)
    ok = len(paired) == len(cases) and all(summary[k]["rejected"] == len(negatives) for k in MODES)
    return dict(ok=ok, synthetic=True, seconds=round(perf_counter()-start,2), scenarios=len(cases),
                controls=len(negatives), summary=summary, cases=cases, refusals=negatives)


if __name__ == "__main__":
    report = benchmark()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if report["ok"] else 1)
