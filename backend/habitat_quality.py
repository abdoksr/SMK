"""2-D comfort indicators for comparing audited designs, in millimetres.

No regulatory thresholds, weather, window heights or opening hardware are
inferred. Openings are read from the drawing, never from the wording.
"""
from collections import defaultdict, deque
from itertools import combinations

import shapely as sh

DAY = {"living", "kitchen", "reception", "office", "meeting"}
NEUTRAL = {"entry", "corridor", "gallery", "hall"}
SENSITIVE = {"bed", "toilet", "shower"}
OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east"}


def _points(bounds):
    x, y, r, t = bounds
    for f in (.25, .5, .75):
        if r - x >= t - y:
            yield x + f * (r-x), (y+t)/2
        else:
            yield (x+r)/2, y + f * (t-y)


def _facade(op, floor):
    """Infer the exterior normal from the actual boundary, even at a setback."""
    x, y, r, t = op["box"]
    mx, my = (x+r)/2, (y+t)/2
    tests = (("north", mx, y), ("south", mx, t)) if r-x > t-y else (
        ("east", x, my), ("west", r, my))
    return next((side for side, a, b in tests if floor.distance(sh.Point(a,b)) <= 1), None)


def _route(graph, start, goal, roles, *, doors, private):
    queue = deque([(start,)])
    seen = {start}
    while queue:
        path = queue.popleft()
        if path[-1] == goal:
            return path
        for n, door in sorted(graph[path[-1]]):
            if n in seen or (door and not doors):
                continue
            if n != goal and roles[n] not in (NEUTRAL if private else NEUTRAL | DAY):
                continue
            seen.add(n)
            queue.append((*path, n))
    return ()


def _air(graph, roles, windows):
    # A single exterior door, a patio, adjacent exposures or a shortcut through
    # a bathroom do not establish an opposing pair of habitable-room windows.
    paths = []
    for (a, face), (b, other) in combinations(sorted(windows), 2):
        if OPPOSITE[face] != other:
            continue
        for doors in (False, True):
            path = _route(graph, a, b, roles, doors=doors, private=False)
            if path:
                paths.append((doors, len(path), path, face, other))
                break
    if not paths:
        return dict(state="none", path=[], facades=[])
    doors, _, path, first, last = min(paths)
    return dict(state="doors" if doors else "open", path=list(path), facades=[first,last])


def _light(floor, windows, screen):
    """Fraction of a 5×5 interior grid seeing a dedicated window in plan.

    A room must see one of three samples across its own opening. Require
    rays to remain in the room so a re-entrant corner cannot borrow light.
    """
    if not windows:
        return 0
    x, y, r, t = floor.bounds
    pts = [(x+(r-x)*i/10, y+(t-y)*j/10) for i in (1,3,5,7,9) for j in (1,3,5,7,9)]
    pts = [p for p, ok in zip(pts, sh.contains(floor, sh.points(pts))) if ok]
    if not pts:
        pts = [floor.representative_point().coords[0]]
    # End the ray at the inner reveal, not in the wall cavity.
    targets = [floor.exterior.interpolate(floor.exterior.project(sh.Point(point))).coords[0]
               for op in windows for point in _points(op["box"])]
    rays = sh.linestrings([(p,q) for p in pts for q in targets])
    visible = sh.covers(floor, rays) & ~sh.intersects(screen, rays)
    return round(100*visible.reshape(len(pts), -1).any(axis=1).mean(), 1)


def analyse(plan):
    """Return JSON-only facts, computed again after each design revision."""
    cells = {c["number"]: c for c in plan["cells"]}
    roles = {i:c["role"] for i,c in cells.items()}
    floors = {i:sh.Polygon(c["polygon"]) for i,c in cells.items()}
    graph, windows = defaultdict(list), defaultdict(list)
    exterior, observers, targets, entrances = set(), [], [], set()
    blocks = [sh.Polygon(p) for kind in ("walls","partitions") for p in plan["geometry"][kind]]
    for op in plan["openings"]:
        a,b = op["a"], op["b"]
        if op["kind"] == "window":
            for n in (a,b):
                if n and roles[n] in DAY | {"bedroom"}:
                    windows[n].append(op)
                    if not (a and b) and (side := _facade(op, floors[n])):
                        exterior.add((n,side))
        elif op["kind"] in {"open","door"} and op["clear"] >= 800:
            if a and b:
                graph[a].append((b, op["kind"] == "door"))
                graph[b].append((a, op["kind"] == "door"))
            elif op["kind"] == "door":
                entrances.add(a or b)
                observers.extend(("entry",p) for p in _points(op["box"]))
    for item in plan["objects"]:
        kind = item["kind"]
        if kind in ("wardrobe","storage","fridge"):
            blocks.append(sh.Polygon(item["polygon"]))
        elif kind in SENSITIVE:
            targets.append(item)
        elif kind in ("sofa","dining_table"):
            observers.append(("living",sh.Polygon(item["polygon"]).centroid.coords[0]))
    screen = sh.union_all(blocks)
    sh.prepare(screen)
    exposures = []
    for obj in targets:
        aims = list(_points(sh.Polygon(obj["polygon"]).bounds))
        rays = [(p,q) for _,p in observers for q in aims]
        if not rays:
            continue
        seen = (~sh.intersects(screen, sh.linestrings(rays))).reshape(len(observers),-1).any(axis=1)
        sources = sorted({kind for (kind,_),hit in zip(observers,seen) if hit})
        if sources:
            exposures.append(dict(room=cells[obj["cell"]]["name"], kind=obj["kind"], sources=sources))
    light, unbuffered = [], []
    for n, role in roles.items():
        if role in DAY | {"bedroom"}:
            light.append(dict(room=cells[n]["name"], percentage=_light(floors[n], windows[n], screen),
                              direct=bool(windows[n])))
        if role == "bedroom" and (any(roles[m] in DAY for m,_ in graph[n]) or
                not any(roles[e] in NEUTRAL and _route(graph,e,n,roles,doors=True,private=True)
                        for e in entrances)):
            unbuffered.append(cells[n]["name"])
    air = _air(graph, roles, exterior)
    air["path"] = [cells[n]["name"] for n in air["path"]]
    return dict(version=1, exposed=exposures, private_count=len(targets),
                daylight=light, through_air=air, unbuffered=unbuffered,
                bedrooms=sum(r == "bedroom" for r in roles.values()))


def preference(study):
    """Minimise exposed sanitary fixtures and sleeping areas first.

    Secondary ordering prefers distinct day/night routes, opposing façades
    without intervening doors, then views of windows from the occupied rooms.
    This order is only used between proposals with equal diversity.
    """
    views = study["exposed"]
    return (-sum(v["kind"] in {"shower","toilet"} for v in views),
            -sum(v["kind"] == "bed" for v in views),
            -len(study["unbuffered"]),
            {"none":0,"doors":1,"open":2}[study["through_air"]["state"]],
            sum(round(r["percentage"] * 10) for r in study["daylight"]))


def improvements(plan, tr, deadline):
    """Yield privacy proposals for new dwellings only. Never move a façade.

    Probe the existing jamb support in both directions. Do not move sliders,
    folding screens, furniture or exterior windows. Keep all original routes.
    A proposal still has to pass the coordinator's independent commit gate.
    """
    from time import monotonic
    from direct_edit import apply, Blocked

    if plan.get("revision") or plan.get("extended") or plan.get("level"):
        return
    before = analyse(plan)
    if not before["exposed"]:
        return
    def rays(study):
        return {(x["room"],x["kind"],s) for x in study["exposed"] for s in x["sources"]}
    seen = rays(before)
    affected = {v["room"] for v in before["exposed"]}
    rooms = {c["number"] for c in plan["cells"] if c["name"] in affected}
    physical = (o for o in plan["openings"] if o["kind"] != "open")
    trials = 0
    for i, op in enumerate(physical, 1):
        if (op["kind"] != "door" or not op["a"] or not op["b"] or not op["swing"]
                or op.get("sliding") or op.get("folding") or not rooms.intersection((op["a"],op["b"]))):
            continue
        for shift in (250, -250, 500, -500):
            if trials >= 8 or monotonic() >= deadline:
                return
            trials += 1
            try:
                candidate, (_, notes) = apply(plan, [("door",i,0,shift)], set(), True, tr)
            except Blocked:
                continue
            if candidate["objects"] != plan["objects"]:
                continue
            after = analyse(candidate)
            if (rays(after) < seen and len(after["exposed"]) < len(before["exposed"])
                    and after["unbuffered"] == before["unbuffered"]
                    and after["through_air"] == before["through_air"]
                    and after["daylight"] == before["daylight"]):
                yield candidate, dict(opening=i, shift_mm=shift, detail=notes[0], trials=trials,
                                      before=before["exposed"], after=after["exposed"])
