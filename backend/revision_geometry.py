"""Local edits for orthogonal rooms on the integer millimetre grid.

Only a whole, straight non-exterior partition between two adjacent spaces can
slide. Each candidate is a private copy. The caller runs the complete brief,
lock, clearance, area and geometry checks before exposing any result.
"""
from copy import deepcopy

from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.errors import GEOSException

from plan_changes import _polygon, _refresh
from studio_plan import rect, outline
from plan_quality import EPS, PASSAGE, _channel


def _bounds(shape):
    return tuple(map(round, shape.bounds))


def _line(bounds, axis, at):
    x, y, r, u = bounds
    return LineString([(at, y), (at, u)] if axis == 0 else [(x, at), (r, at)])


def _translate(path, axis, step):
    return [(x+step, y) if not axis else (x, y+step) for x, y in path]


def _move_symbols(paths, search, axis, step):
    """Move model strokes (incl. pillows, leaves and jambs) without scaling."""
    moved = False
    for idx, stroke in enumerate(paths):
        if search.covers(LineString(stroke)):
            paths[idx] = _translate(stroke, axis, step)
            moved = True
    if not moved:
        raise ValueError("Missing CAD symbol")


def _slide_fittings(plan, changes, axis):
    for item in plan["objects"]:
        n = item["cell"]
        if n not in changes:
            continue
        old, new = changes[n]
        footprint = Polygon(item["polygon"])
        extents = _bounds(footprint)
        for edge in (axis, axis+2):
            shift = new[edge] - old[edge]
            if not shift or abs(extents[edge]-old[edge]) > 80 and box(*new).covers(footprint):
                continue
            layer = "sanitary" if item["kind"] in ("shower", "basin", "toilet") else "fixtures"
            _move_symbols(plan["geometry"][layer], footprint, axis, shift)
            item["polygon"] = _translate(item["polygon"], axis, shift)
            if "approach" in item:
                item["approach"] = _translate(item["approach"], axis, shift)
            break


def _reframe(plan, op, axis, step):
    """Slide an aperture along its existing wall, exposing no unfilled gap."""
    g = plan["geometry"]
    wall = g["walls" if not op["b"] else "partitions"]
    bounds = op["box"]
    across = 1-axis
    blocks = [(idx, list(_bounds(Polygon(p)))) for idx, p in enumerate(wall)]
    supports = [(i, b) for i, b in blocks if b[across::2] == list(bounds[across::2])]
    absorbed = set()
    for side in (axis, axis+2):
        other = (side+2) % 4
        support = next(((i, b) for i, b in supports if b[other] == bounds[side]), None)
        if not support:
            raise ValueError("Aperture near a corner")
        index, edge = support
        edge[other] += step
        while edge[axis+2] - edge[axis] < 20:
            # Two adjacent rooms may have separate but contiguous heads.
            # Merge only as far as the moving aperture actually requires.
            more = next(((i, b) for i, b in supports
                         if i not in absorbed and i != index and b[other] == edge[side]), None)
            if not more:
                raise ValueError("Insufficient solid wall")
            other_index, extra = more
            absorbed.add(other_index)
            edge[side] = extra[side]
        wall[index] = rect(*edge)
    for k in sorted(absorbed, reverse=True):
        del wall[k]
    search = box(*bounds)
    if op["swing"]:
        search = search.union(Polygon(op["swing"])).envelope
    _move_symbols(g["doors" if op["kind"] == "door" else "windows"], search, axis, step)
    op["swing"] = _translate(op["swing"], axis, step)
    op["box"] = [v+step if i % 2 == axis else v for i, v in enumerate(bounds)]


def _slide_openings(plan, changes, axis, margin, shell, locks):
    events = []
    for op in plan["openings"]:
        if op["kind"] == "open":
            continue
        affected = set((op["a"], op["b"])) & changes.keys()
        if len(affected) != 1:
            continue
        old, new = changes[affected.pop()]
        x, y, r, u = op["box"]
        if (r-x > u-y) != (axis == 0):
            continue
        lo, hi = op["box"][axis::2]
        # Move a door with its return wall. Keep windows in place whenever
        # possible. An unlocked façade is required if its pier must be moved.
        step = 0
        if op["kind"] == "door":
            if lo-old[axis] < 200:
                step = new[axis] - old[axis]
            elif old[axis+2]-hi < 200:
                step = new[axis+2] - old[axis+2]
            if margin == 25 and new[axis+2]-new[axis] < old[axis+2]-old[axis]:
                if lo-old[axis] < 200:
                    step = new[axis]+margin-lo
                elif old[axis+2]-hi < 200:
                    step = new[axis+2]-margin-hi
        reserve = margin if op["kind"] == "door" else 150
        if hi-lo+2*reserve > new[axis+2]-new[axis]:
            raise ValueError("Aperture too wide")
        step = max(new[axis]+reserve-lo, min(step, new[axis+2]-reserve-hi))
        if step:
            if op["sliding"] or (not op["b"] and shell) or {op["a"], op["b"]} & locks:
                raise ValueError("Locked opening")
            _reframe(plan, op, axis, step)
            events.append((op["kind"], abs(step)))
    return events


def _interfaces(plan, cells, target, locks):
    thickness = round(plan["envelope"]["partition"] * 1000)
    rooms = {n: Polygon(c["polygon"]) for n, c in cells.items() if n not in locks}
    for index, points in enumerate(plan["geometry"]["partitions"]):
        strip = Polygon(points)
        bounds = _bounds(strip)
        axis = 0 if bounds[2]-bounds[0] == thickness else 1
        length = bounds[3-axis]-bounds[1-axis]
        if length < 800 or bounds[axis+2]-bounds[axis] != thickness or not strip.equals(box(*bounds)):
            continue
        if not strip.intersects(rooms[target]):
            continue
        sides = []
        for edge in (axis, axis+2):
            span = _line(bounds, axis, bounds[edge])
            sides.append(next((n for n, p in rooms.items() if p.boundary.covers(span)), None))
        if None in sides or target not in sides or sides[0] == sides[1]:
            continue
        if all(rooms[n].equals(rooms[n].envelope) and
               _bounds(rooms[n])[1-axis::2] == bounds[1-axis::2] and
               cells[n]["role"] not in ("corridor", "entry", "kitchen") for n in sides):
            yield index, bounds, axis, length, sides


def partitions(source, target, delta, locks, absolute=False, shell=True):
    """Shift a full shared partition, changing two room areas by opposite amounts."""
    cells = {c["number"]: c for c in source["cells"]}
    for index, bounds, axis, length, sides in _interfaces(source, cells, target, locks):
        step = round(delta/length) * (1 if target == sides[0] else -1)
        if not step or abs(abs(step)*length-abs(delta)) > 5000:
            continue
        changes = {}
        for n, edge in zip(sides, (axis+2, axis)):
            old = _bounds(Polygon(cells[n]["polygon"]))
            new = list(old)
            new[edge] += step
            changes[n] = old, new
        if any(new[axis+2] - new[axis] < 800 for _, new in changes.values()):
            continue
        neighbour = sides[0]+sides[1]-target
        base = cells[target]["area_mm2"]/1e6 if absolute else cells[target]["requested"]
        goal = round(base+delta/1e6, 2)
        other = round(cells[target]["requested"]+cells[neighbour]["requested"]-goal, 2)
        if min(goal, other) < .1:
            continue
        for margin in (100, 25):
            q = deepcopy(source)
            try:
                wall = q["geometry"]["partitions"][index]
                q["geometry"]["partitions"][index] = _translate(wall, axis, step)
                for cell in q["cells"]:
                    n = cell["number"]
                    if n in changes:
                        cell["polygon"] = rect(*changes[n][1])
                        cell["requested"] = goal if n == target else other
                _slide_fittings(q, changes, axis)
                openings = _slide_openings(q, changes, axis, margin, shell, locks)
                _refresh(q, sides)
            except (ValueError, GEOSException):
                continue
            yield q, ("partition", target, neighbour, abs(step), openings)


def storage_access(plan):
    """A new wardrobe keeps free frontage after subsequent changes, too.

    Erode walkable areas as for room access. For a reserved 800 mm square
    the exact centre must be reachable by a person of that diameter.
    """
    fronts = [obj for obj in plan["objects"] if obj.get("approach")]
    if not fronts:
        return True
    areas = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    fittings = [Polygon(o["polygon"]) for o in plan["objects"]]
    occupied = union_all(fittings+[Polygon(o["swing"]) for o in plan["openings"] if o["swing"]])
    centres = []
    for item in fronts:
        face = Polygon(item["approach"])
        if not areas[item["cell"]].covers(face) or occupied.intersection(face).area > 0:
            return False
        centres.append(face.centroid)
    floor = box(0, 0, plan["width"]*1000, plan["depth"]*1000)
    passages, entries = [], []
    for op in plan["openings"]:
        if op["kind"] == "door":
            x, y, r, u = op["box"]
            throat = _channel(op["box"], r-x > u-y, op["clear"], not op["b"])
            passages.append(throat)
            if not op["b"]:
                entries.append(throat.difference(floor))
    usable = union_all([*areas.values(), *passages]).difference(union_all(fittings))
    free = usable.buffer(-PASSAGE/2+EPS, quad_segs=64)
    outside = union_all(entries)
    reached = union_all([p for p in get_parts(free) if p.intersects(outside)])
    return all(reached.covers(point) for point in centres)


def wardrobes(source, target, width=None):
    """Install a sliding wardrobe against a solid wall with an 800 mm approach."""
    room = next(c for c in source["cells"] if c["number"] == target)
    if room["role"] in ("bath", "wc", "corridor", "patio"):
        return
    floor = Polygon(room["polygon"])
    g = source["geometry"]
    solid = union_all([Polygon(p) for p in [*g["walls"], *g["partitions"]]])
    walls = floor.boundary.intersection(solid)
    occupied = union_all([Polygon(o["polygon"]) for o in source["objects"] if o["cell"] == target] +
                         [Polygon(op["swing"]) for op in source["openings"] if op["swing"]])
    depth, approach = 600, 800
    for length in ([width] if width else (1200, 1000, 800)):
        for span in get_parts(walls):
            if span.geom_type != "LineString" or span.length < length:
                continue
            x, y, r, u = _bounds(span)
            if x != r and y != u:
                continue
            horizontal = y == u
            start, end, cross = (x, r, y) if horizontal else (y, u, x)
            for pos in dict.fromkeys(((start+end-length)//2, start, end-length)):
                for direction in (1, -1):
                    def point(a, b):
                        i, j = pos+a, cross+direction*b
                        return (i, j) if horizontal else (j, i)
                    strip = box(*point(0, 0), *point(length, depth+approach))
                    if not floor.covers(strip) or occupied.intersection(strip).area > 0:
                        continue
                    shape = box(*point(0, 0), *point(length, depth))
                    if any(shape.intersects(box(*op["box"])) for op in source["openings"]
                           if op["kind"] in ("door", "window")):
                        continue
                    q = deepcopy(source)
                    front = box(*point((length-800)//2, depth), *point((length+800)//2, depth+approach))
                    q["objects"].append(dict(kind="wardrobe", cell=target, polygon=_polygon(shape),
                                             approach=_polygon(front)))
                    if not storage_access(q):
                        continue
                    q["geometry"]["fixtures"].extend([
                        outline(*_bounds(shape)), [point(0, depth-60), point(length, depth-60)],
                        [point(length//2, 0), point(length//2, depth-60)]])
                    _refresh(q, [target])
                    yield q, ("wardrobe", target, length, depth)
