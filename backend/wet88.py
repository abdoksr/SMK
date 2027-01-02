"""Fit the studio's wet-room preferences to an existing rectangular level study.

The assembly is in millimetres. An actual partition behind the pan, a line
of sight from the open threshold and a usable floor area are separate tests.
The stack-level service check still runs after all floors and doors are fitted.
"""
from shapely import LineString, Polygon, box, union_all

from audit_openings import tags
from studio_plan import rect
import studio_symbols


def _rooms(plan):
    openings = list(zip(tags(plan), plan["openings"]))
    for cell in plan["cells"]:
        if cell["role"] not in ("bath", "wc"):
            continue
        n = cell["number"]
        items = [o for o in plan["objects"] if o["cell"] == n]
        doors = [(tag, op) for tag, op in openings if op["kind"] == "door" and n in (op["a"], op["b"])]
        if len(doors) == 1:
            yield cell, items, *doors[0]


def _edge(p, side):
    x, y, r, t = p.bounds
    return LineString({"E": ((r, y), (r, t)), "W": ((x, y), (x, t)),
                       "N": ((x, t), (r, t)), "S": ((x, y), (r, y))}[side])


def _support(geometry):
    return union_all([Polygon(w) for k in ("walls", "partitions") for w in geometry[k]])


def _entry(room, door):
    contact = room.boundary.intersection(box(*door["box"]))
    if contact.geom_type != "LineString" or contact.is_empty:
        return None, None
    x, y, r, t = room.bounds
    p = contact.centroid
    if p.y == y or p.y == t:
        return p, "N" if p.y == y else "S"
    return None, None


def _back(room, walls, pan):
    x, y, r, t = pan.bounds
    for side in ("WE" if r-x > t-y else "NS"):
        edge = _edge(pan, side)
        if room.boundary.covers(edge) and walls.covers(edge):
            return side


def _free_depth(room, pan, back, others):
    """Distance to the first obstacle in the band of the pan, not a turning circle."""
    x, y, r, t = pan.bounds
    a, b, u, v = room.bounds
    strip = box(*{"E": (a, y, x, t), "W": (r, y, u, t),
                  "N": (x, b, r, y), "S": (x, t, r, v)}[back])
    free = max(strip.bounds[2]-strip.bounds[0], 0) if back in "EW" else strip.bounds[3]-strip.bounds[1]
    for obj in [strip.difference(room), *others]:
        obstruction = strip.intersection(obj)
        if not obstruction.is_empty:
            free = min(free, pan.distance(obstruction))
    return round(free)


def _read(room, walls, pieces, door):
    eye, rear = _entry(room, door)
    pan, bowl, tray = (pieces.get(k) for k in ("toilet", "basin", "shower"))
    back = _back(room, walls, pan) if pan is not None else None
    active = [p for p in (pan, tray) if p is not None]
    visible = first = False
    if eye is not None and bowl is not None:
        sight = LineString((eye, bowl.centroid))
        # Door at 90 degrees. Its sweep is checked separately.
        swing = door.get("swing")
        leaf = [LineString((swing[0], swing[-1]))] if swing else []
        visible = room.covers(sight) and all(sight.disjoint(x) for x in active+leaf)
        first = visible and all(eye.distance(bowl.centroid) < eye.distance(x.centroid) for x in active)
    dims = far = full = None
    if tray is not None:
        x, y, r, t = tray.bounds
        dims = [round(r-x), round(t-y)]
        far = bool(rear and room.boundary.covers(_edge(tray, rear)) and walls.covers(_edge(tray, rear)))
        full = far and all(room.boundary.covers(_edge(tray, s)) for s in "EW")
    front = _free_depth(room, pan, back, [p for p in pieces.values() if p is not pan]) if back else None
    lateral = back in ("E", "W") if pan is not None else None
    ok = first and (pan is None or (lateral and front >= 800)) and (
        tray is None or (far and dims[0] >= 1200 and dims[1] >= 900))
    return dict(wc_back=back, wc_lateral=lateral, wc_front_mm=front, basin_visible=visible,
                basin_first=first, shower_mm=dims, shower_rear=far, shower_full=full, ok=ok)


def assess(plan):
    """Read the actual shapes, also on an unmodified or reflected reference study."""
    from bath_sheet74 import measured_gap
    walls = _support(plan["geometry"])
    rows = []
    for c, objects, tag, door in _rooms(plan):
        room = Polygon(c["polygon"])
        pieces = {o["kind"]: Polygon(o["polygon"]) for o in objects}
        gap = measured_gap(room, objects, [door])
        rows.append(dict(cell=c["number"], role=c["role"], door_tag=tag,
                         gap_mm=round(gap[1]-gap[0]) if gap else None, **_read(room, walls, pieces, door)))
    return rows


def _trials(room, door, kinds):
    """Lay out in local coordinates measured from the threshold to the back."""
    eye, rear = _entry(room, door)
    if eye is None:
        return
    x, y, r, t = map(round, room.bounds)
    width, depth = r-x, t-y

    def place(a, b, w, d):
        bottom = y+b if rear == "N" else t-b-d
        return box(x+a, bottom, x+a+w, bottom+d)

    if not room.equals(room.envelope):
        # The return of a split bathroom holds the basin. Keep the adjoining
        # WC's partition and the extraction route untouched.
        if kinds == {"basin", "shower"}:
            section = room.intersection(LineString([(x, eye.y), (r, eye.y)]))
            a, _, b, _ = section.bounds
            if b-a >= 1100 and width >= 1200:
                yield dict(basin=place(round(b-x)-300, door["clear"]+320, 300, 550),
                           shower=place(width-1200, depth-900, 1200, 900))
        return
    if "shower" in kinds:
        options = [min(width, 2400), 1200] if width >= 1200 else []
    else:
        options = [0]
    for span in dict.fromkeys(options):
        # Keep the washstand just beyond the leaf. The WC is offset toward
        # the shower. The inner end of the pan faces a free central strip.
        start = door["clear"]+50
        for east in (eye.x <= (x+r)/2, eye.x > (x+r)/2):
            basin = place(0 if east else width-430, start, 430, 550)
            parts = dict(basin=basin)
            if span:
                parts["shower"] = place(width-span if east else 0, depth-900, span, 900)
            if "toilet" in kinds:
                if width < 1900:
                    continue
                center = min(start+490, depth-(900 if span else 0)-1005)
                if center < start+275:
                    continue
                parts["toilet"] = place(width-670 if east else 0, center-205, 670, 410)
            yield parts


def _symbols(plan):
    """Regenerate the sanitary layer so the legacy DXF also follows the new backs."""
    paths = []

    def stroke(points, *args, **kwargs):
        paths.append([(round(x), round(y)) for x, y in points])

    wet = [o for o in plan["objects"] if o["kind"] in studio_symbols.WET]
    studio_symbols.draw(dict(cells=plan["cells"], objects=wet), stroke, None)
    plan["geometry"]["sanitary"] = paths


def apply(plan):
    """Apply one complete feasible group at a time. Leave cramped groups intact."""
    if plan.get("extended") != "levels":
        return
    walls = _support(plan["geometry"])
    for c, objects, _, door in _rooms(plan):
        room = Polygon(c["polygon"])
        kinds = {o["kind"] for o in objects}
        if len(kinds) != len(objects) or not kinds <= studio_symbols.WET or "basin" not in kinds:
            continue
        swings = [Polygon(op["swing"]) for op in plan["openings"] if op.get("swing")]
        blocked = union_all(swings + [Polygon(o["polygon"]) for o in plan["objects"] if o["cell"] != c["number"]])
        for parts in _trials(room, door, kinds):
            if parts.keys() != kinds:
                continue
            group = union_all(list(parts.values()))
            if not room.covers(group) or group.area != sum(p.area for p in parts.values()) or blocked.intersection(group).area:
                continue
            if not _read(room, walls, parts, door)["ok"]:
                # fittings90.apply then scores both hinge positions and
                # updates the plan and all door symbols in the same pass.
                if not door.get("swing") or door.get("folding") or door.get("sliding"):
                    continue
                x, _, r, _ = door["box"]
                swing = [(x+r-a, b) for a,b in door["swing"]]
                if (not room.covers(Polygon(swing)) or Polygon(swing).intersection(group).area
                        or not _read(room, walls, parts, dict(door, swing=swing))["ok"]):
                    continue
            for obj in objects:
                obj["polygon"] = rect(*map(round, parts[obj["kind"]].bounds))
            _symbols(plan)
            break
