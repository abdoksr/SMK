"""Compare residential drawings from their exterior windows and room links.

No weather, external data or compliance threshold. Lines of sight are sampled
in plan. The section through an internal patio is a separate calculation.
"""
from collections import defaultdict
from heapq import heappop, heappush
from math import atan2, degrees, hypot

from shapely import Polygon, box, contains_xy, covers, linestrings, prepare

MAIN = {"living", "bedroom", "family", "office", "library", "kitchen"}
WET = {"bathroom", "wc", "bath"}
# Do not route through another bedroom, stairwell, shop, garage, WC or dwelling.
PASS = {"living", "family", "entry", "corridor", "kitchen", "library"}
PLANE, HEAD = 800, 2100  # illustrative section, relative to floor
GRID = 7


def _path(n, graph, windows, rooms):
    """Prefer two windows in the room, then open passages, then fewer doors.

    Require different exterior spaces AND different normals. A route cannot
    borrow a window through an entrance into another unit or a private room.
    """
    if not windows[n]:
        return None
    queue, seen = [(0, 0, (n,))], set()
    while queue:
        doors, hops, path = heappop(queue)
        i = path[-1]
        if i in seen:
            continue
        seen.add(i)
        for source in windows[n]:
            for dest in windows[i]:
                if (source["side"] != dest["side"] and source["axis"] != dest["axis"]
                        and not source["fixed"] and not dest["fixed"]):
                    return dict(kind="direct" if not hops else "door" if doors else "open",
                                start=source["side"], end=dest["side"], doors=doors,
                                cells=list(path), via=[rooms[j]["name"] for j in path[1:]])
        for neighbor, door in graph[i]:
            if neighbor not in seen and rooms[neighbor]["role"] in PASS:
                heappush(queue, (doors+door, hops+1, path+(neighbor,)))
    return None


def _section(p, bay, top):
    """Opposite internal facade only, measured to the base of the terrace.

    From the OUTER head of an assumed bay, follow a ray grazing the opposite
    parapet-free wall. Project it back to the assumed work plane and subtract
    the reveal. Flanking walls and terrace structures are outside this section.
    """
    if bay["side"] != "court" or (p.get("footprint") or {}).get("shape") != "O":
        return None
    x, y, r, t = p["court_mm"]
    span = r-x if bay["axis"] % 2 else t-y
    excess = top-p["elevation_mm"]-HEAD
    if span <= 0 or HEAD >= p["height_mm"]:
        return None
    return dict(span_mm=span, top_mm=top,
                angle_deg=round(degrees(atan2(max(0, excess), span)), 1),
                reach_mm=(max(0, round(span*(HEAD-PLANE)/excess-bay["reveal_mm"]))
                          if excess > 0 else None))


def _sample(poly, bays):
    """Unobstructed room-to-opening sightlines in plan, ignoring furniture.

    Each interior sample is tested against three points on the outer plane.
    A ray cannot cut through the reveal or leave the room. The second number
    is the maximum distance at sampled points to the nearest visible target.
    """
    x, y, r, t = poly.bounds
    xs = [x+(i+.5)*(r-x)/GRID for i in range(GRID) for _ in range(GRID)]
    ys = [y+(j+.5)*(t-y)/GRID for _ in range(GRID) for j in range(GRID)]
    points = [(a, b) for a, b, inside in zip(xs, ys, contains_xy(poly, xs, ys)) if inside]
    nearest = {}
    for bay in bays:
        a, b, c, d = bay["box"]
        targets = []
        for f in (.1, .5, .9):
            axis = bay["axis"]
            targets.append((a+f*(c-a), b if axis == 0 else d) if axis % 2 == 0
                           else (a if axis == 1 else c, b+f*(d-b)))
        clear = poly.union(box(a, b, c, d))
        prepare(clear)
        rays = [(start, end) for start in points for end in targets]
        if rays:
            for (start, end), ok in zip(rays, covers(clear, linestrings(rays))):
                if ok:
                    dist = hypot(start[0]-end[0], start[1]-end[1])
                    nearest[start] = min(nearest.get(start, dist), dist)
    return dict(samples=len(points), visible=len(nearest),
                max_ray_mm=round(max(nearest.values())) if nearest else None)


def _graph(p, shapes):
    graph = defaultdict(list)
    for o in p["openings"]:
        a, b = o["a"], o["b"]
        if (not a or not b or o["kind"] not in ("open", "door")
                or o.get("unit_access") or o["clear"] <= 0):
            continue
        if o["kind"] == "open":
            if shapes[a].boundary.intersection(shapes[b].boundary).length <= 0:
                continue
        else:
            cut = box(*o["box"])
            if any(cut.intersection(shapes[i]).length <= 0 for i in (a, b)):
                continue
        graph[a].append((b, int(o["kind"] == "door")))
        graph[b].append((a, int(o["kind"] == "door")))
    return graph


def analyse(stack, bays_by_floor):
    top = max(p["elevation_mm"] for p in stack)
    rows, landings = [], []
    for p, bays in zip(stack, bays_by_floor):
        rooms = {c["number"]: c for c in p["cells"]}
        shapes = {n: Polygon(c["polygon"]) for n, c in rooms.items()}
        graph = _graph(p, shapes)
        windows = defaultdict(list)
        for n, bay in bays:
            if shapes[n].boundary.intersection(box(*bay["box"])).length < bay["width_mm"]-.01:
                continue
            bay["mask"] = _section(p, bay, top)
            windows[n].append(bay)
            if rooms[n]["role"] == "corridor" and bay["side"] == "court":
                landings.append(dict(level=p["label"], width_mm=bay["width_mm"], box=bay["box"]))
        for n, c in rooms.items():
            if c["role"] not in MAIN | WET | {"laundry", "corridor"}:
                continue
            rows.append(dict(level=p["label"], room=c["name"], role=c["role"], cell=n,
                             main=c["role"] in MAIN, elevation_mm=p["elevation_mm"],
                             bays=windows[n], path=_path(n, graph, windows, rooms) if c["role"] in MAIN else None,
                             **_sample(shapes[n], windows[n])))
    main = [r for r in rows if r["main"]]
    halls = [r for r in rows if r["role"] == "corridor"]
    routes = [r["path"]["kind"] for r in main if r["path"]]
    summary = dict(rooms=len(main), direct_window=sum(bool(r["bays"]) for r in main),
                   dual_direct=routes.count("direct"), dual_open=routes.count("open"),
                   dual_door=routes.count("door"), dual_total=len(routes),
                   samples=sum(r["samples"] for r in main), visible=sum(r["visible"] for r in main),
                   landing_visible=sum(r["visible"] for r in halls),
                   landing_samples=sum(r["samples"] for r in halls),
                   landing_bays=len(landings), landing_levels=len({b["level"] for b in landings}),
                   wet_blind=sum(r["role"] in WET and not r["bays"] for r in rows),
                   street_unknown=sum(b["side"] in ("street", "side_street") for r in rows for b in r["bays"]),
                   masked=sum(b["mask"] is not None for r in rows for b in r["bays"]),
                   depth_max_mm=max((r["max_ray_mm"] or 0 for r in main), default=0))
    return dict(rooms=rows, summary=summary, landings=landings,
                head_mm=HEAD, plane_mm=PLANE, grid=GRID)
