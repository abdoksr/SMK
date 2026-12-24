"""Frozen offline audit. Run from the checkout under test (P9 or P10).

    python scripts/verify_p10.py /tmp/results.csv
    python ../smk-p10/smk/scripts/verify_p10.py /tmp/reference.csv

The corpus is loaded beside this auditor. Engine imports follow the working
directory. No substitutions of the expected dimensions into the parser.
"""
import argparse
from collections import Counter
import csv
from pathlib import Path
import sys
from time import perf_counter

from shapely import Polygon, box, union_all

if __package__:
    from .corpus_p10 import FINGERPRINT, RESERVED, SAMPLES, digest
else:
    from corpus_p10 import FINGERPRINT, RESERVED, SAMPLES, digest

if __name__ == "__main__":
    if not Path("backend/architecture_engine.py").is_file():
        raise SystemExit("Exécuter depuis la racine du dépôt évalué.")
    sys.path.insert(0, str(Path.cwd()))

from scripts.verify_housing import circulation, diversity, verify
from test_puissance_smk import access_faults
from architecture_brief import interpret
from architecture_engine import evaluate

PIN = "7d8734d61f28a40cfeb78a1dd02e7a6440000114b0d56555b90368c3e5e5f342"


def expected_outline(sample):
    """Build the requested boundary without reading the solver's profile."""
    width, depth = [round(v * 1000) for v in sample.size]
    shape = box(0, 0, width, depth)
    side, w, d = sample.cut
    if side:
        left = {"nord-est": width-w, "nord-ouest": 0, "central": (width-w)//2}[side]
        shape = shape.difference(box(left, depth-d, left+w, depth))
    return shape


def shell_faults(sample, plan):
    """The whole footprint must be accounted for once, including thresholds."""
    shape = expected_outline(sample)
    rooms = {r["number"]: Polygon(r["polygon"]) for r in plan["cells"]}
    if len(rooms) != len(plan["cells"]) or 0 in rooms:
        yield "identifiants de pièce"
    walls = [Polygon(p) for p in plan["geometry"]["walls"]]
    partitions = [Polygon(p) for p in plan["geometry"]["partitions"]]
    shell = shape.difference(shape.buffer(-250, join_style="mitre"))
    patio = [r["number"] for r in plan["cells"] if r["role"] == "patio"]
    if patio:
        court = rooms[patio[0]]
        shell = shell.union(court.buffer(250, join_style="mitre").difference(court))
    facade = list(walls)
    areas = list(rooms.values()) + walls + partitions
    roles = {r["number"]: r["role"] for r in plan["cells"]}
    lit = set()
    usable = []
    for op in plan["openings"]:
        a, b = op["a"], op["b"]
        width = max(op["box"][2]-op["box"][0], op["box"][3]-op["box"][1])
        if a == b or any(n != 0 and n not in rooms for n in (a, b)):
            yield "référence d’ouverture"
            continue
        if op["kind"] == "open":
            # A short zero-thickness segment may just be an elbow of a
            # shared boundary. Never give it credit as a walkable link.
            l, lower, r, top = op["box"]
            if 0 in (a, b) or op["clear"] > width:
                yield "limite ouverte incohérente"
            if min(r-l, top-lower) == 0:
                if op["clear"] >= 800:
                    usable.append(op)
                continue
            if op["clear"] < 800:
                yield "passage ouvert dans une cloison trop étroit"
        if op["kind"] in ("open", "door") and op["clear"] >= 800:
            usable.append(op)
        if op["kind"] == "door" and not 800 <= op["clear"] <= width-100:
            yield "largeur nette après huisserie"
        opening = box(*op["box"])
        areas.append(opening)
        courtyard = bool(set(patio).intersection((a, b)))
        if not a or not b or courtyard:
            facade.append(opening)
        if any(n and opening.intersection(rooms[n].boundary).length < width for n in (a, b)):
            yield "ouverture partiellement hors pièce"
        if op["kind"] == "window":
            if a and b and not courtyard:
                yield "fenêtre sans façade"
            lit.update((a, b))
    yield from access_faults(dict(plan, openings=usable))
    surface = union_all(areas)
    if not surface.equals(shape):
        yield "emprise ou recoin non affecté"
    if surface.area != sum(part.area for part in areas):
        yield "recouvrement des pièces, murs ou seuils"
    if not union_all(facade).equals(shell):
        yield "épaisseur ou continuité des murs extérieurs"
    for n, role in roles.items():
        if role in {"living", "bedroom"} and n not in lit:
            yield "baie manquante dans le séjour ou une chambre"
    if sample.cut[0]:
        if not any(o["kind"] == "open" and {roles.get(o["a"]), roles.get(o["b"])} == {"kitchen", "living"}
                   for o in plan["openings"]):
            yield "cuisine non ouverte sur le séjour"


def failures(sample, parsed, report, plans, rounded):
    # Reuse the P9 controls unchanged. Their exterior test uses the bounding
    # box, so also identify a north door opening onto a central U-shaped recess.
    for fault in verify(sample, parsed, report, plans, rounded):
        if fault == "orientation de l’entrée" and sample.cut[0] and plans:
            if all(north_access(sample, p) for p in plans):
                continue
        yield fault
    if not plans or sample.refusal:
        return
    if report.get("via_living") or report.get("requires_living_consent"):
        yield "passage non autorisé"
    ids = [p["id"] for p in plans]
    if len(plans) > 3 or len(set(ids)) != len(ids) or ids != [v["id"] for v in report["variants"]]:
        yield "identification des variantes"
    for p in plans:
        yield from shell_faults(sample, p)


def north_access(sample, plan):
    """Only horizontal, outward-facing doors on an actual north boundary count."""
    outline = expected_outline(sample)
    entries = {c["number"] for c in plan["cells"] if c["role"] == "entry"}
    for o in plan["openings"]:
        if o["kind"] != "door" or 0 not in (o["a"], o["b"]) or not entries.intersection((o["a"], o["b"])):
            continue
        l, b, r, t = o["box"]
        if (t-b == 250 and r-l >= 900 and outline.covers(box(l, b, r, t)) and
                not outline.intersection(box(l, t, r, t+1)).area):
            return True
    return False


def exercise(sample, mode):
    result = dict(mode=mode, cas=sample.code, groupe="réserve" if sample.code in RESERVED else "principal",
                  famille=sample.title.rsplit(" ", 1)[0], texte_sha256=digest(sample.text),
                  attendu=sample.refusal or "plan", statut="ERREUR", secondes=None, variantes=0,
                  geometries=0, graphes=0, liaisons=0, distance_min=None, trio_distinct=False, codes="",
                  detail="", arrondi_historique="")
    try:
        begin = perf_counter()
        parsed = interpret(sample.text, "fr")
        report, plans = evaluate(sample.text, parsed["rooms"], parsed.get("envelope") or {}, "fr",
                                 balanced=mode == "équilibré")
        result.update(secondes=round(perf_counter()-begin, 4), variantes=len(plans),
                      codes="|".join(i["id"] for i in report["issues"]))
        rounded = []
        faults = sorted(set(failures(sample, parsed, report, plans, rounded)))
        if plans:
            distinct, gaps = diversity(plans)
            result.update(geometries=distinct, distance_min=round(min(gaps), 6) if gaps else None)
        if len(plans) == 3:
            graphs, links, _, _ = circulation(plans)
            result.update(graphes=graphs, liaisons=links,
                          trio_distinct=not faults and distinct == graphs == links == 3 and min(gaps) >= .10)
        result.update(statut="ECHEC" if faults else "OK", detail=" | ".join(faults),
                      arrondi_historique=" | ".join(rounded))
    except Exception as exc:  # An exception cannot pass a refusal case either.
        result["detail"] = f"{type(exc).__name__} {exc}"
    return result


def main(path):
    if FINGERPRINT != PIN:
        raise ValueError("Corpus ou répartition modifiée")
    passed = True
    print("SHA256", FINGERPRINT, flush=True)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = None
        for mode in ("standard", "équilibré"):
            rows = []
            for s in SAMPLES:
                r = exercise(s, mode)
                if writer is None:
                    writer = csv.DictWriter(stream, r, delimiter=";")
                    writer.writeheader()
                writer.writerow(r)
                stream.flush()
                rows.append(r)
            for group in ("principal", "réserve", "ensemble"):
                batch = [r for r in rows if group == "ensemble" or r["groupe"] == group]
                ok = [r for r in batch if r["statut"] == "OK"]
                metrics = Counter("dessins" if r["attendu"] == "plan" else "refus" for r in ok)
                print(mode, group, f"{len(ok)}/{len(batch)}", dict(metrics),
                      "variantes", sum(r["variantes"] for r in ok), "trios", sum(r["trio_distinct"] for r in ok),
                      flush=True)
            passed = passed and all(r["statut"] == "OK" for r in rows)
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    raise SystemExit(main(parser.parse_args().csv))
