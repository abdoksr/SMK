"""Lateral front doors for verified rectangular floor plans. Units are mm."""
from copy import deepcopy
from math import cos, radians, sin

from shapely import LineString, Polygon, box, union_all

from plan_changes import _refresh
from plan_geometry import reflect
from studio_plan import outline, rect


def _sides(p):
    return [round(p["envelope"][key]*1000) for key in ("width","depth","wall")]


def _reflect_day(p, entry, kitchen, wall):
    """Exchange adjoining open zones. Keep the living and sleeping areas fixed."""
    e, k = Polygon(entry["polygon"]), Polygon(kitchen["polygon"])
    both = e.union(k)
    if (not both.equals(both.envelope) or both.bounds[0] != wall or
            k.bounds[2] != e.bounds[0] or k.bounds[1::2] != e.bounds[1::2]):
        raise ValueError("Non-rectangular or closed entry")
    edge = round(wall+both.bounds[2])

    def flip(line):
        return [(edge-x,y) for x,y in line]

    ids = {entry["number"], kitchen["number"]}
    g = p["geometry"]
    for cell in (entry, kitchen):
        cell["polygon"] = flip(cell["polygon"])
    for obj in p["objects"]:
        if obj["cell"] in ids:
            obj["polygon"] = flip(obj["polygon"])
    g["fixtures"] = [flip(v) if both.covers(LineString(v)) else v for v in g["fixtures"]]
    for o in p["openings"]:
        if o["kind"] == "window" and o["a"] in ids:
            outer = box(*o["box"])
            g["windows"] = [flip(v) if outer.covers(LineString(v)) else v for v in g["windows"]]
            x,y,r,t = o["box"]
            o["box"] = [edge-r,y,edge-x,t]


def _wall_piers(p):
    """Rebuild all four walls from actual opening intervals, including jambs."""
    width, depth, a = _sides(p)
    walls = []
    apertures = [op["box"] for op in p["openings"] if not op["b"]]
    for vertical, position in ((0,0), (0,depth-a), (1,0), (1,width-a)):
        start, end = (a,depth-a) if vertical else (0,width)
        gaps = sorted((b[vertical],b[vertical+2]) for b in apertures if
                      b[1-vertical] == position and b[3-vertical] == position+a)
        for lo,hi in gaps+[(end,end)]:
            if start >= lo or hi > end:
                raise ValueError("Invalid pier")
            walls.append(rect(position,start,position+a,lo) if vertical else
                         rect(start,position,lo,position+a))
            start = hi
    p["geometry"]["walls"] = walls


def wall_opening(a, hinge, width):
    """Measured west jambs, leaf, swing sector and box of a side door."""
    arc = [(a+round(width*sin(radians(j))), hinge-round(width*cos(radians(j)))) for j in range(0,91,3)]
    sill = hinge-width
    paths = [outline(0,sill-50,a,sill), outline(0,hinge,a,hinge+50),
             outline(a,hinge,a+width,hinge+36), arc]
    return [0,sill-50,a,hinge+50], [(a,hinge)] + arc, paths


def _west(p):
    """Replace a north-facing door by a true side opening and hinged leaf."""
    _, depth, a = _sides(p)
    entry = next(c for c in p["cells"] if c["role"]=="entry")
    kitchen = next(c for c in p["cells"] if c["role"]=="kitchen")
    front = next(o for o in p["openings"] if o["kind"]=="door" and not o["b"])
    if front["a"] == entry["number"] and front["box"][0] == 0:
        # Already solved with a side-facing entry and longitudinal landing.
        return p
    if front["a"] != entry["number"] or front["box"][3]!=depth:
        raise ValueError("No northern front")
    if Polygon(entry["polygon"]).bounds[0] != a:
        _reflect_day(p, entry, kitchen, a)
    floor = Polygon(entry["polygon"])
    left, bottom, right, top = map(round,floor.bounds)
    width = front["clear"]
    g = p["geometry"]
    if left != a or top-bottom < width+300 or right-left < width+50:
        raise ValueError("Insufficient side return")
    # Drop only the old jamb/leaf symbols, leaving all internal doors intact.
    old = union_all([box(*front["box"]),Polygon(front["swing"])]).buffer(42)
    g["doors"] = [v for v in g["doors"] if not old.covers(LineString(v))]
    obstructions = [Polygon(o["polygon"]) for o in p["objects"] if o["cell"]==entry["number"]]
    candidates = [top-150, (top+bottom+width)//2, bottom+width+150]
    for hinge in candidates:
        bounds, swing, paths = wall_opening(a, hinge, width)
        sill = hinge-width
        if (not floor.covers(Polygon(swing)) or
                any(s.intersects(box(a,sill-50,a+width,hinge+50)) for s in obstructions)):
            continue
        front.update(box=bounds,swing=swing)
        g["doors"].extend(paths)
        _wall_piers(p)
        _refresh(p,{entry["number"], kitchen["number"]})
        return p
    raise ValueError("No verified opening")


def transverse(candidates, east, north_living):
    """Start from a canonical west-side kitchen. Reflect only complete drawings."""
    for plan in candidates:
        try:
            p = _west(deepcopy(plan))
        except (ValueError, StopIteration):
            continue
        yield reflect(p, east=east, south=north_living)


def transpose(plan):
    """Map a solution from a swapped footprint by reflecting over x=y."""
    def flip(line):
        return [(y,x) for x,y in line]

    plan["width"], plan["depth"] = plan["depth"], plan["width"]
    plan["envelope"] = dict(plan["envelope"],width=plan["width"],depth=plan["depth"])
    for c in plan["cells"]:
        c["polygon"] = flip(c["polygon"])
        c["label"] = tuple(reversed(c["label"]))
    for o in plan["objects"]:
        o["polygon"] = flip(o["polygon"])
    for o in plan["openings"]:
        x,y,r,t = o["box"]
        o["box"] = [y,x,t,r]
        o["swing"] = flip(o["swing"])
    for k, lines in plan["geometry"].items():
        plan["geometry"][k] = [flip(line) for line in lines]
    dims = [(1-v,lo,hi,ax,witness) for v,lo,hi,ax,witness in plan["dimensions"]]
    plan["dimensions"] = [dims[1],dims[0]]+dims[2:]
    return plan


def _fit_span(data, length):
    """Share the difference between ideal and available widths within room bounds."""
    widths = [d[-1] for d in data]
    difference = length - sum(widths)
    capacity = [high - width if difference > 0 else width - low
                for (_, _, low, high, _), width in zip(data, widths)]
    remaining = sum(capacity)
    if remaining < abs(difference):
        return None
    for i, slack in enumerate(capacity):
        if not difference:
            break
        adjustment = round(difference * slack / remaining)
        widths[i] += adjustment
        difference -= adjustment
        remaining -= slack
    return widths


def axial(rows, private, iw, ih, t, door):
    """Fit a side entrance facing the end of a horizontal hall.

    Reserve the northern façade for the entry and private rooms. The hall
    reaches at least the farthest door jamb. A short WC bay sits below it,
    letting the living room wrap around the end and meet the kitchen along
    the south façade. Dimensions and calculations are in mm and mm².
    """
    from apartment_search import _span, minimum

    if any(r.get("closed") for r in rows):
        return
    south = [r for r in private if r["role"] == "wc"]
    north = sorted((r for r in private if r["role"] != "wc"), key=lambda r: -r["target"])
    if not north or len(south) > 1:
        return
    targets = {r["role"]: r["target"] for r in rows}
    net = iw*ih - t*len(private)*6000
    scale = min(1.047, max(.953, net/sum(r["target"] for r in rows)))
    limits = [minimum(r, door) for r in north]
    south_limits = [minimum(r, door) for r in south]
    results = []
    for nd in range(max(m[1] for m in limits), min(5800, ih-2*t-door-2450)+1, 25):
        nband = _span(north, limits, nd, True, scale, door, t)
        if not nband:
            continue
        for ch in range(door, min(1550, ih-nd-2*t-2450)+1, 25):
            sd = ih-nd-2*t-ch
            day = sd+t
            eh = ih-day
            ew = max(round(targets["entry"]*scale/eh), max(door, 900)+50)
            if ew*eh*100 > 105*targets["entry"]:
                continue
            widths = _fit_span(nband[0], iw-ew-len(north)*t)
            if not widths:
                continue
            sband = _span(south, south_limits, sd, False, scale, door, t)
            if not sband:
                continue
            kw = round(targets["kitchen"]*scale/day)
            # 125 mm return and 50 mm per jamb, as in plan_geometry.apartment.
            cw = max(iw-widths[0]+door+225-ew, round(targets["corridor"]*scale/ch))
            if cw*ch*100 > 105*targets["corridor"] or iw-ew-cw < door:
                continue
            service = [(r["number"], w, h) for r, h, _, _, w in sband[0]]
            if kw < 1800 or ew+cw-sband[1]-kw < 2500:
                continue
            if any(sd-h <= t or w < door+100 for _, w, h in service):
                continue
            # Deduct all four sides of the freestanding WC bay, including sill.
            living = (iw-kw)*day + (iw-ew-cw)*ch - sum((w+2*t)*(h+2*t) for _, w, h in service)
            if not 95*targets["living"] <= living*100 <= 105*targets["living"]:
                continue
            cost = (abs(living-targets["living"]) + abs(ew*eh-targets["entry"])
                    + abs(cw*ch-targets["corridor"]))
            bays = [(r["number"], w, nd) for r, w in zip(north, widths)]
            solution = {"south": service, "north": bays, "sd": sd, "nd": nd, "ch": ch,
                        "cw": cw, "ew": ew, "kw": kw, "day": day, "lateral": True, "axial": True}
            results.append((cost, solution))
    # Try distinct hall lengths and bay depths before nearby refinements.
    ranked = sorted(results, key=lambda pair: pair[0])
    seen, deferred = [], []
    for _, solution in ranked:
        if any(abs(solution["cw"]-s["cw"]) < door/2 and
               abs(solution["nd"]-s["nd"]) < 100 for s in seen):
            deferred.append(solution)
            continue
        seen.append(solution)
        if len(seen) == 8:
            break
    yield from (seen+deferred)[:8]
