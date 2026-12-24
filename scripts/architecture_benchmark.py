"""Compare two local engines against §5 on the same synthetic inputs.

python scripts/architecture_benchmark.py --baseline /path/to/v28/backend > results.json

Run in the V2.9 virtualenv. No server, DB, client record, external model, or
network. Each version runs in its own interpreter to prevent module reuse.
Durations are single-run wall-clock measurements, not stable performance claims.
A zoning diagram does not count as an architectural plan. Unknowns stay null.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
from importlib.metadata import version
from io import StringIO
from itertools import combinations
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

HERE = Path(__file__).resolve()
CURRENT = HERE.parents[1] / "backend"
EDIT = "Agrandis le salon de 2 m² sans modifier la surface totale."
STUDIO = ("Entrée", "Séjour avec coin nuit", "Cuisine ouverte", "Salle d'eau avec WC")
COMMON = ("Entrée", "Séjour", "Cuisine")
NIGHT = ("Chambre parentale", "Chambre 2", "Chambre 3")
SERVICE = ("Salle de bain", "WC", "Dégagement")
T2 = COMMON + ("Chambre",) + SERVICE
T3 = COMMON + ("Chambre 1", "Chambre 2") + SERVICE
T4 = COMMON + NIGHT + SERVICE
DAY_RULES = {"orientation:entry:north", "orientation:living:south", "open_to:kitchen:living"}
FLAT_RULES = DAY_RULES | {"access:bedroom:corridor"}
B_RULES = FLAT_RULES | {"orientation:master:south", "window:bedroom", "separate:wc",
                        "no_access:wc:living", "no_access:wc:kitchen"}
S_RULES = {"orientation:entry:north", "orientation:large_window:south", "open_to:kitchen:living",
           "access:bath:entry", "min_door:800"}


def cases():
    def case(title, building, dims, names, areas, *, source=None, extra=(), rules=DAY_RULES):
        width, depth, wall = dims
        rooms = dict(zip(names, areas, strict=True))
        envelope = dict(width=width, depth=depth, wall=wall/100, partition=.1)
        if source:
            text = (CURRENT / "tests" / source).read_text(encoding="utf-8")
            if source == "studio.txt":
                envelope["min_door"] = .8
        else:
            # Render only the requested constraints. Otherwise a reception-only
            # office brief inherits kitchen and lounge clauses from housing.
            phrases = {"orientation:entry:north": "Entrée au nord.",
                       "orientation:living:south": "Séjour au sud.",
                       "open_to:kitchen:living": "Cuisine ouverte sur le séjour.",
                       "access:bedroom:corridor": "Chaque chambre a un accès par le dégagement."}
            requests = [phrase for key, phrase in phrases.items() if key in rules]
            text = "\n".join([
                f"Crée une esquisse de plain-pied. {title}.",
                f"Enveloppe extérieure : {width} m x {depth} m.",
                f"Murs extérieurs : {wall} cm. Cloisons : 10 cm.",
                "Programme (surfaces utiles) :",
                *(f"- {name} : {n} m²" for name, n in rooms.items()),
                f"Total : {sum(areas)} m²", "Contraintes :",
                *("- " + line for line in (requests + list(extra)))])
        return dict(title=title, building=building, rooms=rooms, envelope=envelope, text=text,
                    rules=sorted(rules))

    base = case("Studio 30 m²", "studio", (7, 5, 20), STUDIO, (3, 18, 5, 4),
                source="studio.txt", rules=S_RULES)
    return [
        case("Studio de 25 m²", "studio", (6.4, 4.7, 20), STUDIO, (2.75, 14, 4.5, 3.75)),
        case("Studio de 35 m² avec coin nuit", "studio", (7.5, 5.4, 20), STUDIO, (3.5, 21, 6, 4.5)),
        case("Appartement T2 de 50 m²", "apartment", (8.8, 6.7, 20), T2,
             (3, 17, 7, 12, 4, 2, 5), rules=FLAT_RULES),
        case("Appartement T3 de 75 m²", "apartment", (11, 8, 25), T3,
             (4, 23, 10, 14, 11, 5, 2, 6), rules=FLAT_RULES),
        case("Appartement de 100 m², trois chambres", "apartment", (13, 8.5, 25), T4,
             (5, 28, 12, 16, 12, 11, 6, 2, 8), source="appartement_b.txt", rules=B_RULES),
        case("Maison individuelle de 120 m²", "house", (14.2, 9.5, 25), T4,
             (6, 32, 14, 18, 14, 12, 8, 3, 13), rules=FLAT_RULES),
        case("Villa moderne sur terrain de 300 m²", "villa", (15, 12, 25), T4,
             (9, 44, 18, 24, 18, 17, 10, 4, 18), rules=FLAT_RULES | {"site:300", "style:modern"},
             extra=("Inscrire l’enveloppe dans un terrain de 300 m².", "Style moderne.")),
        case("Villa marocaine avec patio", "villa", (12, 12, 25), T4 + ("Patio",),
             (5, 30, 13, 16, 13, 12, 8, 3, 12, 16), rules=FLAT_RULES | {"patio:central", "style:moroccan"},
             extra=("Patio central à ciel ouvert.", "Style marocain.")),
        case("Cabinet professionnel de 80 m²", "office", (11, 8.5, 25),
             ("Accueil", "Bureau 1", "Bureau 2", "Salle de réunion", "WC", "Dégagement"),
             (12, 18, 16, 20, 4, 10), extra=("Accueil au nord.",), rules={"orientation:reception:north"}),
        case("Appartement impossible de 50 m²", "apartment", (6, 4, 20), T2,
             (3, 17, 7, 12, 4, 2, 5), rules=FLAT_RULES),
        dict(base, title="Chevauchement injecté", injection="overlap"),
        dict(base, title="Modification partielle du séjour", edit=EDIT),
    ]


def interpretation(case, result):
    program = result.get("program", {})
    rules = set()
    for rule in program.get("requirements", []):
        rules.add(":".join(str(rule[x]) for x in ("kind", "subject", "target", "direction", "value_mm")
                           if rule.get(x) is not None))
    rooms = result["rooms"]
    missing_rules = sorted(set(case["rules"]) - rules)
    checks = dict(rooms=all(c["count"] == 1 for c in rooms) and len(rooms) == len(case["rooms"])
                  and {c["name"]: c["area"] for c in rooms} == case["rooms"],
                  envelope=result.get("envelope") == case["envelope"],
                  building=program.get("building_type") == case["building"],
                  levels=program.get("levels") == 1,
                  rules=not missing_rules and "review" not in rules and not rules-set(case["rules"]))
    return dict(checks, complete=all(checks.values()), missing_rules=missing_rules,
                extra_rules=sorted(rules-set(case["rules"])))


def inspect_dxf(data, cells, width, depth):
    """Reopen each generated file and independently match exported geometry."""
    import ezdxf
    from shapely import Polygon, union_all
    doc = ezdxf.read(StringIO(data.decode("utf-8")))
    findings = doc.audit()
    model = doc.modelspace()
    layers = model.groupby("layer")
    scales = {round(d.get_measurement(), 3) for d in model.query('DIMENSION[layer=="SMK-COTES"]')}
    walls = union_all([Polygon(e.get_points("xy")) for e in layers["SMK-MURS"]])
    surfaces = layers["SMK-SURFACES"]
    if (findings.errors or findings.fixes or doc.header.get("$INSUNITS") != 4 or len(surfaces) != len(cells)
            or not {width, depth}.issubset(scales) or walls.bounds != (0, 0, width, depth)
            or any(not layers.get("SMK-" + s) for s in ("CLOISONS", "PORTES", "FENETRES", "MOBILIER", "SANITAIRES"))):
        return False
    seen = set()
    for contour in surfaces:
        if contour.dxftype() != "LWPOLYLINE" or not contour.closed or contour.has_arc:
            return False
        label, area, unit = contour.get_xdata("SMK")
        p = Polygon(contour.get_points("xy"))
        if (label.value in seen or unit.value != "m²" or not p.is_valid
                or not p.equals(cells[label.value]) or abs(p.area - area.value*1e6) > .001):
            return False
        seen.add(label.value)
    return seen == cells.keys()


def check_rules(plan, required, height):
    """Only grant verified rules. A parsed instruction alone is not a proof."""
    by_role = {}
    for cell in plan["cells"]:
        n = cell["number"]
        by_role.setdefault(cell["role"], set()).add(n)
        if cell.get("master") or cell["name"] == "Chambre parentale":
            by_role.setdefault("master", set()).add(n)
    openings = plan["openings"]

    def exterior(role, y, kind="window", min_span=0):
        return any(p["kind"] == kind and 0 in (p["a"], p["b"])
                   and (p["a"] or p["b"]) in by_role.get(role, ())
                   and y in (p["box"][1], p["box"][3]) and p["box"][2]-p["box"][0] >= min_span
                   for p in openings)

    def connection(n, role, kind):
        return any(p["kind"] == kind and p["clear"] >= 800 and {p["a"], p["b"]} == {n, other}
                   for other in by_role.get(role, ()) for p in openings)

    def every(role, test):
        return bool(by_role.get(role)) and all(test(n) for n in by_role[role])

    checks = {
        "orientation:entry:north": exterior("entry", height, "door"),
        "orientation:living:south": exterior("living", 0),
        "orientation:master:south": exterior("master", 0),
        "orientation:large_window:south": exterior("living", 0, min_span=1800),
        "open_to:kitchen:living": every("kitchen", lambda n: connection(n, "living", "open")),
        "access:bedroom:corridor": every("bedroom", lambda n: connection(n, "corridor", "door")),
        "access:bath:entry": every("bath", lambda n: connection(n, "entry", "door")),
        "window:bedroom": every("bedroom", lambda n: any(
            p["kind"] == "window" and {p["a"], p["b"]} == {0, n} for p in openings)),
        "min_door:800": all(p["clear"] >= 800 for p in openings if p["kind"] == "door"),
        "separate:wc": every("wc", lambda n: connection(n, "corridor", "door") and not any(
            p["kind"] == "open" and n in (p["a"], p["b"]) for p in openings)),
    }
    for target in ("kitchen", "living"):
        checks["no_access:wc:"+target] = every("wc", lambda n: not any(
            p["kind"] in ("door", "open") and {p["a"], p["b"]} == {n, other}
            for other in by_role.get(target, ()) for p in openings))
    from shapely import Point, Polygon
    checks["orientation:reception:north"] = exterior("reception", height, "door")
    checks["site:300"] = plan["width"]*plan["depth"] <= 300
    checks["patio:central"] = any(c["role"] == "patio" and Polygon(c["polygon"]).contains(
        Point(plan["width"]*500, height/2)) for c in plan["cells"])
    return [key for key in required if not key.startswith("style:") and not checks.get(key)]


def measure(plan, case, current, inject):
    from shapely import Polygon, box, union_all
    from studio_dxf import dxf as previous_dxf

    if inject:
        # Keep the original intact. Deliberately overlap two distinct footprints.
        plan = deepcopy(plan)
        plan["cells"][1]["polygon"] = deepcopy(plan["cells"][0]["polygon"])
    cells = {c["name"]: Polygon(c["polygon"]) for c in plan["cells"]}
    geometry = plan["geometry"]
    envelope = case["envelope"]
    w, h = (round(envelope[k]*1000) for k in ("width", "depth"))
    walls = union_all([Polygon(p) for p in geometry["walls"]])
    rectangle = box(0, 0, w, h)
    overlaps = sum(a.intersection(b).area > .001 for a, b in combinations(cells.values(), 2))
    outside = sum(not rectangle.covers(p) for p in [*cells.values(), walls])
    has_walls = all(geometry.get(k) for k in ("walls", "partitions", "windows", "doors"))
    expected = case["rooms"]
    measured = {label: poly.area/1e6 for label, poly in cells.items()}
    areas_ok = (len(cells) == len(plan["cells"]) and expected.keys() == cells.keys()
                and all(abs(measured[k]/v-1) <= .05+1e-12 for k, v in expected.items()))
    out = dict(dimensions_ok=walls.bounds == (0, 0, w, h), areas_ok=areas_ok,
               measured_m2=measured, walls_openings=has_walls, room_overlaps=overlaps, outside=outside,
               collisions=None, access_800mm=None, geometry_ok=None, strict_ok=None, dxf_ok=None,
               overlap_detected=None)
    if current:
        from plan_quality import audit
        from architecture_files import dxf
        issues = audit(plan)
        fatal = Counter(i["id"] for i in issues if i["severity"] == "critical")
        unmet = check_rules(plan, case["rules"], h)
        if {r["name"]: r["requested"] for r in plan["cells"]} != expected:
            unmet.append("requested_areas")
        if any(plan["envelope"].get(k) != v for k, v in envelope.items()):
            unmet.append("envelope")
        equipment = ({"desk", "meeting_table", "toilet", "basin"} if case["building"] == "office"
                     else {"bed", "wardrobe", "shower", "toilet", "basin", "counter"})
        if not equipment.issubset({obj["kind"] for obj in plan["objects"]}):
            unmet.append("equipment")
        out["manual_review"] = [k for k in case["rules"] if k.startswith("style:")]
        if not all(c.get("status") == "applied" or not c["mandatory"] for c in plan["requirements"]):
            unmet.append("unapplied")
        out.update(critical=dict(fatal), warnings=[i["id"] for i in issues if i["severity"] == "warning"],
                   collisions=sum(fatal[k] for k in ("OVERLAP", "DUPLICATE_WALL", "SWING_COLLISION", "COLLISION")),
                   geometry_ok=not fatal, unverified_rules=unmet,
                   access_800mm=None if fatal else True,
                   strict_ok=bool(has_walls and out["dimensions_ok"] and not outside and not overlaps
                                  and areas_ok and not fatal and not unmet))
        if fatal["UNREACHABLE"] or fatal["NO_ENTRANCE"]:
            out["access_800mm"] = False
        if inject:
            out["overlap_detected"] = bool(overlaps and fatal["OVERLAP"])
    if not inject:
        start = perf_counter()
        try:
            data = dxf(plan, "fr") if current else previous_dxf(plan, "", "fr")
            out["dxf_ok"] = inspect_dxf(data, cells, w, h)
        except Exception as exc:
            out.update(dxf_ok=False, dxf_error=type(exc).__name__)
        out["dxf_ms"] = round(1000*(perf_counter()-start), 2)
    return out


def elapsed(start):
    return round(1000*(perf_counter()-start), 2)


def generate(case, parsed, current):
    """Call only the real sketch paths. No manual repair of parser output."""
    import studio_plan
    text, rooms, env = case["text"], parsed["rooms"], parsed.get("envelope", {})
    if current:
        from architecture_engine import evaluate
        from inspect import signature
        kwargs = {"balanced": True} if "balanced" in signature(evaluate).parameters else {}
        return evaluate(text, rooms, env, lang="fr", **kwargs)
    # The original router otherwise returns a zoning diagram. That path does
    # not have architectural walls or doors and is outside the benchmark.
    if not studio_plan.eligible(rooms, env):
        return {"reason": "zoning_only"}, []
    if not studio_plan.supported_orientation(text):
        return {"reason": "unsupported_orientation"}, []
    try:
        return {}, [studio_plan.generate(rooms, env, "fr")]
    except ValueError as error:
        return {"reason": str(error)}, []


def measure_edit(case, before, after, source_id, locks):
    """Independently measure the real transfer of floor area in a saved revision."""
    from shapely import Polygon, union_all
    name = "Séjour avec coin nuit"
    initial = {c["name"]: Polygon(c["polygon"]) for c in before["cells"]}
    final = {c["name"]: Polygon(c["polygon"]) for c in after["cells"]}
    modified = sorted(k for k in initial if k not in final or not initial[k].equals(final[k]))
    if initial.keys() != final.keys() or name not in initial:
        raise ValueError("Revision changed the list of rooms")
    changes = {k: (final[k].area-initial[k].area)/1e6 for k in initial}
    # Evaluate both the original target + 2 m² and the *measured* change.
    # Only neighbouring open zones may contribute. Derive the compensation
    # independently from their polygons, never from the revised room targets.
    expected = case["rooms"].copy()
    expected[name] += 2
    neighbours = set(modified) - {name}
    for k in neighbours:
        expected[k] = round(expected[k]+changes[k], 2)
    revision = after.get("revision", {})
    checks = dict(
        parent=revision.get("parent_id") == source_id and revision.get("number") == 1,
        locks=revision.get("locked_rooms") == locks and revision.get("lock_envelope") is True,
        fixed_geometry=all(before["geometry"][k] == after["geometry"][k]
                           for k in ("walls", "partitions", "doors", "windows", "sanitary")),
        locked_cells=all(c in after["cells"] for c in before["cells"] if c["number"] in locks),
        increase=abs(changes[name]-2) <= .005 and final[name].covers(initial[name]),
        compensation=bool(neighbours) and neighbours <= {"Entrée", "Cuisine ouverte"} and all(
            initial[k].covers(final[k]) and changes[k] < 0
            and initial[k].boundary.intersection(initial[name].boundary).length >= 800 for k in neighbours),
        net_area=sum(p.area for p in initial.values()) == sum(p.area for p in final.values())
                 and union_all(list(initial.values())).equals(union_all(list(final.values()))),
        total_target=abs(sum(expected.values())-sum(case["rooms"].values())) < .001)
    measured = measure(after, dict(case, rooms=expected), current=True, inject=False)
    measured.update(edit_checks=checks, changed_room_polygons=modified, changes_m2=changes,
                    revised_targets_m2=expected)
    measured["strict_ok"] = measured["strict_ok"] and all(checks.values())
    return measured


def edit(case, plans, current, result):
    """Exercise plan_revision.revise on the first variant as stored in history."""
    result.update(edit_understood=False, local_edit_verified=False)
    if not current or not plans:
        result["status"] = "edit_unavailable" if not current else "edit_no_base"
        return
    from plan_revision import revise
    source = json.dumps(plans[0], ensure_ascii=False, allow_nan=False)
    before = json.loads(source)
    source_id = sha256(source.encode()).hexdigest()
    locks = [c["number"] for c in before["cells"] if c["role"] == "bath"]
    request = dict(instruction=case["edit"], lang="fr", locked_rooms=list(locks), lock_envelope=True)
    start = perf_counter()
    report, changed = revise(before, source_id, case["text"], request)
    result.update(edit_ms=elapsed(start), edit_attempts=report.get("attempts"), edited=len(changed),
                  edit_understood=report.get("action") == "delta", edit_issues=report.get("issues", []),
                  edit_corrections=report.get("corrections"), source_intact=before == json.loads(source))
    if not changed:
        result["status"] = "edit_declined"
        return
    original = json.loads(source)
    result["plans"] = [measure_edit(case, original, json.loads(json.dumps(p)), source_id, locks)
                       for p in changed]
    verified = (result["edit_understood"] and result["source_intact"] and bool(locks)
                and all(p["strict_ok"] for p in result["plans"]))
    result.update(changed_room_polygons=result["plans"][0]["changed_room_polygons"],
                  local_edit_verified=verified, status="edit_revised" if verified else "edit_failed")


def run_case(original, current):
    case = deepcopy(original)
    if current:
        from architecture_brief import interpret
    else:
        from brief_interpreter import analyse as interpret
    start = perf_counter()
    parsed = interpret(case["text"], "fr")
    result = dict(parse_ms=elapsed(start), interpretation=interpretation(case, parsed),
                  api_cost=0, plans=[], corrections=None)
    if not parsed["rooms"] or any(not c["area"] for c in parsed["rooms"]):
        result["status"] = "incomplete_rooms"
        return result
    start = perf_counter()
    report, plans = generate(case, parsed, current)
    result.update(generation_ms=elapsed(start), corrections=report.get("corrections"), attempts=report.get("attempts"),
                  status="generated" if plans else "no_plan", issues=report.get("issues", []),
                  reason=report.get("reason"), generated=len(plans))
    if "edit" in case:
        edit(case, plans, current, result)
        return result
    inject = "injection" in case
    if inject and plans:
        result["status"] = "injected_copy_not_exported"
        plans = plans[:1]
    result["plans"] = [measure(plan, case, current, inject) for plan in plans]
    if "impossible" in case["title"]:
        result["explained_rejection"] = bool(not plans and report.get("feasible") is False and any(
            i.get("id") == "CAPACITY" and i.get("message") and i.get("suggestion")
            for i in report.get("issues", [])))
    return result


def worker(directory, current):
    """Pin imports and reject network operations even if future releases add providers."""
    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise RuntimeError("This benchmark is offline")
    sys.addaudithook(offline)
    sys.path.insert(0, str(directory))
    warmup = ["shapely", "ezdxf", "brief_interpreter", "studio_plan", "studio_dxf"]
    if current:
        warmup += ["architecture_brief", "architecture_engine", "architecture_files", "plan_quality",
                   "ortools.sat.python.cp_model"]
    for name in warmup:
        import_module(name)
    rows = {}
    for i, case in enumerate(cases(), 1):
        try:
            rows[f"{i:02d}"] = run_case(case, current)
        except Exception as exc:
            # Record the failure without dropping other cases. No credentials,
            # external exception payloads or private absolute paths in the report.
            import traceback
            frame = traceback.extract_tb(exc.__traceback__)[-1]
            rows[f"{i:02d}"] = dict(status="error", error=type(exc).__name__,
                                   where=f"{Path(frame.filename).name}:{frame.lineno}")
    used = {module.__name__: sha256(Path(module.__file__).read_bytes()).hexdigest()
            for module in tuple(sys.modules.values()) if getattr(module, "__file__", None)
            and Path(module.__file__).resolve().parent == directory}
    return dict(sources=used, cases=rows)


def summary(run):
    cases_by_id = run["cases"]
    generated = [p for number, row in cases_by_id.items() if number != "11" for p in row.get("plans", [])]

    def ratio(values):
        values = list(values)
        return dict(passed=sum(v is True for v in values), tested=sum(v is not None for v in values),
                    unmeasured=sum(v is None for v in values))

    # Injections and edits reuse the same source and cannot raise comprehension scores.
    return dict(interpretation=ratio(cases_by_id[f"{i:02d}"].get("interpretation", {}).get("complete")
                                     for i in range(1, 11)),
                strict=ratio(p["strict_ok"] for p in generated),
                dxf=ratio(p["dxf_ok"] for p in generated),
                room_overlaps=sum(p["room_overlaps"] for p in generated),
                outside=sum(p["outside"] for p in generated),
                errors=[number for number, row in cases_by_id.items() if row["status"] == "error"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--baseline", type=Path, required=True, help="Backend directory of version 2.7 or 2.8")
    cli.add_argument("--candidate", type=Path, default=CURRENT)
    cli.add_argument("--worker", choices=("before", "after"), help=argparse.SUPPRESS)
    args = cli.parse_args()
    before, after = args.baseline.resolve(), args.candidate.resolve()
    if before == after or not (before/"studio_plan.py").is_file() or not (after/"architecture_engine.py").is_file():
        cli.error("Supply separate backend directories for baseline and candidate")
    if args.worker:
        print(json.dumps(worker(before if args.worker == "before" else after, args.worker == "after" or (before/"architecture_engine.py").exists()),
                         allow_nan=False))
        return
    output = dict(python=sys.version.split()[0], packages={p: version(p) for p in ("shapely", "ezdxf", "ortools")},
                  script_sha256=sha256(HERE.read_bytes()).hexdigest(), inputs=cases(), methodology=[
                      "Style needs manual review. Site area only, no boundary or setback check.",
                      "Offline. Original versions run as isolated processes. No API costs.",
                      "Cases 01–10: complete = exact names, areas, dimensions, type, levels and structured rules.",
                      "A simple zoning diagram is out of scope. Missing measurements are null, never a pass.",
                      "All returned variants are audited. Case 11 corrupts only a copy of the first variant.",
                      "Case 12 requests a local +2 m² living room edit on the first variant. It locks the shell and bath.",
                      "Large south-facing window threshold for the test: 1800 mm. Door clearance: 800 mm.",
                      "All revision proposals are checked against the original polygons, net area and locks.",
                      "Living area change tolerance is 0.005 m². Corrections are engine-reported retries.",
                      "Times in ms. Single pass, no AutoCAD/Archicad, no design-quality score or regulatory claim."])
    for side in ("before", "after"):
        args = [sys.executable, "-I", "-B", str(HERE), "--baseline", str(before), "--candidate", str(after),
                "--worker", side]
        proc = subprocess.run(args, check=True, stdout=subprocess.PIPE, text=True, timeout=600,
                              env={"PATH": os.defpath, "LANG": "C.UTF-8", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"})
        output[side] = json.loads(proc.stdout)
        output[side]["summary"] = summary(output[side])
    print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
    if any(output[s]["summary"]["errors"] for s in ("before", "after")):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
