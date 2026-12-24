"""Local furniture and open-plan transformations in integer millimetres.

Only approved source geometry is read. The caller verifies the whole brief and
all physical locks after each edit. Exterior apertures never move in this module.
"""
from copy import deepcopy
from itertools import product
from math import sqrt

from shapely import LineString, Polygon, Point, box, get_parts, union_all
from shapely.errors import GEOSException

from plan_changes import _bounds, _polygon, _refresh, windows
from studio_plan import outline, rect, ellipse
from revision_geometry import storage_access

SIDES = ("south", "north", "west", "east")


def _roles(plan):
    return {c["role"]: c["number"] for c in plan["cells"]}


def _bounds_int(shape):
    return tuple(map(round, shape.bounds))


def _wall(plan, side):
    w, h, a, _ = _bounds(plan)
    x, y = w-a, h-a
    return LineString({
        "south": [(a, a), (x, a)], "north": [(a, y), (x, y)],
        "west": [(a, a), (a, y)], "east": [(x, a), (x, y)],
    }[side])


def at_destination(plan, side):
    ids = _roles(plan)
    if "kitchen" not in ids:
        return False
    n = ids["kitchen"]
    if side == "entry":
        return "entry" in ids and any(o["kind"] == "open" and {o["a"], o["b"]} == {n, ids["entry"]}
                                      and o["clear"] >= 800 for o in plan["openings"])
    room = next(c for c in plan["cells"] if c["number"] == n)
    edge = Polygon(room["polygon"]).boundary.intersection(_wall(plan, side))
    return any(part.length >= 800 for part in get_parts(edge))


def _remove(plan, objects):
    """Remove all drawing strokes belonging to these exact furniture footprints."""
    shapes = [Polygon(o["polygon"]) for o in objects]
    plan["objects"] = [o for o in plan["objects"] if o not in objects]
    layer = plan["geometry"]["fixtures"]
    layer[:] = [path for path in layer if not any(s.covers(LineString(path)) for s in shapes)]


def office(source, target, lang):
    """Reuse the former bed footprint. A seat and desk replace bed and pillows."""
    beds = [o for o in source["objects"] if o["cell"] == target and o["kind"] == "bed"]
    if len(beds) != 1:
        return
    footprint = Polygon(beds[0]["polygon"])
    x, y, r, u = _bounds_int(footprint)
    horizontal = r-x >= u-y
    long, short = sorted((r-x, u-y), reverse=True)
    if long < 1400 or short < 1300 or not footprint.equals(footprint.envelope):
        return
    original = next(c for c in source["cells"] if c["number"] == target)
    if original["role"] != "bedroom":
        return
    window = next((box(*o["box"]) for o in source["openings"]
                   if o["kind"] == "window" and o["a"] == target and not o["b"]), None)
    if window is None:
        return
    name = "Bureau" if lang == "fr" else "Office"
    taken = {c["name"].casefold() for c in source["cells"]}
    if name.casefold() in taken:
        name += " " + str(next(i for i in range(2, len(taken)+3) if f"{name} {i}".casefold() not in taken))
    low = (window.centroid.y <= (y+u)/2 if horizontal else window.centroid.x <= (x+r)/2)
    for below in (low, not low):
        q = deepcopy(source)
        _remove(q, beds)
        room = next(c for c in q["cells"] if c["number"] == target)
        room.update(name=name, role="office", group="other", master=False)
        g = q["geometry"]["fixtures"]

        def point(a, b):
            if not below:
                b = short-b
            return (x+a, y+b) if horizontal else (x+b, y+a)

        mid = long//2
        for kind, bounds in (("desk", (mid-700, 0, mid+700, 700)),
                             ("chair", (mid-230, 805, mid+230, 1265))):
            path = [point(*p) for p in outline(*bounds)]
            g.append(path)
            q["objects"].append(dict(cell=target, kind=kind, polygon=path[:-1]))
        g.append([point(*p) for p in outline(mid-255, 95, mid+255, 200)])
        g.append([point(*p) for p in outline(mid-180, 385, mid+180, 520)])
        g.append([point(mid-230, 1190), point(mid+230, 1190)])
        # A real seat needs a reachable approach, at the back or from
        # either side. Keep that reservation active on subsequent edits.
        chair = q["objects"][-1]
        for a, b in ((mid-400, 1265), (mid-1030, 805), (mid+230, 805)):
            chair["approach"] = [point(*v) for v in rect(a, b, a+800, b+800)]
            if storage_access(q):
                # Retain dimensions and labels. The furniture is entirely
                # contained within the previous furniture footprint.
                yield q, ("office", original["name"], name)
                break


def _entry_side(plan):
    for op in plan["openings"]:
        if not op["b"] and op["kind"] == "door":
            return next((s for s in SIDES if _wall(plan, s).intersects(box(*op["box"]))), None)
    return None


def _corners(day, face, horizontal):
    """Local x follows a façade. Local y runs inwards."""
    for run in get_parts(day.boundary.intersection(face)):
        if run.length < 800:
            continue
        x, y, r, t = _bounds_int(run)
        s = 1 if (y if horizontal else x) == (day.bounds[1] if horizontal else day.bounds[0]) else -1
        for a, b, d in ((x, y, 1), (r, t, -1)):
            if horizontal:
                yield lambda u, v, x=a, y=b, j=d, i=s: (x+j*u, y+i*v)
            else:
                yield lambda u, v, x=a, y=b, j=d, i=s: (x+i*v, y+j*u)


def _shapes(plan, day, source, side):
    """Rectangles plus returns that leave the existing lounge window usable."""
    horizontal = side in ("north", "south")
    face = _wall(plan, side)
    area = source.area
    widths = (source.bounds[2]-source.bounds[0], source.bounds[3]-source.bounds[1],
              round(sqrt(area)), 2400, 3000, 3600)
    windows = [box(*o["box"]) for o in plan["openings"] if o["kind"] == "window" and not o["b"]]
    for at in _corners(day, face, horizontal):
        # Keep the lounge's primary opening with the lounge when possible.
        limits = [face.intersection(w) for w in windows if face.intersects(w)]
        distances = [edge.distance(Point(at(0, 0))) for edge in limits]
        if distances:
            first = round(min(distances))-60
            if first >= 800:
                for depth, toe in product((4000, 3400, 4600, 3000, 5100), (1500, 1200)):
                    width = round((area-first*toe)/(depth-toe))
                    if width > first and depth-toe >= 1800 and 1800 <= width <= 6500:
                        yield Polygon([at(0, 0), at(first, 0), at(first, toe),
                                       at(width, toe), at(width, depth), at(0, depth)]), at, toe, depth
        for width in dict.fromkeys(map(round, widths)):
            depth = round(area/width)
            if width >= 1800 and 2400 <= depth <= 6500:
                yield Polygon([at(*v) for v in rect(0, 0, width, depth)]), at, 0, depth


def _lounge(q, lounge, old, floor):
    """Move the seating group together into the former kitchen if displaced."""
    objects = [o for o in q["objects"] if o["cell"] == lounge and o["kind"] in ("sofa", "table")]
    if not objects or all(floor.covers(Polygon(o["polygon"])) for o in objects):
        return
    shapes = [Polygon(o["polygon"]) for o in objects]
    x, y, r, t = _bounds_int(union_all(shapes))
    a, b, u, v = _bounds_int(old)
    for swap in (False, True):
        w, h = (t-y, r-x) if swap else (r-x, t-y)
        for i, j in ((a+50, (v+b-h)//2), (u-w-50, (v+b-h)//2),
                     ((a+u-w)//2, v-h-50), ((a+u-w)//2, b+50)):
            if not floor.covers(box(i, j, i+w, j+h)):
                continue

            def move(path):
                return [(i+py-y, j+px-x) if swap else (i+px-x, j+py-y) for px, py in path]

            for o in objects:
                o["polygon"] = move(o["polygon"])
            layer = q["geometry"]["fixtures"]
            for idx, path in enumerate(layer):
                if any(s.covers(LineString(path)) for s in shapes):
                    layer[idx] = move(path)
            return
    raise ValueError("No location for displaced furniture")


def _fit_counter(plan, n, at, toe, depth):
    """Place a line of cabinets, sink and hob with an 800 mm working apron."""
    start = max(50, toe)
    end = min(depth-50, start+3400)
    if end-start < 2200:
        raise ValueError("Counter run")
    worktop = [at(*p) for p in outline(0, start, 600, end)]
    approach = [at(*p) for p in rect(600, start, 1400, end)]
    plan["objects"].append(dict(cell=n, kind="counter", polygon=worktop[:-1], approach=approach))
    g = plan["geometry"]["fixtures"]
    g.extend([worktop, [at(*p) for p in outline(110, start+150, 480, start+800)]])
    for dx, dy in product((165, 415), (210, 455)):
        g.append([at(*p) for p in ellipse(dx, end-dy, 80, 80)])


def _window_rooms(plan, ids, shapes):
    """Retag fixed windows only when their full length still serves one open room."""
    for op in plan["openings"]:
        if op["kind"] != "window" or op["a"] not in ids:
            continue
        gap = box(*op["box"])
        owners = [n for n, shape in shapes.items() if shape.boundary.intersection(gap).length >= op["clear"]]
        if len(owners) != 1:
            raise ValueError("Window straddles both rooms")
        op["a"] = owners[0]


def relocate(plan, side, locks, shell):
    """Redistribute just two adjacent open uses in the surveyed footprint."""
    ids = _roles(plan)
    k, l = ids.get("kitchen"), ids.get("living")
    if not k or not l or {k, l} & locks or plan.get("footprint") or plan.get("courtyard"):
        return
    old, living = (Polygon(next(c["polygon"] for c in plan["cells"] if c["number"] == n))
                   for n in (k, l))
    day = old.union(living)
    if day.geom_type != "Polygon" or day.interiors:
        return
    direction = _entry_side(plan) if side == "entry" else side
    if not direction:
        return
    seen = set()
    for shape, at, toe, depth in _shapes(plan, day, old, direction):
        try:
            if (not day.covers(shape) or abs(shape.area-old.area) > 5000 or shape.wkb in seen
                    or shape.intersection(old).area > old.area*.8):
                continue
            seen.add(shape.wkb)
            rem = day.difference(shape)
            outlines = {k: shape, l: rem}
            q = deepcopy(plan)
            for cell in q["cells"]:
                if cell["number"] in outlines:
                    cell["polygon"] = _polygon(outlines[cell["number"]])
            _window_rooms(q, (k, l), outlines)
            _remove(q, [o for o in q["objects"]
                        if (o["cell"] == k and o["kind"] in ("counter", "fridge"))
                        or (o["cell"] == l and o["kind"] in ("dining_table", "dining_chair"))])
            _lounge(q, l, old, rem)
            _fit_counter(q, k, at, toe, depth)
            # The dining search must see the new open boundaries, not the
            # original circulation. Test once before offering a window option.
            _refresh(q, {k, l})
            if q.get("furnishing"):
                from furnishing import dining_valid, refit, wall_fridge
                refit(q)
                if (any(o["kind"] == "fridge" for o in plan["objects"])
                        and not any(o["kind"] == "fridge" for o in q["objects"])):
                    kitchen = next(cell for cell in q["cells"] if cell["number"] == k)
                    if not wall_fridge(q, kitchen):
                        continue
                if not dining_valid(q):
                    continue
            if at_destination(q, side):
                lit = any(o["kind"] == "window" and o["a"] == k for o in q["openings"])
                if not shell and not lit:
                    # The facade can change only when explicitly unlocked. Keep
                    # all existing apertures and offer a new aligned bay first.
                    glazed = next(windows(q, k, direction=direction), None)
                    if glazed is not None:
                        bright, event = glazed
                        yield bright, ("relocate", side, True, event)
                yield q, ("relocate", side, lit, None)
        except (ValueError, GEOSException):
            continue
