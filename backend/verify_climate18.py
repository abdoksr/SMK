"""Compare P17 and P18 drawings independently of their recorded assessments.

In backend, run verify_quality17.py --draw /path/to/backend | gzip > v.jsonl.gz
for each revision, then python verify_climate18.py p17.jsonl.gz p18.jsonl.gz.
No network calls, account or writes. Exclusions are checked and printed.
"""
import argparse
from collections import Counter
import gzip
import json

from shapely import Polygon, box
from residential_climate import diagnostics


def compare_floor(a, b):
    """Verify the architectural delta on the drawing, independently of metadata."""
    for name in ("label", "width", "depth", "cells", "objects", "elevation_mm", "height_mm", "court_mm"):
        if a[name] != b[name]:
            raise AssertionError(f"Changed {name}")
    old, new = a["openings"], b["openings"]
    if old != [o for o in new if not o.get("court_landing_bay")]:
        raise AssertionError("Earlier openings altered")
    added = [o for o in new if o.get("court_landing_bay")]
    if not added:
        return 0
    if len(added) != 1 or not b["court_mm"]:
        raise AssertionError("Unexpected added windows")
    window, = added
    x, y, r, t = window["box"]
    a0, b0, c0, _ = b["court_mm"]
    room, = [c for c in b["cells"] if c["number"] == window["a"]]
    if (room["role"] != "corridor" or window["kind"] != "window" or window["b"] != 0
            or t != b0 or not a0 <= x < r <= c0 or r-x != 900):
        raise AssertionError("Opening outside a landing or court")
    area = box(x, y, r, t)
    approach = box(x, y-800, r, y)
    obstacles = [Polygon(o["polygon"]) for o in b["objects"]]
    obstacles += [Polygon(o["swing"]) for o in new if o.get("swing")]
    if not Polygon(room["polygon"]).covers(approach) or any(approach.intersection(o).area for o in obstacles):
        raise AssertionError("No clear approach")
    for floor, target in [(a, area.area), (b, 0)]:
        if sum(area.intersection(Polygon(w)).area for w in floor["geometry"]["walls"]) != target:
            raise AssertionError("Wall cut does not match the added bay")
    return 1


def inspect_fronts(floor, side):
    """Independent test of declared public faces and direct window sightlines.

    Project rays to the INSIDE plane of the wall, clip against the reveal and
    check the part inside the room. This does not use the production union of
    the wall opening and the room.
    """
    from shapely import contains_xy, covers, linestrings
    width = round(floor["width"]*1000)
    court = floor["court_mm"]
    spans = []
    for o in floor["openings"]:
        if o["a"] and o["b"]:
            continue
        x,y,r,t = o["box"]
        if y == 0 and 0 <= x < r <= width:
            axis, inner, outer = 1,t,y
        elif court and ((t == court[1] or y == court[3]) and court[0] <= x < r <= court[2]):
            axis, inner, outer = (1,y,t) if t == court[1] else (1,t,y)
        elif court and ((r == court[0] or x == court[2]) and court[1] <= y < t <= court[3]):
            axis, inner, outer = (0,x,r) if r == court[0] else (0,r,x)
        elif o["kind"] == "window" and ((side == "left" and x == 0) or (side == "right" and r == width)):
            axis, inner, outer = (0,r,x) if x == 0 else (0,x,r)
        else:
            raise AssertionError("Opening on undeclared neighbour boundary")
        if o["kind"] == "window":
            spans.append((o["a"] or o["b"],axis,inner,outer,(x,r) if axis else (y,t)))
    totals = Counter(exterior_windows=len(spans))
    for room in floor["cells"]:
        n = room["number"]
        if room["role"] not in ("bedroom","living","family","kitchen","office","library","wc","bathroom","bath"):
            continue
        poly = Polygon(room["polygon"])
        a,b,c,d = poly.bounds
        if room["role"] in ("wc","bathroom","bath"):
            if not any(cell == n for cell,*_ in spans):
                totals["wet_without_window"] += 1
                if (not court and not side and b>200 and floor["elevation_mm"]==0
                        and any(u["role"] in ("retail","garage") for u in floor["cells"])):
                    totals["wet_without_public_face"] += 1
            continue
        xx = [a+(c-a)*(2*i+1)/14 for i in range(7) for _ in range(7)]
        yy = [b+(d-b)*(2*j+1)/14 for _ in range(7) for j in range(7)]
        probes = [(x,y) for x,y,ok in zip(xx,yy,contains_xy(poly,xx,yy)) if ok]
        rays = []
        for cell,axis,inner,outer,(lo,hi) in spans:
            if cell != n:
                continue
            for pt in probes:
                if (pt[axis]-inner)*(inner-outer) <= 0:
                    continue
                for fraction in (.1,.5,.9):
                    q = lo+fraction*(hi-lo)
                    cross = q+(pt[1-axis]-q)*(inner-outer)/(pt[axis]-outer)
                    if lo <= cross <= hi:
                        rays.append([pt, (cross,inner) if axis else (inner,cross)])
        visible = set()
        if rays:
            visible = {start for (start,_),ok in zip(rays,covers(poly,linestrings(rays))) if ok}
        totals["samples"] += len(probes)
        totals["visible"] += len(visible)
    return totals


def compare(before, after):
    from verify_p14 import CASES as old
    from verify_p16 import CASES as new
    expected = {"60/"+c.key for c in old} | {"30/"+c.key for c in new}
    sides = {"30/"+c.key: "left" if c.side == "right" else "right" for c in new if c.space == "A"}
    modes = {mode: dict(mode=mode, before=Counter(), after=Counter(), excluded=[], measured=0,
                        checked_cuts=0, improved_plans=0, independent=Counter()) for mode in ("standard", "balanced")}
    seen = set()
    for s,t in zip(before, after, strict=True):
        m, k, _, a = json.loads(s)
        n, j, _, b = json.loads(t)
        if (m,k) != (n,j) or (m,k) in seen or len(a) != len(b):
            raise AssertionError("Paired draws differ "+k)
        seen.add((m,k))
        stats = modes["balanced" if m else "standard"]
        if len(a) != 3:
            stats["excluded"].append(k)
        for first, second in zip(a,b,strict=True):
            try:
                stats["checked_cuts"] += sum(compare_floor(u,v) for u,v in zip(first,second,strict=True))
            except AssertionError as err:
                raise AssertionError(k) from err
            totals = []
            for version, stack in (("before",first), ("after",second)):
                summary = diagnostics(stack)["summary"]
                totals.append(summary)
                stats[version].update({key:value for key,value in summary.items() if key != "depth_max_mm"})
            prev, curr = totals
            audit = Counter()
            for floor in second:
                audit.update(inspect_fronts(floor, sides.get(k)))
            for field in ("visible","samples"):
                if audit[field] != curr[field]:
                    raise AssertionError(f"Independent ray check {field} {k} {audit[field]} vs {curr[field]}")
            stats["independent"].update(audit)
            if any(curr[key] < prev[key] for key in ("direct_window","dual_direct","dual_total","visible","landing_visible")):
                raise AssertionError("Regression "+k)
            stats["improved_plans"] += curr["dual_total"] > prev["dual_total"]
            stats["measured"] += 1
    if seen != {(m,k) for m in (False,True) for k in expected}:
        raise AssertionError("Incomplete or different corpus")
    return list(modes.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("p17")
    parser.add_argument("p18")
    args = parser.parse_args()
    with gzip.open(args.p17,"rt",encoding="utf-8") as a, gzip.open(args.p18,"rt",encoding="utf-8") as b:
        print(json.dumps(compare(a,b),indent=2))
