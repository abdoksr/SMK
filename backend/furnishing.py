"""Physical WC and dining fittings for SMK's generated apartment sketches.

All distances in millimetres. Suggested products are unverified concept
assumptions. Never shorten a usable opening or erase a verified route to fit
a furniture symbol. Existing archived drawings are not upgraded on read.
"""
from copy import deepcopy

from dining import GROUP, dining_valid, fit
from plan_quality import PASSAGE
from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.ops import polylabel
from studio_plan import outline
from wc_clearance import COMPACT, MARGIN, STANDARD, USE, front_square


def _fixture(plan, cell, kind, contour):
    plan["objects"].append(dict(kind=kind, cell=cell, polygon=contour[:-1]))
    plan["geometry"]["fixtures"].append(contour)


def _label(plan, cell):
    """Keep the room key off the new symbols on screen and in exports."""
    floor = Polygon(cell["polygon"])
    blocked = [Polygon(o["polygon"]) for o in plan["objects"] if o["cell"] == cell["number"]]
    blocked.extend(Polygon(op["swing"]) for op in plan["openings"] if op["swing"])
    free = [p for p in get_parts(floor.difference(union_all(blocked))) if p.area > 0]
    if free:
        p = polylabel(max(free, key=lambda p: p.area), tolerance=35)
        cell["label"] = (round(p.x), round(p.y))


def _fold(plan, wc):
    """Replace a conflicting inward swing by a guided folding door.

    A single sliding panel cannot stack on the short WC returns. The two
    stacks park in the opening itself. Test the *entire* deployment envelope,
    larger than the partially open chevrons shown in plan.
    """
    n = wc["number"]
    op = next((o for o in plan["openings"] if o["kind"] == "door" and o["a"] == n), None)
    wc_item = next((o for o in plan["objects"] if o["cell"] == n and o["kind"] == "toilet"), None)
    if not op or op["sliding"] or op.get("folding") or not wc_item or not op.get("swing"):
        return
    x, y, r, top = op["box"]
    room = Polygon(wc["polygon"])
    front = front_square(room, Polygon(wc_item["polygon"]))
    old = Polygon(op["swing"])
    if front is None or not room.covers(front) or old.distance(front) >= MARGIN:
        return
    for assembly in (STANDARD, COMPACT):
        net = max(r-x, top-y)-2*assembly.stack
        if net < PASSAGE or net != op["clear"]:
            continue
        movement, symbol = assembly.layout(op["box"], room)
        envelope = Polygon(movement)
        if room.union(box(*op["box"])).covers(envelope) and envelope.distance(front) >= MARGIN:
            break
    else:
        return
    # Preserve the room geometry and existing net-width dimension. Retire
    # only this assembly's leaf, sector and jambs, including mirrored plans.
    search = old.envelope.union(box(*op["box"])).envelope
    paths = plan["geometry"]["doors"]
    found = [i for i, path in enumerate(paths) if search.covers(LineString(path))]
    if len(found) != 4:
        return
    for i in reversed(found):
        del paths[i]
    paths.extend(symbol)
    op.update(swing=movement, folding=True)
    if assembly == COMPACT:
        op["compact_fold"] = True
    _label(plan, wc)


def _fridge(plan, cell):
    """Split an available 600 mm module off a counter. Never cover a window,
    hob, bowl or a panel at a corner, nor project beyond the worktop.
    """
    n = cell["number"]
    floor = Polygon(cell["polygon"])
    blocked = union_all([Polygon(o["polygon"]) for o in plan["objects"]] +
                        [Polygon(o["swing"]) for o in plan["openings"] if o["swing"]])
    g = plan["geometry"]
    solid = union_all([Polygon(p) for p in g["walls"]+g["partitions"]])
    fixtures = g["fixtures"]
    counters = [o for o in plan["objects"] if o["kind"] == "counter" and o["cell"] == n]
    for counter in sorted(counters, key=lambda c: -Polygon(c["polygon"]).area):
        old = Polygon(counter["polygon"])
        x, y, r, t = map(round, old.bounds)
        if min(r-x, t-y) != 600 or max(r-x, t-y) < 1500:
            continue
        horizontal = r-x > t-y
        lo, hi, back, face = (x, r, y, t) if horizontal else (y, t, x, r)
        pos = next((i for i, path in enumerate(fixtures) if len(path) == 5 and Polygon(path).equals(old)), None)
        if pos is None:
            continue
        insets = [LineString(path) for path in fixtures if old.contains(LineString(path))]

        def point(a, b):
            return (a, b) if horizontal else (b, a)

        # A new kitchen doorway can obstruct the end modules. Also test the
        # next whole module on either side, with the same clear approach.
        for start in (hi-600, lo, (lo+hi)//2-300, hi-1200, lo+600):
            cabinet = box(*point(start, back), *point(start+600, face))
            if any(item.distance(cabinet) < 25 for item in insets):
                continue
            for wall, sign in ((back, 1), (face, -1)):
                if not solid.covers(LineString([point(start, wall), point(start+600, wall)])):
                    continue
                for offset in (100, 0, 200):
                    user = box(*point(start-offset, wall+sign*600), *point(start-offset+800, wall+sign*1400))
                    if floor.covers(user) and not blocked.intersection(user).area:
                        break
                else:
                    continue
                plan["objects"].remove(counter)
                del fixtures[pos]
                for part in get_parts(old.difference(cabinet)):
                    path = outline(*map(round, part.bounds))
                    plan["objects"].append(dict(counter, polygon=path[:-1]))
                    fixtures.append(path)
                _draw_fridge(plan, n, cabinet, point, start, wall, sign)
                return


def _draw_fridge(plan, n, cabinet, point, start, wall, sign):
    fixtures = plan["geometry"]["fixtures"]
    _fixture(plan, n, "fridge", outline(*map(round, cabinet.bounds)))
    # Cabinet diagonals and a visible front pull.
    for a, b in ((start, start+600), (start+600, start)):
        fixtures.append([point(a, wall), point(b, wall+sign*545)])
    fixtures.append([point(start+100, wall+sign*560), point(start+500, wall+sign*560)])


def wall_fridge(plan, cell):
    """A relocated island has no backing wall. Seek a separate 600 mm unit.

    Respect every window, door swing and working apron. The caller must
    still verify all routes, service zones, the dining group and locks.
    """
    floor = Polygon(cell["polygon"])
    g = plan["geometry"]
    solid = union_all([Polygon(p) for p in g["walls"]+g["partitions"]])
    occupied = union_all([Polygon(o[key]) for o in plan["objects"]
                          for key in ("polygon", "approach") if o.get(key)]
                         + [Polygon(o["swing"]) for o in plan["openings"] if o["swing"]])
    points = list(floor.exterior.coords)
    for (x, y), (r, t) in zip(points, points[1:]):
        if x != r and y != t:
            continue
        horizontal = y == t
        lo, hi = sorted(map(round, (x, r) if horizontal else (y, t)))
        wall = round(y if horizontal else x)

        def point(a, b):
            return (a, b) if horizontal else (b, a)

        for start in range(lo, hi-599, 100):
            if not solid.covers(LineString([point(start, wall), point(start+600, wall)])):
                continue
            for sign in (-1, 1):
                cabinet = box(*point(start, wall), *point(start+600, wall+sign*600))
                if not floor.covers(cabinet) or cabinet.intersection(occupied).area:
                    continue
                for shift in (100, 0, 200):
                    access = box(*point(start-shift, wall+sign*600), *point(start-shift+800, wall+sign*1400))
                    if floor.covers(access) and not access.intersection(occupied).area:
                        _draw_fridge(plan, cell["number"], cabinet, point, start, wall, sign)
                        _label(plan, cell)
                        return True
    return False


def restore_dining(plan, living, *, move_lounge=False):
    """Legacy drawings remain unmodified on read. A revision keeps its capacity."""
    if plan.get("furnishing") and not any(o["kind"] in GROUP for o in plan["objects"]):
        plan.setdefault("dining_seats", 4)
        if fit(plan, living["number"], move_lounge=move_lounge):
            _label(plan, living)


def rearrange_dining(plan):
    """Only for an unlocked living room. Keep the input intact on failure."""
    if dining_valid(plan):
        return True
    candidate = deepcopy(plan)
    items = candidate["objects"]
    old = [Polygon(o["polygon"]) for o in items if o["kind"] in GROUP]
    items[:] = [o for o in items if o["kind"] not in GROUP]
    fixtures = candidate["geometry"]["fixtures"]
    fixtures[:] = [path for path in fixtures if not any(s.covers(LineString(path)) for s in old)]
    living = next(c for c in candidate["cells"] if c["role"] == "living")
    restore_dining(candidate, living, move_lounge=True)
    if not dining_valid(candidate):
        return False
    plan.update(candidate)
    return True


def refit(plan):
    """Install missing dining and cold storage only in the revised day zone."""
    rooms = {c["role"]: c for c in plan["cells"]}
    kinds = {o["kind"] for o in plan["objects"]}
    if "fridge" not in kinds:
        _fridge(plan, rooms["kitchen"])
    restore_dining(plan, rooms["living"], move_lounge=True)


def improve(plan):
    """Called before the full geometric and programme audit, never on read."""
    rooms = {c["role"]: c for c in plan["cells"]}
    if "wc" in rooms:
        plan["wc_clearance_mm"] = USE
        _fold(plan, rooms["wc"])
    if "kitchen" in rooms and "living" in rooms:
        plan["furnishing"] = True
        refit(plan)
    return plan
