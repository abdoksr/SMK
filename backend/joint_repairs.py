"""Bounded two-fixture relocations for stalled apartment repairs.

Consider a pair on one floor at the same time, including sites occupied
on the parent. There is no independently accepted intermediate drawing.

Scope is deliberately narrow. A bathroom or bedroom must have a
single identifiable pair, with no explicit approach polygon attached to it.
The finite wall and corner positions are a search heuristic. Exhausting them
cannot prove geometric impossibility. Up to four combined drawings per target
and state reach the coordinator. Each uses one trial and one depth level,
sharing all P8 limits. No verification clock or trial counter is reset.
The clock is checked between proposals, so a geometry operation may overrun.
"""
from dataclasses import dataclass
from itertools import product

from shapely import Polygon, box, union_all

from comfort import _fronts
from plan_quality import EPS, PASSAGE, _channel
from repair_agents import _NAMES, _mounting_side, _targets, repositioned, turn

_PAIRS = {"bath": ("shower", "basin"), "bedroom": ("bed", "wardrobe")}


@dataclass(frozen=True)
class _Pose:
    move: tuple[int, int, int, int]
    footprint: Polygon
    fronts: tuple[Polygon, ...]
    delta: tuple[int, int]  # displacement of the lower-left corner, before/after rotation


def _sites(plan, index, floor):
    """Anchor rigid fittings by their backs. Preserve pillow and handle orientation."""
    item = plan["objects"][index-1]
    kind = item["kind"]
    shape = Polygon(item["polygon"])
    if (not shape.equals(shape.envelope) or item.get("approach")
            or any(v != round(v) for v in shape.bounds + floor.bounds)):
        return
    x, y, r, t = map(round, shape.bounds)
    left, bottom, right, top = map(round, floor.bounds)
    if kind == "shower":
        # No front is modelled for a tray. Keep its axes and test the corners.
        for a, b in product((left, right-r+x), (bottom, top-t+y)):
            yield 0, a, b, r-x, t-y
        return
    # Normal pointing to the supporting wall. Headboard on the short edge
    # for beds, rear on the long edge for cupboards and basins.
    axis = int((r-x > t-y) != (kind == "bed"))
    high = _mounting_side(item, shape, floor, plan["geometry"]["fixtures"], axis)
    normal = [0, 0]
    normal[axis] = 1 if high else -1
    for k in (0, 1, 3, 2):
        nx, ny = turn(*normal, k)
        w, h = (t-y, r-x) if k % 2 else (r-x, t-y)
        start, end = (bottom, top-h) if nx else (left, right-w)
        anchors = {start, end, (start+end)//2}
        if kind == "bed" and end-start >= PASSAGE:
            anchors.update((start+PASSAGE, end-PASSAGE))
        for pos in sorted(anchors):
            a = (right-w if nx > 0 else left) if nx else pos
            b = (top-h if ny > 0 else bottom) if ny else pos
            yield k, a, b, w, h


def _poses(plan, index, floor, blocked, glass):
    item = plan["objects"][index-1]
    shape = Polygon(item["polygon"])
    x, y = map(round, shape.bounds[:2])
    for k, a, b, w, h in _sites(plan, index, floor):
        footprint = box(a, b, a+w, b+h)
        if (footprint.equals(shape) or not floor.covers(footprint)
                or blocked.intersection(footprint).area > EPS):
            continue
        margin = 300 if item["kind"] in {"shower", "wardrobe"} else 1
        if any(footprint.distance(g) < margin for g in glass):
            continue
        # This initial filter only reserves space. Actual 800 mm reachability
        # is recomputed on each whole candidate before admission.
        fronts = tuple(zone for zone in _fronts(item, footprint, floor)
                       if floor.covers(zone) and blocked.intersection(zone).area <= EPS)
        if not fronts:
            continue
        corners = [turn(u, v, k) for u, v in item["polygon"]]
        u, v = (round(min(p)) for p in zip(*corners))
        yield _Pose((index, k, a-u, b-v), footprint, fronts, (a-x, b-y))


def _conflict(a, b):
    return (a.footprint.intersection(b.footprint).area > EPS
            or all(f.intersection(b.footprint).area > EPS for f in a.fronts)
            or all(f.intersection(a.footprint).area > EPS for f in b.fronts))


def _pairs(plan, cell, indices, targets):
    floor = Polygon(cell["polygon"])
    # Bounds only seed the search. For service rooms with a privacy screen
    # the exact net surface, including the notch, must cover the full object
    # and its access square. A screen cannot be swallowed by either.
    blocked = union_all([Polygon(o["polygon"]) for i, o in enumerate(plan["objects"], 1)
                         if i not in indices and o["cell"] == cell["number"]]
                        + [Polygon(o["swing"]) for o in plan["openings"] if o.get("swing")])
    glass = [box(*o["box"]) for o in plan["openings"] if o["kind"] == "window"]
    fixed = [Polygon(plan["objects"][i-1]["polygon"]) for i in indices]
    options = [list(_poses(plan, i, floor, blocked, glass)) for i in indices]
    both_affected = set(indices) <= targets
    for a, b in product(*options):
        # Only move an otherwise uninvolved neighbour to free a necessary
        # reservation. A failed single move alone does not justify touching it.
        if not both_affected:
            first, other = (a, fixed[1]) if indices[0] in targets else (b, fixed[0])
            if (first.footprint.intersection(other).area <= EPS
                    and any(f.intersection(other).area <= EPS for f in first.fronts)):
                continue
        if not _conflict(a, b):
            yield a, b


def _ranking(plan, number):
    """Prefer clear approaches to sliding doors, which have no swing to filter."""
    landings = []
    for o in plan["openings"]:
        if o["kind"] == "door" and o.get("sliding") and number in (o["a"], o["b"]):
            x, y, r, t = o["box"]
            wide = r-x > t-y
            x, y, r, t = _channel(o["box"], wide, PASSAGE, False).bounds
            landings.append(box(x, y-PASSAGE, r, t+PASSAGE) if wide else box(x-PASSAGE, y, r+PASSAGE, t))

    def cost(pair):
        return (sum(p.footprint.intersection(d).area for p in pair for d in landings),
                sum(p.move[1] != 0 for p in pair),
                sum(abs(v) for p in pair for v in p.delta),
                tuple(p.move for p in pair))

    return cost


def simultaneous(plan, ticket):
    """Offer at most four independent two-object proposals for one local conflict."""
    if (plan.get("level") or plan.get("extended")
            or ticket["category"] in {"WC_CLEARANCE", "DINING_FIT", "FRIDGE_MISSING"}):
        return
    _, targets = _targets(plan, ticket)
    if not targets:
        return
    rooms = {c["number"]: c for c in plan["cells"] if c["role"] in _PAIRS}
    english = ticket.get("lang") == "en"
    # At most two rooms per target, 4 x 12 sanitary or 20 x 12 bedroom
    # placements per room. Only four finalist drawings reach the shared
    # attempt counter. The local geometry filter never authorises a plan.
    affected = dict.fromkeys(plan["objects"][i-1]["cell"] for i in targets
                             if plan["objects"][i-1]["cell"] in rooms)
    for number in list(affected)[:2]:
        cell = rooms[number]
        kinds = _PAIRS[cell["role"]]
        members = [(o["kind"], i) for i, o in enumerate(plan["objects"], 1)
                   if o["cell"] == number and o["kind"] in kinds]
        identified = dict(members)
        if len(members) != 2 or len(identified) != 2:
            continue
        indices = tuple(identified[kind] for kind in kinds)
        if not set(indices).intersection(targets):
            continue
        ranked = sorted(_pairs(plan, cell, indices, set(targets)), key=_ranking(plan, number))
        for pair in ranked[:4]:
            q = repositioned(plan, [p.move for p in pair])
            label = "Joint relocation" if english else "Déplacement simultané"
            descriptions = []
            for kind, p in zip(kinds, pair):
                name = _NAMES[kind][english].lower()
                dx, dy = p.delta
                angle = (0, 90, 180, -90)[p.move[1]]
                descriptions.append(f"{name} #{p.move[0]} ({dx:+d}, {dy:+d}) mm, {angle:+d}°")
            yield f"{cell['name']} · {label} · " + " / ".join(descriptions), q
        if ranked:
            return
