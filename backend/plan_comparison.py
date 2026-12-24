"""Transparent, geometry-derived heuristics for comparing feasible sketches.

These scores cannot offset or replace a failing geometric constraint. Window
frontage is a proxy for the opportunity for daylight, not a solar calculation.
"""
from math import hypot

from shapely import LineString, Polygon, union_all

WEIGHTS = dict(area=40, daylight=20, privacy=15, circulation=15, storage=10)


def _mean(items):
    return sum(items)/len(items) if items else 0


def _point(op):
    x, y, r, t = op["box"]
    return (x+r)/2, (y+t)/2


def quality(plan, tr):
    cells = plan["cells"]
    ops = plan["openings"]
    errors = [abs(c["area_mm2"]/1e6/c["requested"]-1)*100 for c in cells]
    doors = [o for o in ops if o["kind"] == "door"]
    clear = min(o["clear"] for o in doors)
    entry = next(o for o in doors if not o["b"] or not o["a"])
    front = _point(entry)
    origin = entry["a"] or entry["b"]
    diagonal = hypot(plan["width"], plan["depth"])*1000
    window_span = {}
    for o in ops:
        if o["kind"] == "window":
            n = o["a"] or o["b"]
            window_span[n] = window_span.get(n, 0) + o["clear"]/1000
    # A comparison convention, not a legal threshold or a daylight simulation.
    useful = [c for c in cells if c["role"] in ("living", "kitchen", "bedroom", "office", "meeting", "reception")]
    light = [min(1, window_span.get(c["number"], 0)/(c["area_mm2"]/1e6*.12)) for c in useful]
    private = [obj for obj in plan["objects"] if obj["kind"] in ("bed", "toilet", "shower")]
    # Test direct sightlines from the entrance with interior doors open.
    blockers = [Polygon(p) for p in plan["geometry"]["partitions"]+plan["geometry"]["walls"]]
    blockers += [Polygon(o["polygon"]) for o in plan["objects"] if o["kind"] == "wardrobe"]
    screen = union_all(blockers)
    shielded = sum(LineString([front, Polygon(obj["polygon"]).centroid.coords[0]]).intersects(screen)
                   for obj in private)
    # Shortest door-to-door routes in the graph, not a simulation of pedestrian traffic.
    nodes = [o for o in ops if o["kind"] != "window" and o["clear"] >= 800]
    distances = {nodes.index(entry): 0.0}
    pending = set(range(len(nodes)))
    while pending:
        i = min(pending, key=lambda k: distances.get(k, float("inf")))
        if i not in distances:
            break
        pending.remove(i)
        for j in pending:
            if ({nodes[i]["a"], nodes[i]["b"]} & {nodes[j]["a"], nodes[j]["b"]}) - {0}:
                x, y = _point(nodes[i])
                r, t = _point(nodes[j])
                d = distances[i]+hypot(x-r, y-t)
                distances[j] = min(distances.get(j, float("inf")), d)
    routes = []
    for c in cells:
        if c["number"] == origin or c["role"] == "corridor":
            continue
        links = [d for i, d in distances.items() if c["number"] in (nodes[i]["a"], nodes[i]["b"])]
        routes.append(min(links, default=diagonal))
    storage_m = sum(max(x2-x, y2-y)/1000 for obj in plan["objects"] if obj["kind"] in ("wardrobe", "storage")
                    for x, y, x2, y2 in [Polygon(obj["polygon"]).bounds])
    sleepers = sum(obj["kind"] == "bed" for obj in plan["objects"])
    corridor = sum(c["area_mm2"] for c in cells if c["role"] == "corridor")/sum(c["area_mm2"] for c in cells)
    values = dict(area=100-max(errors)-_mean(errors), daylight=100*_mean(light),
                  privacy=100*shielded/len(private) if private else 100,
                  circulation=100-50*_mean(routes)/diagonal-100*corridor,
                  storage=min(100, 100*storage_m/(1.2*max(1, sleepers)+.8)))
    metrics = {k: round(max(0, min(100, v)), 2) for k,v in values.items()}
    plan["metrics"] = metrics
    score = round(sum(w*metrics[k] for k,w in WEIGHTS.items())/100, 2)
    reasons = [tr(f"Écart maximal {max(errors):.2f} %", f"Maximum deviation {max(errors):.2f}%"),
               tr(f"Passage net minimal {clear} mm", f"Minimum clear passage {clear} mm"),
               tr(f"Rangements linéaires {storage_m:.2f} m", f"Storage frontage {storage_m:.2f} m"),
               tr(f"Baies extérieures {sum(window_span.values()):.2f} m", f"Window frontage {sum(window_span.values()):.2f} m")]
    kitchen = next((c for c in cells if c["role"] == "kitchen"), None)
    if kitchen:
        x, y = kitchen["label"]
        side = tr("ouest", "west") if x < plan["width"]*500 else tr("est", "east")
        side = (tr("nord", "north") if y > plan["depth"]*500 else tr("sud", "south"))+"-"+side
        reasons.insert(0, tr(f"Cuisine au {side}", f"Kitchen to the {side}"))
    return score, reasons


def different(a, b):
    """Portion of the two plans assigned to different rooms, including recesses."""
    other = {c["number"]: Polygon(c["polygon"]) for c in b["cells"]}
    return sum(Polygon(c["polygon"]).symmetric_difference(other[c["number"]]).area
               for c in a["cells"])/(2e6*a["area"])


def shortlist(plans):
    """Prefer reviewed quality first, then distinct allocations over near duplicates."""
    if not plans:
        return []
    pool = sorted(plans, key=lambda p: (len(p["issues"]), -p["score"]))
    picked = [pool.pop(0)]
    while pool and len(picked) < 3:
        options = [(min(different(p,s) for s in picked), p) for p in pool]
        candidates = [(d,p) for d,p in options if d >= .025]
        if not candidates:
            break
        _, winner = max(candidates, key=lambda pair: (-len(pair[1]["issues"]),
                                                      pair[1]["score"]+min(pair[0],.30)*30))
        picked.append(winner)
        pool.remove(winner)
    return picked
