"""Physical WC and dining fittings for SMK's generated apartment sketches.

All distances in millimetres. Suggested products are unverified concept
assumptions. Never shorten a usable opening or erase a verified route to fit
a furniture symbol. Existing archived drawings are not upgraded on read.
"""
from copy import deepcopy
from math import ceil, sqrt

from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.ops import polylabel

from comfort import _fronts
from dining import GROUP, dining_valid, fit
from plan_quality import PASSAGE
from studio_plan import outline, rect

# Each side stacks two 16 mm leaves against a 12 mm profile with 6 mm play.
PROFILE, LEAF, PLAY = 12, 16, 6
STACK = PROFILE + LEAF*2 + PLAY
MARGIN = 50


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
    """Replace a conflicting inward swing by a supported double bifold.

    A single sliding panel cannot stack on the short WC returns. The two
    pairs park in the opening itself. Test the *entire* deployment envelope,
    larger than the partially open chevrons shown in plan.
    """
    n = wc["number"]
    op = next((o for o in plan["openings"] if o["kind"] == "door" and o["a"] == n), None)
    wc_item = next((o for o in plan["objects"] if o["cell"] == n and o["kind"] == "toilet"), None)
    if not op or op["sliding"] or op.get("folding") or not wc_item or not op.get("swing"):
        return
    x, y, r, top = op["box"]
    vertical = r-x < top-y
    left, low, right, high = (y, x, top, r) if vertical else (x, y, r, top)

    def world(points):
        return [(b, a) for a, b in points] if vertical else points

    net = right-left-2*STACK
    if net < PASSAGE or net != op["clear"]:
        return
    room = Polygon(wc["polygon"])
    toilet = Polygon(wc_item["polygon"])
    up = (room.centroid.x if vertical else room.centroid.y) > high
    axis, side = (high, 1) if up else (low, -1)
    leaf = (right-left-2*PROFILE)/4
    depth = ceil(leaf+LEAF+10)
    movement = world(rect(left+PROFILE, min(axis, axis+side*depth), right-PROFILE, max(axis, axis+side*depth)))
    envelope = Polygon(movement)
    old = Polygon(op["swing"])
    fronts = [f for f in _fronts(wc_item, toilet, room) if room.covers(f)]
    if (not room.covers(envelope) or any(old.distance(f) >= MARGIN for f in fronts)
            or not any(envelope.distance(f) >= MARGIN for f in fronts)):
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
    for pivot, sign in ((left, 1), (right, -1)):
        x = pivot+sign*PROFILE
        paths.append(world(outline(min(x, pivot), low, max(x, pivot), high)))
        half = round(leaf/2)
        paths.append(world([(x, axis), (x+sign*half, axis+side*round(sqrt(leaf**2-half**2))),
                            (x+sign*2*half, axis)]))
    op.update(swing=movement, folding=True)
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

        for start in (hi-600, lo, (lo+hi)//2-300):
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
                _fixture(plan, n, "fridge", outline(*map(round, cabinet.bounds)))
                # Cabinet diagonals and a visible front pull.
                for a, b in ((start, start+600), (start+600, start)):
                    fixtures.append([point(a, wall), point(b, wall+sign*545)])
                fixtures.append([point(start+100, wall+sign*560), point(start+500, wall+sign*560)])
                return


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
        _fold(plan, rooms["wc"])
    if "kitchen" in rooms and "living" in rooms:
        plan["furnishing"] = True
        refit(plan)
    return plan
