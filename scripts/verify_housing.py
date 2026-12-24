"""Independent fixed French housing corpus. Run from the evaluated SMK checkout.

    python scripts/verify_housing.py ../housing.csv

Using another checkout as working directory runs its engine against this very
same corpus. No requests, persistence, API, or edits to the historical benchmark.
"""
import argparse
from collections import Counter
from decimal import Decimal
import csv
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter

from shapely import Point, Polygon, union_all

if __package__:
    from .housing_samples import SAMPLES
else:
    from housing_samples import SAMPLES

if __name__ == "__main__":
    if not Path("backend/architecture_engine.py").is_file():
        raise SystemExit("Exécuter depuis la racine de la version à mesurer.")
    sys.path.insert(0, str(Path.cwd()))

from test_puissance_smk import access_faults, control
from scripts.verify_circulation import series as circulation
from scripts.verify_diversity import series as diversity
from architecture_brief import interpret
from architecture_engine import evaluate
from plan_quality import audit, private_route


def programme(rooms, area):
    return Counter((r["name"].casefold(), r[area], r.get("count", 1)) for r in rooms)


def reading_errors(sample, parsed):
    env = parsed.get("envelope") or {}
    if tuple(env.get(k) for k in ("width", "depth", "wall", "partition")) != (*sample.size, .25, .1):
        yield "dimensions ou épaisseurs mal lues"
    expected = Counter((name.casefold(), area, 1) for name, area in sample.rooms)
    if programme(parsed["rooms"], "area") != expected:
        yield "programme mal lu"


def exterior_errors(sample, plan):
    """Measure requested openings and forbidden sides, even if a rule was lost."""
    w, h = (round(v * 1000) for v in sample.size)
    edges = {"ouest": (0, 0), "sud": (1, 0), "est": (2, w), "nord": (3, h)}
    by_id = {c["number"]: c["role"] for c in plan["cells"]}
    facade = set()
    for op in plan["openings"]:
        if 0 in (op["a"], op["b"]):
            role = by_id[op["a"] or op["b"]]
            for side, (i, x) in edges.items():
                if op["box"][i] == x:
                    facade.add((side, role, op["kind"]))
                    if side in sample.party_walls:
                        yield f"ouverture sur mur mitoyen {side}"
    if (sample.entrance, "entry", "door") not in facade:
        yield "orientation de l’entrée"
    if (sample.lounge, "living", "window") not in facade:
        yield "orientation de la baie du séjour"


def programme_errors(sample, plan):
    cells = plan["cells"]
    expected = Counter((name.casefold(), area, 1) for name, area in sample.rooms)
    if programme(cells, "requested") != expected:
        yield "programme modifié"
    if (plan["width"], plan["depth"], plan["envelope"]["wall"],
            plan["envelope"]["partition"]) != (*sample.size, .25, .1):
        yield "dimensions ou épaisseurs modifiées"
    walls = union_all([Polygon(p) for p in plan["geometry"]["walls"]])
    if walls.bounds != (0, 0, *(round(v * 1000) for v in sample.size)):
        yield "emprise des murs"
    if sample.seats and sum(o["kind"] == "dining_chair" for o in plan["objects"]) != sample.seats:
        yield "nombre de chaises"
    roles = {c["number"]: c["role"] for c in cells}
    for room, role in roles.items():
        if role == "bath" and not any(o["kind"] == "shower" and o["cell"] == room for o in plan["objects"]):
            yield "pièce d’eau sans douche"
    if any(name == "Cuisine fermée" for name, _ in sample.rooms):
        if any(o["kind"] == "open" and "kitchen" in (roles[o["a"]], roles[o["b"]]) for o in plan["openings"]):
            yield "cuisine non fermée"
    if sample.patio:
        patio, = (c for c in cells if c["role"] == "patio")
        shape = Polygon(patio["polygon"])
        if not shape.contains(Point(*(v * 500 for v in sample.size))):
            yield "patio décentré"
        if (abs(shape.area / 1e6 - plan["outdoor"]) > .005 or
                not any(o["kind"] == "door" and patio["number"] in (o["a"], o["b"]) for o in plan["openings"])):
            yield "surface extérieure ou accès du patio"
        if not any(o["kind"] == "open" and {roles[o["a"]], roles[o["b"]]} == {"kitchen", "living"}
                   for o in plan["openings"]):
            yield "cuisine non ouverte"


def metric_control(plan, size, rounding):
    """Preserve the legacy verdict and independently apply the same inclusive ±5%.

    Plans use integral millimetres. The doubled shoelace area avoids division,
    including on half-mm² polygons. Only remove a proven false floating-point
    alert. An unreported real overrun still fails the exact control.
    """
    errors = control(plan, *size)
    for cell in plan["cells"]:
        poly = cell["polygon"]
        if any(int(v) != v for point in poly for v in point):
            errors.append("coordonnées non entières")
            continue
        pairs = zip(poly, poly[1:] + poly[:1])
        actual = abs(sum(int(x)*int(v)-int(y)*int(u) for (x, y), (u, v) in pairs))
        target = Decimal(str(cell["requested"])) * 2_000_000
        label = cell["name"] + " : écart "
        reported = next((f for f in errors if f.startswith(label)), None)
        if abs(actual - target) * 20 > target:
            if not reported:
                errors.append(label + "hors tolérance en mm²")
        elif reported:
            errors.remove(reported)
            rounding.append(f"{cell['name']} {actual // 2} mm² sur {target / 2:g} mm²")
    return errors


def verify(sample, parsed, report, plans, rounding):
    if sample.rooms:
        yield from reading_errors(sample, parsed)
    if sample.refusal:
        if plans or report["variants"] or report["feasible"] or report["token"]:
            yield "variante ou accord lors d’un refus attendu"
        if not any(i["id"] == sample.refusal and i["severity"] == "critical" and
                   i["message"] and i["suggestion"] for i in report["issues"]):
            yield "motif de refus non justifié"
        return
    if not plans:
        yield "aucun plan"
        return
    if not report["feasible"] or not report["token"] or len(report["variants"]) != len(plans):
        yield "validation incohérente"
    for plan in plans:
        yield from programme_errors(sample, plan)
        yield from exterior_errors(sample, plan)
        yield from metric_control(plan, sample.size, rounding)
        yield from access_faults(plan)
        if not private_route(plan):
            yield "accès privé"
        if any(i["severity"] == "critical" for i in audit(plan)):
            yield "conflit géométrique"
        if any(r["mandatory"] and r["status"] != "applied" for r in plan["requirements"]):
            yield "contrainte obligatoire non appliquée"


def run(sample, balanced):
    row = dict(mode="équilibré" if balanced else "standard", cas=sample.code, nom=sample.title,
               demande_sha256=sha256(sample.text.encode()).hexdigest(), attendu=sample.refusal or "plan",
               statut="ERREUR", secondes=None, variantes=0, geometries=0, graphes=0, liaisons=0,
               trio_distinct=False, codes="", detail="", arrondi_historique="")
    start = perf_counter()
    try:
        parsed = interpret(sample.text, "fr")
        report, plans = evaluate(sample.text, parsed["rooms"], parsed.get("envelope") or {}, "fr", balanced=balanced)
        row.update(secondes=round(perf_counter()-start, 4), variantes=len(plans),
                   codes="|".join(i["id"] for i in report["issues"]))
        rounding = []
        errors = sorted(set(verify(sample, parsed, report, plans, rounding)))
        row["arrondi_historique"] = " | ".join(rounding)
        if plans:
            row["geometries"] = diversity(plans)[0]
            if len(plans) == 3:
                row["graphes"], row["liaisons"], _, _ = circulation(plans)
                row["trio_distinct"] = not errors and row["geometries"] == row["graphes"] == row["liaisons"] == 3
        row.update(statut="ECHEC" if errors else "OK", detail=" | ".join(errors))
    except Exception as exc:  # Always retain a failed sample, even for an expected refusal.
        row["detail"] = f"{type(exc).__name__} {exc}"
    return row


def main(path):
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = None
        passed = True
        for balanced in (False, True):
            rows = []
            for sample in SAMPLES:
                row = run(sample, balanced)
                rows.append(row)
                if not writer:
                    writer = csv.DictWriter(stream, row, delimiter=";")
                    writer.writeheader()
                writer.writerow(row)
                stream.flush()
                print(row["cas"], row["statut"], row["variantes"], row["codes"], row["detail"], flush=True)
            ok = [r for r in rows if r["statut"] == "OK"]
            passed = passed and len(ok) == len(rows)
            print(rows[0]["mode"], f"{len(ok)}/{len(rows)}", "trios distincts", sum(r["trio_distinct"] for r in ok))
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    raise SystemExit(main(parser.parse_args().csv))
