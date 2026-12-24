"""Local transformations on private copies of SMK 2.8 drawings.

Plans originate in the server-side study archive. Edits act in millimetres on
actual footprints and never scale a PDF, SVG or block. The caller must run
the complete geometry and brief audits after each proposal.
"""
from copy import deepcopy

from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.ops import polylabel

from plan_geometry import add_limits, opening
from studio_plan import outline, rect


def _polygon(p):
    if p.geom_type != "Polygon" or p.interiors or p.is_empty or not p.is_valid:
        raise ValueError("Disconnected or empty area")
    return [(round(x), round(y)) for x, y in list(p.simplify(0).exterior.coords)[:-1]]


def _bounds(plan):
    return tuple(round(plan["envelope"][k]*1000) for k in ("width", "depth", "wall", "partition"))


def _trim_worktop(plan, cells):
    """Only a free worktop end can be shortened. The sink and hob stay intact."""
    for obj in plan["objects"]:
        if obj["kind"] != "counter" or obj["cell"] not in cells:
            continue
        floor = Polygon(cells[obj["cell"]]["polygon"])
        old = Polygon(obj["polygon"])
        if floor.covers(old):
            continue
        trimmed = old.intersection(floor)
        if trimmed.is_empty or not trimmed.equals(trimmed.envelope) or trimmed.area < 335000:
            raise ValueError("Counter too short")
        for k, path in enumerate(plan["geometry"]["fixtures"]):
            if len(path) >= 4 and Polygon(path).equals(old):
                points = _polygon(trimmed)
                obj["polygon"] = points
                plan["geometry"]["fixtures"][k] = points+[points[0]]
                break
        else:
            raise ValueError("No matching worktop")
        for path in plan["geometry"]["fixtures"]:
            # Outline of an appliance originally inset in this worktop.
            symbol = LineString(path)
            if old.contains(symbol) and not trimmed.covers(symbol):
                raise ValueError("Appliance overhang")


def _refresh(plan, changed):
    """Regenerate annotations from measured geometry; keep other cells verbatim."""
    cells = {c["number"]: c for c in plan["cells"] if c["number"] in changed}
    _trim_worktop(plan, cells)
    plan["openings"] = [o for o in plan["openings"] if o["kind"] != "open"]
    add_limits(plan)
    w, h, a, _ = _bounds(plan)
    dims = list(plan["dimensions"][:2])
    for op in plan["openings"]:
        if op["kind"] == "open":
            continue
        x, y, r, u = op["box"]
        jamb = 50 if op["kind"] == "door" else 0
        if r-x >= u-y:
            dims.append((0, x+jamb, r-jamb, (y+u)//2, y))
        else:
            dims.append((1, y+jamb, u-jamb, (x+r)//2, x))
    for cell in plan["cells"]:
        n = cell["number"]
        floor = Polygon(cell["polygon"])
        if n in cells:
            obstacles = [Polygon(obj["polygon"]) for obj in plan["objects"] if obj["cell"] == n]
            obstacles.extend(Polygon(o["swing"]) for o in plan["openings"] if o["swing"] and n in (o["a"], o["b"]))
            free = floor.difference(union_all(obstacles))
            pieces = [p for p in get_parts(free) if p.area > 0]
            if not pieces:
                raise ValueError("No unobstructed area")
            point = polylabel(max(pieces, key=lambda p: p.area), tolerance=40)
            cell.update(label=(round(point.x), round(point.y)), area_mm2=int(floor.area),
                        area=round(floor.area/1e6, 2))
        # In an orthogonal room every slice between successive vertex levels
        # has the same spans. Prefer a long, continuous span with the usual
        # 145 mm inset on both sides, so a thin return cannot set the room size.
        for vertical in (0, 1):
            levels = sorted({p[1-vertical] for p in cell["polygon"]})
            choices = []
            for low, high in zip(levels, levels[1:]):
                inset = min(145, (high-low)//2)
                if not inset:
                    continue  # No interior coordinate on the millimetre grid.
                axis = high-inset if vertical else low+inset
                line = LineString([(axis, a), (axis, h-a)] if vertical else [(a, axis), (w-a, axis)])
                for span in get_parts(floor.intersection(line)):
                    if span.length:
                        bounds = span.bounds
                        dim = (vertical, round(bounds[vertical]), round(bounds[vertical+2]), axis, axis)
                        choices.append((inset == 145, span.length, axis if vertical else -axis, dim))
            if not choices:
                raise ValueError("No measurable interior span")
            dims.append(max(choices)[-1])
    plan["dimensions"] = dims
    plan["area"] = round(sum(c["area_mm2"] for c in plan["cells"])/1e6, 2)
    plan.pop("stamp", None)


def windows(source, target, width=None, direction=None):
    """Cut an actual opening, keeping 200 mm of solid wall at both ends.

    The clear wall segment must overlap the room's façade. Use both horizontal
    and vertical walls and reject openings behind fixed furniture.
    """
    w, h, a, _ = _bounds(source)
    room = next(c for c in source["cells"] if c["number"] == target)
    floor = Polygon(room["polygon"])
    choices = []
    for k, wall in enumerate(source["geometry"]["walls"]):
        x, y, r, u = map(int, Polygon(wall).bounds)
        if y == 0 and u == a:
            side, inside, vert = "south", u, False
        elif u == h and y == h-a:
            side, inside, vert = "north", y, False
        elif x == 0 and r == a:
            side, inside, vert = "west", r, True
        elif r == w and x == w-a:
            side, inside, vert = "east", x, True
        else:
            continue
        if direction and direction != side:
            continue
        wall_line = LineString([(inside, y), (inside, u)] if vert else [(x, inside), (r, inside)])
        available = floor.boundary.intersection(wall_line)
        for obj in source["objects"]:
            if obj["cell"] == target:
                available = available.difference(Polygon(obj["polygon"]).buffer(120))
        for span in get_parts(available):
            if span.length < 1000:
                continue
            i = int(vert)
            lo, hi = round(span.bounds[i])+200, round(span.bounds[i+2])-200
            length = width or min(1200, (hi-lo)//100*100)
            if length < 600 or length > hi-lo:
                continue
            first = (lo+hi-length)//2
            choices.append((length, hi-lo, side, vert, k, first, first+length, x, y, r, u))
    for length, _, side, vert, k, first, last, x, y, r, u in sorted(choices, reverse=True):
        q = deepcopy(source)
        geom = q["geometry"]
        if vert:
            split = [rect(x, y, r, first), rect(x, last, r, u)]
            bounds = [x, first, r, last]
        else:
            split = [rect(x, y, first, u), rect(last, y, r, u)]
            bounds = [first, y, last, u]
        geom["walls"][k:k+1] = split
        q["openings"].append(opening("window", target, 0, bounds))
        def vertex(along, across):
            return (x+across, along) if vert else (along, y+across)
        for z in (a//4, a//2, 3*a//4):
            geom["windows"].append([vertex(first, z), vertex(last, z)])
        for t in (first+30, (first+last)//2, last-30):
            geom["windows"].append([vertex(t, a//4), vertex(t, 3*a//4)])
        q["dimensions"].append((int(vert), first, last, (x+r)//2 if vert else (y+u)//2, x if vert else y))
        yield q, ("window", target, side, length)


def _strip(adjacent, bounds, amount):
    x, y, r, u = bounds
    length = max(r-x, u-y)
    shift = round(amount/length)
    if shift <= 0:
        raise ValueError("Sub-millimetre change")
    for sign in (-1, 1):
        strip = box(x, y, r, y+sign*shift) if y == u else box(x, y, x+sign*shift, u)
        if adjacent.covers(strip):
            return strip
    raise ValueError("Not enough free depth")


def _move(source, target, neighbours, delta, update_targets, absolute, first_share=None):
    q = deepcopy(source)
    cells = {c["number"]: c for c in q["cells"]}
    dest = cells[target]
    total = sum(cells[j]["area_mm2"] for j, _ in neighbours)
    left = delta
    for index, (j, bounds) in enumerate(neighbours):
        if index == len(neighbours)-1:
            amount = left
        elif first_share is not None:
            amount = round(delta*first_share)
        else:
            amount = round(delta*cells[j]["area_mm2"]/total)
        donor, receiver = (cells[j], dest) if amount > 0 else (dest, cells[j])
        first, second = Polygon(donor["polygon"]), Polygon(receiver["polygon"])
        stripe = _strip(first, bounds, abs(amount))
        donor["polygon"] = _polygon(first.difference(stripe))
        receiver["polygon"] = _polygon(second.union(stripe))
        left -= stripe.area * (1 if amount > 0 else -1)
    if abs(left) > 5000:
        raise ValueError("Millimetre grid cannot achieve requested area")
    changed = [target]+[j for j, _ in neighbours]
    _refresh(q, changed)
    if q.get("furnishing"):
        from furnishing import restore_dining
        for n in changed:
            if cells[n]["role"] == "living":
                restore_dining(q, cells[n])
    if update_targets:
        old = {c["number"]: c for c in source["cells"]}
        # Explicit new programme: compensate the chosen change in adjacent
        # open spaces only. Before/after values are shown before confirmation.
        goal = round((old[target]["area_mm2"]+delta)/1e6 if absolute else
                     old[target]["requested"]+delta/1e6, 2)
        dest["requested"] = goal
        balance = sum(old[i]["requested"] for i in changed)-goal
        partner_area = sum(cells[j]["area_mm2"] for j, _ in neighbours)
        rest = balance
        for j, _ in neighbours[:-1]:
            cells[j]["requested"] = round(rest*cells[j]["area_mm2"]/partner_area, 2)
            balance -= cells[j]["requested"]
        cells[neighbours[-1][0]]["requested"] = round(balance, 2)
        if any(cells[i]["requested"] < .1 for i in changed):
            raise ValueError("Invalid compensation")
    return q


def resize(source, target, delta, locks, *, update_targets=True, absolute=False):
    """Exchange floor between adjoining open uses with a fixed gross and net area."""
    cells = {c["number"]: c for c in source["cells"]}
    neighbours = []
    for op in source["openings"]:
        if op["kind"] != "open" or target not in (op["a"], op["b"]):
            continue
        j = op["a"]+op["b"]-target
        if j not in locks and op["clear"] >= 800 and cells[j]["role"] in ("living", "kitchen", "entry", "corridor"):
            neighbours.append((j, op["box"]))
    neighbours.sort(key=lambda n: (cells[n[0]]["role"] == "corridor", -cells[n[0]]["area_mm2"]))
    options = [([n], None) for n in neighbours]
    # Prefer a proportional transfer on parallel edges. A nearby threshold
    # can rule it out even when the neighbours together have enough space.
    # Sample both intermediate splits between equal and single-room funding.
    # Each resulting footprint still has to pass the full access audit.
    for axis in (1, 0):
        pair = [(n, edge) for n, edge in neighbours if edge[axis] == edge[axis+2]
                and cells[n]["role"] in ("kitchen", "entry")]
        if len(pair) == 2 and pair[0][0] != pair[1][0]:
            options.insert(0, (pair, None))
            options.extend((pair, share) for share in (.75, .25))
            break
    # An open return beside an entrance may be shorter than a passage.
    # Try a compact transfer around the corner instead of taking area from
    # the hall under the bedroom doors. The hallway itself is never moved.
    # These are zoning boundaries, not substitute door openings.
    if cells[target]["role"] == "living" and delta > 0:
        for op in source["openings"]:
            if op["kind"] != "open" or target not in (op["a"], op["b"]) or op["clear"] >= 800:
                continue
            j = op["a"]+op["b"]-target
            if cells[j]["role"] != "entry" or j in locks:
                continue
            floor = Polygon(cells[j]["polygon"])
            x, y, r, top = op["box"]
            vertical = x == r
            for length in (round(delta**.5), 800):
                if length <= op["clear"]:
                    continue
                for bounds in ([(x, y, x, y+length), (x, top-length, x, top)] if vertical else
                               [(x, y, x+length, y), (r-length, y, r, y)]):
                    if floor.boundary.covers(LineString([bounds[:2], bounds[2:]])):
                        options.append(([(j, bounds)], None))
    for selected, share in options:
        try:
            q = _move(source, target, selected, delta, update_targets, absolute, share)
        except ValueError:
            continue
        yield q, ("resize", target)


def shorten_routes(source, locks):
    """Shift door assemblies toward the entrance along the same corridor wall."""
    _, _, _, t = _bounds(source)
    entrance = next(o for o in source["openings"] if o["kind"] == "door" and not o["b"])
    middle = (entrance["box"][0]+entrance["box"][2])/2
    q = deepcopy(source)
    g = q["geometry"]
    distance = 0
    for op in q["openings"]:
        i, j = op["a"], op["b"]
        if op["kind"] != "door" or not j or op["sliding"] or {i, j} & locks:
            continue
        x, y, r, u = op["box"]
        if u-y != t:
            continue
        row = [(k, tuple(map(int, Polygon(p).bounds))) for k, p in enumerate(g["partitions"])]
        left = next(((k, b) for k, b in row if b[1:] == (y, x, u)), None)
        right = next(((k, b) for k, b in row if b[:2] == (r, y) and b[3] == u), None)
        if not left or not right:
            continue
        a0, b0 = left[1][0], right[1][2]
        # Retain 50 mm on each side beyond jambs and the return wall.
        toward = -1 if middle < (x+r)/2 else 1
        step = min(300, x-a0-t-50 if toward < 0 else b0-r-50)
        if step < 20:
            continue
        dx = toward*step
        if abs((x+r)/2+dx-middle) >= abs((x+r)/2-middle):
            continue
        g["partitions"][left[0]] = rect(a0, y, x+dx, u)
        g["partitions"][right[0]] = rect(r+dx, y, b0, u)
        bounds = box(x, y-op["clear"], r, u+op["clear"])
        for k, path in enumerate(g["doors"]):
            if bounds.covers(LineString(path)):
                g["doors"][k] = [(px+dx, py) for px, py in path]
        op["swing"] = [(px+dx, py) for px, py in op["swing"]]
        op["box"] = [x+dx, y, r+dx, u]
        distance += abs(dx)
    if distance:
        _refresh(q, set())
        yield q, ("routes", distance)
