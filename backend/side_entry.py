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


def _west(p):
    """Replace a north-facing door by a true side opening and hinged leaf."""
    _, depth, a = _sides(p)
    entry = next(c for c in p["cells"] if c["role"]=="entry")
    kitchen = next(c for c in p["cells"] if c["role"]=="kitchen")
    front = next(o for o in p["openings"] if o["kind"]=="door" and not o["b"])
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
        arc = [(a+round(width*sin(radians(j))), hinge-round(width*cos(radians(j)))) for j in range(0,91,3)]
        swing = [(a,hinge)] + arc
        sill = hinge-width
        if (not floor.covers(Polygon(swing)) or
                any(s.intersects(box(a,sill-50,a+width,hinge+50)) for s in obstructions)):
            continue
        front.update(box=[0,sill-50,a,hinge+50],swing=swing)
        g["doors"].extend([outline(0,sill-50,a,sill),outline(0,hinge,a,hinge+50),
                           outline(a,hinge,a+width,hinge+36),arc])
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
