"""Cross-check a generated rectangular stack before publishing its design views.

The graph describes logical access. It cannot certify headroom, accessibility,
clearances, structure or egress. Tags identify objects within one revision.
"""
from collections import Counter, defaultdict, deque

from shapely import LineString, Polygon, box, union_all


def tags(plan):
    count = Counter()
    n = (plan.get("level") or {}).get("index", 0)
    for o in plan["openings"]:
        k = {"door": "P", "window": "F", "open": "L"}.get(o["kind"], "X")
        count[k] += 1
        yield f"N{n}-{k}{count[k]:02d}"


def operation(o):
    """IFC4 local +Y points along the opened leaf. Hinge at local x-min is left."""
    if o["kind"] == "door" and o.get("folding"):
        return "DOUBLE_DOOR_FOLDING", None
    if o["kind"] == "door" and o.get("swing") and not o.get("sliding"):
        pivot, closed, *_, end = o["swing"]
        dx, dy = (end[i] - pivot[i] for i in (0, 1))
        cx, cy = (closed[i] - pivot[i] for i in (0, 1))
        w = o["clear"]
        if (w > 0 and not dx*dy and not cx*cy and not (dx*cx+dy*cy)
                and abs(dx)+abs(dy) == abs(cx)+abs(cy) == w):
            return ("SINGLE_SWING_LEFT" if cx*dy-cy*dx > 0 else "SINGLE_SWING_RIGHT",
                    (int(dx/w), int(dy/w)))
    # Never infer a sliding direction from an undirected panel.
    return "NOTDEFINED", None


def stroke(o):
    """Identifying segment on both layers of each issued DXF."""
    if o["kind"] == "door" and o.get("swing"):
        return tuple(o["swing"][0]), tuple(o["swing"][-1])
    if o["kind"] == "window":
        x, y, r, t = o["box"]
        if r-x > t-y:
            return (x, (y+t)//2), (r, (y+t)//2)
        return ((x+r)//2, y), ((x+r)//2, t)


def _node(level, room):
    return f"{level}-{room}"


def review(floors):
    """Join only real passages and consecutive aligned stair cores. No window edges."""
    graph = defaultdict(set)
    problems, spaces, entries = [], set(), []
    doors, windows, records = [], [], []

    def link(a, b):
        graph[a].add(b)
        graph[b].add(a)

    previous = None
    for i, p in enumerate(floors):
        level = p["level"]
        stairs = level["stairs"]
        if level["index"] != i:
            problems.append(f"LEVEL_{i}")
        rooms = {c["number"]: Polygon(c["polygon"]) for c in p["cells"]}
        spaces.update(_node(i, c["number"]) for c in p["cells"] if c["role"] != "stairs")
        exterior = box(0, 0, round(p["width"]*1000), round(p["depth"]*1000)).boundary
        fabric = union_all([Polygon(path) for k in ("partitions", "walls") for path in p["geometry"][k]])
        paths = {k: Counter(tuple(map(tuple, path)) for path in p["geometry"][k]) for k in ("doors","windows")}
        physical = set()
        counts = Counter()
        for o, tag in zip(p["openings"], tags(p), strict=True):
            kind, a, b = o["kind"], o["a"], o["b"]
            counts[kind] += 1
            x, y, r, t = o["box"]
            footprint = tuple(o["box"])
            if footprint in physical:
                problems.append(f"DUPLICATE_{tag}")
            physical.add(footprint)
            opening = box(x,y,r,t) if r>x and t>y else LineString([(x,y),(r,t)])
            span = max(r-x, t-y)
            # Each adjacent cell must actually touch the full opening, not just a corner.
            if (kind not in ("door","window","open") or a == b or a not in rooms or (b and b not in rooms)
                    or span <= 0 or opening.intersection(fabric).area > .001
                    or any(opening.intersection(rooms[n].boundary if n else exterior).length < span-.001
                           for n in (a,b))):
                problems.append(f"HOST_{tag}")
                continue
            if kind in ("door", "window"):
                mode, axis = operation(o)
                if kind == "door" and mode == "NOTDEFINED":
                    problems.append(f"OPERATION_{tag}")
                segment = stroke(o)
                marks = paths[kind+"s"]
                if not segment or marks[segment]+marks[segment[::-1]] != 1:
                    problems.append(f"SYMBOL_{tag}")
                if kind == "door" and axis:
                    swing = tuple(map(tuple, o["swing"]))
                    if (marks[swing[1:]] != 1 or span != o["clear"]+100 or
                            not opening.covers(LineString(swing[:2])) or
                            not rooms[a].covers(LineString(segment))):
                        problems.append(f"SWING_{tag}")
                records.append(dict(level=i, tag=tag, kind=kind, a=a, b=b, box=list(footprint),
                                    clear_mm=o["clear"], operation=mode, axis_y=list(axis) if axis else None,
                                    z_mm=level["elevation_mm"] + (900 if kind == "window" else 0)))
            if kind in ("door", "open"):
                if not b:
                    entries.append((i, a))
                if b or (not i and kind == "door"):
                    link(_node(i, a), _node(i, b))
        doors.append(counts["door"])
        windows.append(counts["window"])
        if previous is not None:
            if (stairs["down"] and stairs["opening"] and previous["up"]
                    and stairs["box"] == previous["box"]):
                link(_node(i-1, previous["cell"]), _node(i, stairs["cell"]))
            else:
                problems.append(f"STAIRS_{i}")
        previous = stairs

    if len(entries) != 1 or entries[0][0] != 0:
        problems.append("ENTRANCE")
    root = _node(0, 0)
    routes, pending = {root:[root]}, deque([root])
    while pending:
        start = pending.popleft()
        for node in sorted(graph[start]):
            if node not in routes:
                routes[node] = routes[start]+[node]
                pending.append(node)
    problems.extend("UNREACHABLE_"+n for n in sorted(spaces-routes.keys()))
    return dict(ok=not problems, errors=problems, reachable=len(spaces & routes.keys()), spaces=len(spaces),
                doors=doors, windows=windows, openings=records, routes=routes)


def require(floors):
    result = review(floors)
    if not result["ok"]:
        raise ValueError("Invalid openings: "+", ".join(result["errors"][:4]))
    return result


def compare_scene(report, elements, tolerance_mm=10):
    """Compare emitted centred panels with the actual wall cuts and floor tags."""
    from bim_geometry import DOOR, WINDOW
    from math import isfinite
    expected = {o["tag"]:o for o in report["openings"]}
    for e in elements:
        if e["kind"] not in ("door", "window"):
            continue
        row = expected.pop(e.get("tag"), None)
        if not row or e["kind"] != row["kind"] or e["index"] != row["level"]:
            raise ValueError("Duplicate or unknown panel")
        height = DOOR if row["kind"]=="door" else WINDOW
        if not all(type(e.get(k)) in (int,float) and isfinite(e[k]) for k in ("z","height")):
            raise ValueError("Missing or non-finite panel dimensions")
        if abs(e["height"]-height) > tolerance_mm:
            raise ValueError("Panel height differs: "+row["tag"])
        if (abs(e["z"]-row["z_mm"]) > tolerance_mm or e["operation"] != row["operation"]
                or e["axis_y"] != row["axis_y"]):
            raise ValueError("Panel altitude or operation differs: "+row["tag"])
        x, y, r, t = row["box"]
        if r-x > t-y:
            half = min(t-y, 50)/2
            y,t = (y+t)/2-half,(y+t)/2+half
        else:
            half = min(r-x, 50)/2
            x,r = (x+r)/2-half,(x+r)/2+half
        actual = Polygon(e["polygon"])
        if actual.is_empty or not actual.is_valid or not actual.equals(actual.envelope) or actual.hausdorff_distance(box(x,y,r,t)) > tolerance_mm:
            raise ValueError("Panel position differs: "+row["tag"])
    if expected:
        raise ValueError("Missing panels: "+", ".join(expected))


def mark_dxf(plan, doc, *, verify=False):
    """One indexed line per hinged leaf and window centre on each DXF layer."""
    # Guided and stepped studies can also have a landing. Their sliding or
    # folding leaves use another DXF symbol family, outside rectangular exchange.
    if plan.get("extended") != "levels":
        return
    by_layer = doc.modelspace().groupby("layer")
    for kind, suffix in (("door","PORTES"), ("window","FENETRES")):
        for prefix in ("SMK-", "SMK-P22-"):
            lines = defaultdict(list)
            for e in by_layer.get(prefix+suffix, ()):
                if e.dxftype() == "LINE":
                    ends = (tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2])
                elif e.dxftype() == "LWPOLYLINE" and len(e) == 2:
                    ends = tuple(map(tuple, e.get_points("xy")))
                else:
                    continue
                lines[tuple(sorted(ends))].append(e)
            for o, tag in zip(plan["openings"], tags(plan), strict=True):
                if o["kind"] != kind:
                    continue
                key = stroke(o)
                candidates = lines[tuple(sorted(key))] if key else []
                if len(candidates) != 1:
                    raise ValueError("Ambiguous DXF opening: "+tag)
                e = candidates[0]
                data = [(1000, tag), (1000, operation(o)[0])]
                if verify:
                    if not e.has_xdata("SMK") or list(e.get_xdata("SMK")) != data:
                        raise ValueError("Missing DXF opening: "+tag)
                else:
                    e.set_xdata("SMK", data)
