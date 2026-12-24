"""Bounded local repairs for the apartment coordinator, in integer mm.

These functions *propose* independent moves. They cannot commit one or waive
a constraint. The coordinator must recheck the whole model, including locks,
clearances, old requirements and the approach on both sides of the passage.
"""
from copy import deepcopy
from itertools import islice, product
import re

from shapely import LineString, Polygon, box, union_all
from shapely.affinity import translate
from shapely.errors import GEOSException

import direct_edit
from comfort import NAMES
from dining import GROUP, _install_lounge, _lounge_positions, dining_valid
from furnishing import _fold, _fridge, _label, rearrange_dining
from plan_circulation import walkable
from plan_quality import EPS, FRAME, PASSAGE

_TALL = {"wardrobe", "storage"}
_MOVABLE = _TALL | {"bed", "sofa", "table", "desk", "basin", "shower"}
_ROUTE = {"UNREACHABLE", "PRIVATE_ROUTE", "PASSAGE_BLOCKED", "NIGHT_ROUTE"}
_FITTINGS = {"COLLISION", "OBJECT_OUTSIDE", "SHOWER_WINDOW", "WINDOW_BLOCKED", "BED_WINDOW",
             "STORAGE_ACCESS", "FITTING_ACCESS"}
_OPENINGS = {"DOOR_SWING", "SWING_COLLISION", "APPROACH_SWING"}
_NAMES = {**NAMES, "sofa": ("Canapé", "Sofa"), "table": ("Table basse", "Coffee table"),
          "desk": ("Bureau", "Desk")}


def _fixture_paths(plan, item):
    """Resolve CAD ownership on the untouched model. Never guess a shared symbol."""
    layer = "sanitary" if item["kind"] in ("basin", "shower") else "fixtures"
    paths = plan["geometry"][layer]
    old = Polygon(item["polygon"])
    matched = [i for i, line in enumerate(paths) if old.covers(LineString(line))]
    if sum(old.boundary.equals(LineString(paths[i])) for i in matched) != 1:
        raise ValueError("Missing or ambiguous CAD footprint")
    others = [Polygon(o["polygon"]) for o in plan["objects"] if o is not item]
    if any(other.covers(LineString(paths[i])) for i in matched for other in others):
        raise ValueError("Shared CAD symbol")
    return layer, matched


def turn(x, y, quarters):
    """Counterclockwise quarter turns around the drawing origin, without rounding."""
    return ((x, y), (-y, x), (-x, -y), (y, -x))[quarters]


def repositioned(plan, moves):
    """Apply rigid (object index, quarter turns, x/y translation) transforms to a copy.

    All ownership is resolved against the source. This also permits a swap
    where either individual move would temporarily cover the other symbol.
    """
    q = deepcopy(plan)
    rooms, seen = set(), set()
    for index, quarters, dx, dy in moves:
        if (not all(type(v) is int for v in (index, quarters, dx, dy))
                or not 1 <= index <= len(plan["objects"]) or index in seen or not 0 <= quarters < 4):
            raise ValueError("Invalid fixture displacement")
        seen.add(index)
        item = q["objects"][index-1]
        if item["kind"] not in _MOVABLE:
            raise ValueError("Not a movable item")
        layer, matched = _fixture_paths(plan, plan["objects"][index-1])

        def moved(path):
            return [(u+dx, v+dy) for u, v in (turn(x, y, quarters) for x, y in path)]

        for i in matched:
            q["geometry"][layer][i] = moved(plan["geometry"][layer][i])
        item["polygon"] = moved(item["polygon"])
        if item.get("approach"):
            item["approach"] = moved(item["approach"])
        rooms.add(item["cell"])
    for number in sorted(rooms):
        room = next((c for c in q["cells"] if c["number"] == number), None)
        if room is None:
            raise ValueError("Missing fixture room")
        _label(q, room)
    return q


def translated_fixture(plan, object_index, dx, dy):
    """Translate one object and its CAD strokes on an isolated drawing, 1-based."""
    return repositioned(plan, [(object_index, 0, dx, dy)])


def _targets(plan, ticket):
    """Find the implicated opening and fitting, including upstream route obstructions."""
    location = ticket.get("location", "")
    numbers = {c["number"] for c in plan["cells"] if c["name"] in location}
    numbers.add(ticket.get("cell_number"))
    obj_ids = {int(n) for n in re.findall(r"· [a-z_]+ (\d+)\b", location)}
    op_ids = {int(n) for n in re.findall(r"(?:Opening|Ouverture) (\d+)\b", location)}
    if "object_index" in ticket:
        obj_ids = {ticket["object_index"]}
    if "opening_index" in ticket:
        op_ids = {ticket["opening_index"]}
    if (any(type(i) is not int or not 1 <= i <= len(plan["objects"]) for i in obj_ids)
            or any(type(i) is not int or not 1 <= i <= len(plan["openings"]) for i in op_ids)):
        raise ValueError("Invalid repair target")
    cat = ticket["category"]
    if cat == "STORAGE_ACCESS" and not obj_ids:
        obj_ids = {i for i, o in enumerate(plan["objects"], 1) if o.get("approach")}
    route = cat in _ROUTE
    window = cat in ("WINDOW_BLOCKED", "SHOWER_WINDOW", "BED_WINDOW")
    choices = []
    for i, op in enumerate(plan["openings"], 1):
        if op_ids and i not in op_ids or (op["kind"] == "window") != window:
            continue
        scope = {op["a"], op["b"]}
        if not route and not op_ids and not obj_ids and not (numbers & scope):
            continue
        sweep = Polygon(op["swing"]) if op.get("swing") else None
        x, y, r, t = op["box"]
        opening = LineString([(x, y), (r, t)]) if x == r or y == t else box(x, y, r, t)
        for j, obj in enumerate(plan["objects"], 1):
            if obj["cell"] not in scope or obj_ids and j not in obj_ids:
                continue
            shape = Polygon(obj["polygon"])
            hit = sweep is not None and sweep.intersection(shape).area > EPS
            gap = shape.distance(opening)
            if not obj_ids and not hit and gap > PASSAGE and cat != "BED_WINDOW":
                continue
            if cat == "SWING_COLLISION" and not hit:
                continue
            if window and obj["kind"] not in _TALL | {"bed", "shower"}:
                continue
            choices.append((not hit, not bool(scope & numbers), gap, i, j))
    door_ids = sorted(op_ids)
    item_ids = sorted(obj_ids)
    for _, _, _, i, j in sorted(choices):
        if i not in door_ids:
            door_ids.append(i)
        if j not in item_ids:
            item_ids.append(j)
    return door_ids, item_ids


def _door_moves(plan, doors, items, tr):
    """Slide a leaf along the common wall, retaining its opening and net width."""
    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    for i in doors[:2]:
        op = plan["openings"][i-1]
        if op["kind"] != "door" or not op["b"] or op["sliding"] or op.get("folding"):
            continue
        a, b = floors[op["a"]].bounds, floors[op["b"]].bounds
        x, y, r, t = op["box"]
        axis = int(t-y > r-x)
        origin = op["box"][axis]
        span = max(r-x, t-y)
        low = round(max(a[axis], b[axis]))+FRAME
        high = round(min(a[axis+2], b[axis+2]))-span-FRAME
        if low > high:
            continue
        anchors = {low, high, (low+high)//2}
        for j in items[:2]:
            shape = Polygon(plan["objects"][j-1]["polygon"])
            anchors.update((round(shape.bounds[axis])-span-FRAME, round(shape.bounds[axis+2])+FRAME))
        # Handle IDs in direct_edit ignore unpartitioned boundaries.
        n = sum(o["kind"] != "open" for o in plan["openings"][:i])
        for start in sorted(anchors, key=lambda v: (abs(v-origin), v)):
            if not low <= start <= high or start == origin:
                continue
            try:
                q, (_, notes) = direct_edit.apply(plan, [("door", n, 0, start-origin)], set(), True, tr)
            except direct_edit.Blocked:
                continue
            # direct_edit refreshes open boundaries after all physical openings.
            leaf = q["openings"][n-1]
            if not any(Polygon(leaf["swing"]).intersection(Polygon(o["polygon"])).area > EPS
                       for o in q["objects"]):
                yield notes[0], q


def _mounting_side(item, shape, floor, fixtures, axis):
    """Use the front on the CAD symbol when the cabinet has left its support."""
    lo, hi = shape.bounds[axis::2]
    a, b = floor.bounds[axis::2]
    if item.get("approach"):
        return Polygon(item["approach"]).centroid.coords[0][axis] < (lo+hi)/2
    if item["kind"] in _TALL | {"bed"}:
        for path in fixtures:
            if len(path) != 2 or not shape.covers(LineString(path)):
                continue
            start, end = path
            if start[axis] == end[axis] and lo < start[axis] < hi:
                # The cross-line on a bed is on the pillow side, whereas
                # the pull on a wardrobe marks the side facing the room.
                if item["kind"] == "bed":
                    return start[axis] > (lo+hi)/2
                return start[axis] < (lo+hi)/2
    return abs(lo-a) > abs(b-hi)


def _positions(shape, floor, item, fixtures):
    """Keep wall-mounted objects on the same side, preserving their orientation."""
    kind = item["kind"]
    x, y, r, t = map(round, shape.bounds)
    left, bottom, right, top = map(round, floor.bounds)
    w, h = r-x, t-y
    mx, my = right-w, top-h
    xs, ys = {x, left, mx, (left+mx)//2}, {y, bottom, my, (bottom+my)//2}
    if kind in _TALL | {"basin", "bed"}:
        if (w < h) != (kind == "bed"):
            xs = {mx if _mounting_side(item, shape, floor, fixtures, 0) else left}
            side, low, high = ys, bottom, my
        else:
            ys = {my if _mounting_side(item, shape, floor, fixtures, 1) else bottom}
            side, low, high = xs, left, mx
        if kind == "bed" and high-low >= 2*PASSAGE:
            # Reserve a reachable side for adjacent fittings. The room
            # edges remain fallback choices in tighter bedrooms.
            side.update((low+PASSAGE, high-PASSAGE))
    if kind == "shower":
        xs, ys = {left, mx}, {bottom, my}

    def order(delta):
        dx, dy = delta
        tight = False
        if kind == "bed":
            start = x+dx if w < h else y+dy
            tight = min(start-low, high-start) < PASSAGE
        return tight, abs(dx)+abs(dy), dx, dy

    return sorted(((a-x, b-y) for a, b in product(xs, ys) if (a, b) != (x, y)), key=order)


def _fixture_moves(plan, items, tr):
    """Alternate objects so one cannot exhaust all three furniture trials."""
    cells = {c["number"]: c for c in plan["cells"]}
    movable = [i for i in items if plan["objects"][i-1]["kind"] in _MOVABLE]
    streams = [_move_fixture(plan, j, cells, tr) for j in movable[:2]]
    while streams:
        stream = streams.pop(0)
        candidate = next(stream, None)
        if candidate is not None:
            streams.append(stream)
            yield candidate


def _move_fixture(plan, j, cells, tr):
    item = plan["objects"][j-1]
    kind = item["kind"]
    room = cells[item["cell"]]
    floor, shape = Polygon(room["polygon"]), Polygon(item["polygon"])
    if not shape.equals(shape.envelope):
        return
    fixed = union_all([Polygon(o["polygon"]) for o in plan["objects"] if o is not item]
                      + [Polygon(o["swing"]) for o in plan["openings"] if o.get("swing")])
    glass = [box(*op["box"]) for op in plan["openings"] if op["kind"] == "window"]
    x, y, r, t = shape.bounds
    for dx, dy in _positions(shape, floor, item, plan["geometry"]["fixtures"]):
        candidate = box(x+dx, y+dy, r+dx, t+dy)
        if not floor.covers(candidate) or fixed.intersection(candidate).area > EPS:
            continue
        if kind in _TALL | {"shower"} and any(candidate.distance(g) < 300 for g in glass):
            continue
        try:
            q = translated_fixture(plan, j, dx, dy)
        except ValueError:
            break
        label = tr(*_NAMES[kind])
        yield tr(f"{room['name']} · déplacement de {label.lower()} de ({dx:+d}, {dy:+d}) mm.",
                 f"{room['name']} · {label} moved by ({dx:+d}, {dy:+d}) mm."), q


def _lounge_moves(plan, living, opening_index, tr):
    """Clear an open threshold while keeping sofa, coffee table and dining group.

    A lone sofa translation can strand the chairs in a notched room. Turn the
    lounge across the blocked edge and try offsetting the coffee table towards
    the nearer armrest. Keep the 300 mm gap and all existing footprints.
    """
    op = plan["openings"][opening_index-1]
    n = living["number"]
    if op["kind"] != "open" or n not in (op["a"], op["b"]):
        return
    lounge = [o for o in plan["objects"] if o["cell"] == n and o["kind"] in {"sofa", "table"}]
    if sorted(o["kind"] for o in lounge) != ["sofa", "table"]:
        return
    fixed = [Polygon(o["polygon"]) for o in plan["objects"] if o not in lounge]
    fixed.extend(Polygon(o["swing"]) for o in plan["openings"] if o.get("swing"))
    room = Polygon(living["polygon"])
    free = room.difference(union_all(fixed))
    x, y, r, t = op["box"]
    axis = int(r-x > t-y)
    threshold = op["box"][axis]
    pair = [Polygon(o["polygon"]) for o in sorted(lounge, key=lambda o: o["kind"])]
    # Skip the initial tightening, then try the closest wall positions first.
    positions = islice(_lounge_positions(room, *pair), 1, None)
    for sofa, coffee in sorted(positions, key=lambda p: abs(p[0].centroid.coords[0][axis]-threshold)):
        a, b, c, d = sofa.bounds
        if int(d-b > c-a) != axis:
            continue
        edge = axis if threshold <= sofa.centroid.coords[0][axis] else axis+2
        shift = sofa.bounds[edge]-coffee.bounds[edge]
        for delta in dict.fromkeys([0, round(shift/2), round(shift)]):
            table = translate(coffee, xoff=0 if axis else delta, yoff=delta if axis else 0)
            if not free.covers(sofa.union(table).envelope):
                continue
            q = deepcopy(plan)
            _install_lounge(q, n, sofa, table)
            if not dining_valid(q) or opening_index not in walkable(q, by_opening=True):
                continue
            _label(q, next(c for c in q["cells"] if c["number"] == n))
            yield tr("Séjour · canapé et table basse réorientés pour libérer le passage direct.",
                     "Living room · sofa and coffee table reoriented to clear the direct passage."), q


def _repairs(plan, ticket):
    def tr(fr, en):
        return en if ticket.get("lang") == "en" else fr

    cat = ticket["category"]
    rooms = {c["role"]: c for c in plan["cells"]}
    if cat == "WC_CLEARANCE" and "wc" in rooms:
        q = deepcopy(plan)
        wc = next((c for c in q["cells"] if c["role"] == "wc"
                   and c["number"] == ticket.get("cell_number", rooms["wc"]["number"])), None)
        if wc is None:
            return
        _fold(q, wc)
        if q["openings"] != plan["openings"]:
            yield tr("WC · porte pliante proposée à passage net constant.",
                     "WC · folding door proposed with unchanged clear width."), q
        return
    if cat == "FRIDGE_MISSING" and "kitchen" in rooms:
        if any(o["kind"] == "fridge" for o in plan["objects"]):
            return
        q = deepcopy(plan)
        kitchen = next(c for c in q["cells"] if c["role"] == "kitchen")
        _fridge(q, kitchen)
        if q["objects"] != plan["objects"]:
            _label(q, kitchen)
            yield tr("Cuisine · réfrigérateur intégré au plan de travail.",
                     "Kitchen · fridge module integrated in the run."), q
        return
    if cat not in _ROUTE | _FITTINGS | _OPENINGS | {"DINING_MISSING", "DINING_FIT"}:
        return
    doors, items = _targets(plan, ticket)
    if (cat == "PASSAGE_BLOCKED" and "living" in rooms and ticket.get("opening_index")
            and any(plan["objects"][j-1]["kind"] in {"sofa", "table"} for j in items)):
        yield from islice(_lounge_moves(plan, rooms["living"], ticket["opening_index"], tr), 2)
    if "living" in rooms and (cat.startswith("DINING")
                              or any(plan["objects"][j-1]["kind"] in GROUP for j in items)):
        q = deepcopy(plan)
        if rearrange_dining(q) and q["objects"] != plan["objects"]:
            yield tr("Séjour · groupe repas réimplanté à capacité constante.",
                     "Living room · dining group repositioned at the same capacity."), q
        if cat.startswith("DINING"):
            return
    if cat in _FITTINGS:
        doors = []
    doors = islice(_door_moves(plan, doors, items, tr), 3)
    fixtures = islice(_fixture_moves(plan, items, tr), 3)
    if ticket.get("owner") == "openings_agent":
        yield from doors
        yield from fixtures
    else:
        yield from fixtures
        yield from doors


def proposals(plan, ticket):
    """At most six alternatives, each built directly from the unchanged parent."""
    if plan.get("level") or plan.get("extended"):
        return
    try:
        yield from islice(_repairs(plan, ticket), 6)
    except (KeyError, IndexError, ArithmeticError, TypeError, ValueError, GEOSException):
        # A malformed or unsupported drawing is never accepted by this agent.
        return
