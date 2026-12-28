"""Comparer le conseil sur exactement les mêmes dessins, hors réseau.

Dans backend/ de P17, indiquer le chemin du backend P16 (c3829f8) :
python verify_quality17.py --draw /chemin/vers/P16/backend | python verify_quality17.py

Pour comparer également les deux moteurs, enregistrer les dessins de référence
et comparer à ceux régénérés par P17, sans réemployer les notes des moteurs :
python verify_quality17.py --draw /chemin/vers/P16/backend | gzip > /tmp/p16.jsonl.gz
python verify_quality17.py --draw . | python verify_quality17.py --compare /tmp/p16.jsonl.gz

La première commande émet le corpus synthétique en JSONL sur stdout, sans
écriture. La seconde relit les dessins. Refus et absences de trois choix
restent dénombrés à part. Ce test de classement ne mesure ni la génération
ni la conformité. La première variante conseillée départage les ex æquo.
"""
import argparse
import gzip
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import sys


def draw(backend):
    sys.path.insert(0, str(backend.resolve()))
    import guide
    import verify_p14 as old
    import verify_p16 as new
    if Path(guide.__file__).resolve().parent != backend.resolve():
        raise RuntimeError("Mauvaise version de guide")
    for mode in (False, True):
        for c in old.CASES:
            report, stacks, _ = old.converse(guide, c, mode)
            print(json.dumps([mode, "60/"+c.key, report["choices"], stacks]), flush=True)
        for c in new.CASES:
            turns = []
            answers = dict(street=str(c.w), side=c.side, section="yes", use="shop" if c.shop else "home",
                           rooms=str(c.beds), privacy="no")
            for _ in range(16):
                report, stacks = guide.Conversation(c.text, turns, None, "fr", mode).run()
                if not report["question"]:
                    break
                key = report["question"]["key"]
                turns.append(dict(key=key, value=answers[key]))
            print(json.dumps([mode, "30/"+c.key, report["choices"], stacks]), flush=True)


def selected(choices):
    return next(i for i, c in enumerate(choices) if c["measures"]["preferred"])


def totals(rows):
    return dict(exposed=sum(len(f["quality"]["views"]) for f in rows),
                no_bay=sum(len(f["quality"]["blind"]) for f in rows),
                protected=sum(f["screened"] for f in rows), service=sum(f["service"] for f in rows),
                min_light_cm_m2=round(mean(f["quality"]["light_min_cm_m2"] for f in rows), 3),
                circulation_pct=round(mean(f["quality"]["circulation_pct"] for f in rows), 3),
                circulation_m2=round(mean(f["circulation_m2"] for f in rows), 3))


def check_rays(stack, quality):
    """Témoins indépendants, confrontés aux murs exportables du dessin P16."""
    from shapely import LineString, Point, Polygon
    by_level = {p["label"]: p for p in stack}
    for v in quality["views"]:
        p = by_level[v["level"]]
        ray = LineString([v["start_mm"], v["end_mm"]])
        for layer in ("walls", "partitions"):
            if any(ray.intersects(Polygon(poly)) for poly in p["geometry"][layer]):
                raise AssertionError("Témoin traversant un mur")
        for field, point in (("from_room", ray.coords[0]), ("room", ray.coords[-1])):
            if not any(c["name"] == v[field] and Polygon(c["polygon"]).contains(Point(point))
                       for c in p["cells"]):
                raise AssertionError("Extrémité hors pièce")


def audit(lines):
    import residential_edit
    import verify_p14 as old
    import verify_p16 as new
    expected = {"60/"+c.key for c in old.CASES} | {"30/"+c.key for c in new.CASES}
    data = {False: {}, True: {}}
    for line in lines:
        mode, key, choices, stacks = json.loads(line)
        if key in data[mode]:
            raise ValueError("Doublon "+key)
        if len(stacks) != 3 or len(choices) != 3:
            data[mode][key] = None
            continue
        before = selected(choices)
        residential_edit.compare(choices, stacks)
        measures = [c["measures"] for c in choices]
        for f, stack in zip(measures, stacks):
            check_rays(stack, f["quality"])
        after = selected(choices)
        a, b = measures[before], measures[after]
        if (any(b[k] < a[k] for k in ("screened", "service"))
                or b["circulation_m2"] > a["circulation_m2"]
                or b["quality"]["circulation_pct"] > a["quality"]["circulation_pct"]
                or b["quality"]["light_min_cm_m2"] < a["quality"]["light_min_cm_m2"]
                or any(len(b["quality"][k]) > len(a["quality"][k]) for k in ("views", "blind"))):
            raise AssertionError("Conseil dégradé "+key)
        data[mode][key] = (a, b, before != after, measures)
    for mode, results in data.items():
        if set(results) != expected:
            raise ValueError("Corpus incomplet ou différent")
        rows = [values for values in results.values() if values]
        yield dict(mode="balanced" if mode else "standard", trios=len(rows),
                   excluded=[k for k, values in results.items() if not values],
                   checked_rays=sum(len(f["quality"]["views"]) for *_, choices in rows for f in choices),
                   changed=[k for k, values in results.items() if values and values[2]],
                   p16=totals([r[0] for r in rows]), p17=totals([r[1] for r in rows]),
                   distinct_best=Counter(tag for *_, choices in rows
                                         for tag in ("best_privacy","best_light","best_circulation")
                                         if not all(f["quality"][tag] for f in choices)))


def opposed_doors(stack):
    """Intersection réelle des passages nets escalier/chambre de part et d'autre du palier."""
    from shapely import Polygon, LineString
    count = 0
    for p in stack:
        rooms = {c["number"]: c for c in p["cells"]}
        hall = p["level"]["landing_cell"]
        stair = p["level"]["stairs"]["cell"]
        x, y, right, _ = next(o["box"] for o in p["openings"] if o["kind"] == "open"
                               and {o["a"], o["b"]} == {hall, stair})
        for o in p["openings"]:
            if o["kind"] != "door" or hall not in (o["a"], o["b"]):
                continue
            room = o["b"] if o["a"] == hall else o["a"]
            if not room or rooms[room]["role"] != "bedroom":
                continue
            l, low, r, high = o["box"]
            if r-l < high-low or high >= y:
                continue
            start = max(x, (l+r-o["clear"])/2)
            end = min(right, (l+r+o["clear"])/2)
            if end > start:
                centre = (start+end)/2
                segment = LineString(((centre, high), (centre, y)))
                count += Polygon(rooms[hall]["polygon"]).covers(segment)
    return count


def night_comparison(before, after):
    from residential_quality17 import assess
    import verify_p14 as old
    import verify_p16 as new
    expected = {"60/"+c.key for c in old.CASES} | {"30/"+c.key for c in new.CASES}

    def drawings(lines, reference=None):
        # Agrégation par trio. Ne pas conserver deux corpus complets en RAM.
        results = {False: {}, True: {}}
        for line in lines:
            mode, key, choices, stacks = json.loads(line)
            if key in results[mode]:
                raise ValueError("Doublon "+key)
            if len(stacks) != 3 or (reference is not None and not reference[mode][key]):
                results[mode][key] = None
                continue
            metrics = Counter()
            preferred = selected(choices)
            for index, stack in enumerate(stacks):
                q = assess(stack)
                check_rays(stack, q)
                metrics.update(drawings=1, aligned_stairs=opposed_doors(stack),
                               views=len(q["views"]), offsets=len(q["night_offsets"]),
                               stair_views=sum(v["from_room"] in ("Escalier","Stairs") for v in q["views"]),
                               recommended_views=len(q["views"]) if preferred == index else 0,
                               blind=len(q["blind"]))
            results[mode][key] = metrics
        if any(set(rows) != expected for rows in results.values()):
            raise ValueError("Corpus incomplet ou différent")
        return results

    def count(rows, keys):
        metrics = Counter()
        for k in keys:
            metrics.update(rows[k])
        return metrics

    p16 = drawings(before)
    p17 = drawings(after, p16)
    for mode, base in p16.items():
        keys = sorted(k for k, metrics in base.items() if metrics)
        if any(not p17[mode][k] for k in keys):
            raise ValueError("Variante perdue")
        yield dict(mode="balanced" if mode else "standard", trios=len(keys),
                   p16=count(base, keys), p17=count(p17[mode], keys),
                   more_views=[k for k in keys if p17[mode][k]["views"] > base[k]["views"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--draw", type=Path)
    group.add_argument("--compare", type=Path)
    args = parser.parse_args()
    if args.draw:
        draw(args.draw)
    elif args.compare:
        with gzip.open(args.compare, "rt", encoding="utf8") as baseline:
            for row in night_comparison(baseline, sys.stdin):
                print(json.dumps(row))
    else:
        for row in audit(sys.stdin):
            print(json.dumps(row))
