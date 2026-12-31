"""Approved rectangular R+1/R+2 studies only, in whole model millimetres.

P28 compares three deterministic proposals from the same unaltered brief.
P30 applies a bounded set of absolute offsets to a fresh server proposal.
The geometry, move handles, placement limits and measures never come from the UI.
"""
from copy import deepcopy
from itertools import combinations
from math import ceil, floor

from shapely import LineString, Polygon, box
from shapely.errors import GEOSException

from architecture_engine import checked_requirements, digest
from direct_edit import _partition
import levels
import site_review
from levels_brief import Invalid, read
from levels_layout import FLIGHT, MIN_WIDTHS
from plan_changes import _refresh
from revision_geometry import _bounds, _interfaces, _move_symbols, _reframe, _slide_fittings, _translate
from studio_plan import outline, rect

_MAX = 1000
_EXCEPTIONS = (ValueError, StopIteration, KeyError, TypeError, IndexError, ArithmeticError, GEOSException)


def _rooms(p):
    return {c["number"]: c for c in p["cells"]}


def _doors(p):
    return [op for op in p["openings"] if op["kind"] == "door" and op["b"]]


def _mid(op):
    return (op["box"][0]+op["box"][2])/2


def _approach(p):
    """Door separation in the hallway direction, not actual walking distance."""
    if p["level"]["index"]:
        stair = p["level"]["stairs"]
        return stair["box"][2] - stair["flight_width_mm"]/2, None
    entry = next(c["number"] for c in p["cells"] if c["role"] == "entry")
    return _mid(next(o for o in _doors(p) if o["a"] == entry)), entry


def _opposed(first, other, shift=0):
    """Width of direct normal overlap across the hall, excluding 50 mm jambs."""
    x, y, r, _ = first["box"]
    a, v, b, _ = other["box"]
    return max(0, min(r+shift, b)-max(x+shift, a)-100) if v != y else 0


def metrics(floors):
    if not floors:
        return None
    rooms = [c for p in floors for c in p["cells"] if c["role"] != "stairs"]
    hall = sum(c["area_mm2"] for c in rooms if c["role"] == "corridor")
    useful = sum(c["area_mm2"] for c in rooms)
    distances, overlap = [], 0
    for p in floors:
        origin, skip = _approach(p)
        distances.extend(abs(origin-_mid(op)) for op in _doors(p) if op["a"] != skip)
        overlap += sum(_opposed(first, other) for first, other in combinations(_doors(p), 2))
    errors = [abs(c["area_mm2"] / (c["requested"]*1e6)-1)
              for c in rooms if not c.get("automatic")]
    return dict(**site_review.furniture(floors), corridor_m2=round(hall/1e6, 2), corridor_pct=round(100*hall/useful, 2),
                useful_m2=round(useful/1e6, 2), rooms_m2=round((useful-hall)/1e6, 2),
                landing_mm=floors[0]["level"]["landing_depth_mm"],
                max_error_pct=round(100*max(errors, default=0), 2),
                mean_path_m=round(sum(distances)/max(1, len(distances))/1000, 3), opposed_mm=overlap)


def _extent_limits(c, span, tolerance=5):
    """Bounds of signed *growth* for a rectangle, leaving requested areas fixed."""
    if c.get("automatic"):
        return -_MAX, _MAX
    target = round(c["requested"]*1e6)
    return (ceil((target*(100-tolerance) - c["area_mm2"]*100)/(100*span)),
            floor((target*(100+tolerance) - c["area_mm2"]*100)/(100*span)))


def _hall_edge(p):
    hall = _rooms(p)[p["level"]["landing_cell"]]
    left, low, right, high = _bounds(Polygon(hall["polygon"]))
    # The stair edge is fixed. The opposite wall can translate on every storey together.
    above = p["level"]["stairs"]["box"][1] == high
    side = 1 if above else -1
    lip = low if above else high
    end = lip-side*round(p["envelope"]["partition"]*1000)
    return hall, side, lip, end, left, right


def _affected(p, edge):
    for c in p["cells"]:
        if c["role"] in ("stairs", "corridor"):
            continue
        shape = Polygon(c["polygon"])
        x, y, r, u = _bounds(shape)
        if edge in (y, u):
            if not shape.equals(shape.envelope):
                raise ValueError("Non-rectangular room at shared wall")
            yield c, (x, y, r, u)


def _hall_limits(floors, tolerance=5):
    # Positive growth increases room depths and reduces the corridor.
    minimum, maximum = -_MAX, _MAX
    for p in floors:
        hall, side, _, edge, l, r = _hall_edge(p)
        depth = p["level"]["landing_depth_mm"]
        lo, hi = _extent_limits(hall, r-l, tolerance)
        minimum, maximum = max(minimum, depth-1800, -hi), min(maximum, depth-FLIGHT, -lo)
        for c, (x, y, right, top) in _affected(p, edge):
            lo, hi = _extent_limits(c, right-x, tolerance)
            minimum = max(minimum, lo, 2650-(top-y))
            maximum = min(maximum, hi, 6800-(top-y))
    return (minimum, maximum) if side == 1 else (-maximum, -minimum)


def _opening_limits(p, op, room):
    """Keep the same support segment and a jamb margin on both sides."""
    x, y, r, u = op["box"]
    # Find the actual supporting segment, including in an L-shaped bathroom.
    at = next(v for v in (y, u) if room.boundary.covers(LineString([(x, v), (r, v)])))
    bounds = next(sorted((round(a[0]), round(b[0]))) for a, b in
                  zip(room.exterior.coords, list(room.exterior.coords)[1:])
                  if a[1] == b[1] == at and min(a[0], b[0]) <= x and max(a[0], b[0]) >= r)
    margin = 100 if op["kind"] == "window" else 50
    lo, hi = max(-_MAX, bounds[0]+margin-x), min(_MAX, bounds[1]-margin-r)
    if op["swing"]:
        l, bottom, right, top = _bounds(Polygon(op["swing"]))
        for obj in p["objects"]:
            if obj["cell"] != op["a"]:
                continue
            left, low, end, high = _bounds(Polygon(obj["polygon"]))
            if bottom < high and top > low:
                # A continuous range on the current side of the furniture.
                if left >= right:
                    hi = min(hi, left-right)
                elif end <= l:
                    lo = max(lo, end-l)
                else:
                    return 0, 0
    return lo, hi


def _wall_limits(p, cells, pair, length):
    lo, hi = -_MAX, _MAX
    for i, n in enumerate(pair):
        c = cells[n]
        left, _, right, _ = _bounds(Polygon(c["polygon"]))
        minimum = max(MIN_WIDTHS[c["role"]], p["door"]+220)
        low, high = _extent_limits(c, length)
        low = max(low, minimum-(right-left))
        for op in p["openings"]:
            if op["a"] == n and op["kind"] != "open":
                gap = 100 if op["kind"] == "window" else 50
                # A positive move grows the room on the west side of this partition.
                low = max(low, gap-(op["box"][0]-left if i else right-op["box"][2]))
        lo, hi = max(lo, -high if i else low), min(hi, -low if i else high)
    return lo, hi


def handles(plan, lang="fr", *, floors=None):
    """Coordinates and incremental limits on the visible proposal. Origin SW.

    Bounds are a first filter for a single move. Every combination still passes
    a fresh geometric review before it is accepted or offered for download.
    """
    if plan.get("extended") != "levels" or not plan.get("level"):
        return []
    p, fr = plan, lang == "fr"
    cells = _rooms(p)
    out = []

    def add(key, kind, label, x, y, limits, axis="x"):
        lo, hi = limits
        if lo <= 0 <= hi and lo < hi:
            out.append(dict(id=key, kind=kind, label=label, x_mm=round(x), y_mm=round(y),
                            min_mm=lo, max_mm=hi, axis=axis))
    lock = {n for n, c in cells.items() if c["role"] == "stairs"}
    for n in sorted(cells.keys()-lock):
        for _, (x, y, r, u), axis, length, pair in _interfaces(p, cells, n, lock):
            a, b = pair
            if axis or a != n:
                continue
            label = ("Cloison" if fr else "Partition")+f" · {cells[a]['name']} / {cells[b]['name']}"
            add(f"p{a}-{b}", "partition", label, (x+r)/2, (y+u)/2,
                _wall_limits(p, cells, pair, length))
    if not p["level"]["index"]:
        _, _, lip, edge, l, r = _hall_edge(p)
        add("hall", "partition", "Cloison du dégagement · tous les niveaux" if fr else
            "Hall partition · all floors", (l+r)/2, (lip+edge)/2, _hall_limits(floors or [p]), "y")
    for pos, op in enumerate(p["openings"], 1):
        kind = op["kind"]
        x, y, r, u = op["box"]
        if kind not in ("door", "window") or op["sliding"] or r-x <= u-y:
            continue
        c = cells[op["a"]]
        name = "Fenêtre" if fr else "Window"
        if kind == "door":
            name = ("Porte" if fr else "Door") if op["b"] else ("Porte extérieure" if fr else "Exterior door")
        limits = _opening_limits(p, op, Polygon(c["polygon"]))
        add(kind[0]+str(pos), kind, f"{name} · {c['name']}", (x+r)/2, (y+u)/2, limits)
    return out


def _shift_hall(p, offset):
    """Move the entire opposite partition including its doors. Never scale symbols."""
    hall, side, lip, edge, _, _ = _hall_edge(p)
    depth = p["level"]["landing_depth_mm"] - side*offset
    if not FLIGHT <= depth <= 1800:
        raise ValueError("Invalid landing depth")
    changes = {}
    for c, original in _affected(p, edge):
        modified = list(original)
        modified[3 if side == 1 else 1] += offset
        if not 2650 <= modified[3]-modified[1] <= 6800:
            raise ValueError("Unsupported room depth")
        changes[c["number"]] = original, modified
        c["polygon"] = [(x, y+offset if y == edge else y) for x, y in c["polygon"]]
        c["area_mm2"] = round(Polygon(c["polygon"]).area)
    _slide_fittings(p, changes, 1)
    hall["polygon"] = [(x, y+offset if y == lip else y) for x, y in hall["polygon"]]
    new_area = round(Polygon(hall["polygon"]).area)
    if hall.get("automatic"):
        hall["requested"] = round(new_area/1e6, 2)
        p["requested_area"] = round(p["requested_area"] + (new_area-hall["area_mm2"])/1e6, 6)
    p["level"]["landing_depth_mm"] = depth
    g = p["geometry"]
    for i, path in enumerate(g["partitions"]):
        g["partitions"][i] = [(x, y+offset if y in (lip, edge) else y) for x, y in path]
    for op in _doors(p):
        if op["a"] in changes:
            footprint = box(*op["box"]).union(Polygon(op["swing"])).envelope
            _move_symbols(g["doors"], footprint, 1, offset)
            op["swing"] = _translate(op["swing"], 1, offset)
            op["box"] = [v+offset if i % 2 else v for i, v in enumerate(op["box"])]


def _redraw(p):
    # _refresh rebuilds room dimensions, not the stair-specific callouts.
    stairs = p["level"]["stairs"]["cell"]
    i = next(i for i, c in enumerate(p["cells"]) if c["number"] == stairs)
    start = 2 + sum(op["kind"] != "open" for op in p["openings"]) + 2*i
    old = p["dimensions"]
    _refresh(p, set(_rooms(p))-{stairs})
    p["dimensions"][start:start+2] = old[start:start+2]
    p["dimensions"].extend(old[-3:])
    p["indoor_area"] = p["area"]
    p["usable_area"] = round(sum(c["area_mm2"] for c in p["cells"] if c["number"] != stairs)/1e6, 2)


def _fit_storage(p):
    """Re-cut the built-in shelf between its two walls, retaining the 40 mm end gaps."""
    cells = _rooms(p)
    paths = p["geometry"]["fixtures"]
    for obj in p["objects"]:
        room = cells[obj["cell"]]
        if room["role"] != "storage" or obj["kind"] != "storage":
            continue
        west, _, east, _ = _bounds(Polygon(room["polygon"]))
        shape = Polygon(obj["polygon"])
        x, y, r, u = _bounds(shape)
        if (x, r) == (west+40, east-40):
            continue
        matches = [i for i, path in enumerate(paths)
                   if len(path) == 5 and Polygon(path).equals(shape)]
        if len(matches) != 1 or east-west < MIN_WIDTHS["storage"]:
            raise ValueError("Unidentified shelf")
        obj["polygon"] = rect(west+40, y, east-40, u)
        paths[matches[0]] = outline(west+40, y, east-40, u)


def _supports(p):
    """Detect stacked edits that jointly exhaust a window pier or door return."""
    cells = _rooms(p)
    for op in p["openings"]:
        if op["kind"] == "open":
            continue
        room = Polygon(cells[op["a"]]["polygon"])
        x, y, r, u = op["box"]
        end = 50 if op["kind"] == "door" else 100
        if not any(room.boundary.covers(LineString([(x-end, v), (r+end, v)])) for v in (y, u)):
            raise Invalid("LEVEL_SUPPORT", p["level"]["label"],
                          "Retour de cloison ou appui trop court après cumul des déplacements.",
                          "Combined shifts leave inadequate door or window margins.",
                          "Éloigner l’ouverture de la cloison.", "Move the opening away from the partition.")


def _validate(floors, rules, lang, changed):
    for i in sorted(changed):
        p = floors[i]
        _fit_storage(p)
        _supports(p)
        _redraw(p)
        errors, checks = checked_requirements(p, rules[i], lang)
        for err in errors:
            if err["severity"] == "critical":
                msg = err["message"]
                tip = err["suggestion"]
                raise Invalid(err["id"], p["level"]["label"]+" · "+err["location"], msg, msg, tip, tip)
        p.update(requirements=checks, issues=errors)
        p.pop("id", None)
        p["id"] = digest(p)[:16]
    if not levels._vertical(floors):
        raise Invalid("LEVEL_ALIGNMENT", "Plan",
                      "L’alignement des paliers, de la cage ou des pièces d’eau n’est plus assuré.",
                      "Landings, stairs or wet rooms no longer align.",
                      "Réduire le déplacement.", "Reduce the shift.")


def _direct(floors, moves, rules, lang):
    """One pass on a private stack. Empty or failed moves produce no partial plan."""
    def invalid():
        return Invalid("LEVEL_MOVES", "Plan", "Déplacement inconnu, répété ou hors limites.",
                       "Unknown, duplicate or out-of-range shift.",
                       "Reprendre les repères de la variante et réduire le déplacement.",
                       "Review handles on this variant and reduce the shift.")
    if not isinstance(moves, (list, tuple)) or not 1 <= len(moves) <= 12:
        raise invalid()
    shifts = {}
    for m in moves:
        if (not isinstance(m, dict) or set(m) != {"index", "id", "offset_mm"}
                or type(m["index"]) is not int or not 0 <= m["index"] < len(floors)
                or type(m["offset_mm"]) is not int or not 0 < abs(m["offset_mm"]) <= _MAX
                or not isinstance(m["id"], str) or not 1 <= len(m["id"]) <= 24):
            raise invalid()
        key = m["index"], m["id"]
        if key in shifts:
            raise invalid()
        shifts[key] = m["offset_mm"]
    known = {(index, h["id"]): h for index in {i for i, _ in shifts}
             for h in handles(floors[index], lang, floors=floors)}
    for key, step in shifts.items():
        # A previous shift can free more room for another. Do not apply a
        # single-handle margin to a combined revision: check its final state.
        if key not in known or (len(shifts) == 1 and not known[key]["min_mm"] <= step <= known[key]["max_mm"]):
            raise invalid()
    updated = deepcopy(floors)
    changed = {i for i, _ in shifts}
    common = shifts.pop((0, "hall"), 0)
    if common:
        changed = set(range(len(floors)))
        for p in updated:
            _shift_hall(p, common)
    revised = set()
    for (i, ref), delta in sorted(shifts.items()):
        p = updated[i]
        if ref[0] == "p":
            a, b = map(int, ref[1:].split("-"))
            _partition(p, _rooms(p), a, b, delta, {p["level"]["stairs"]["cell"]})
            revised.update(((i, a), (i, b)))
        else:
            _reframe(p, p["openings"][int(ref[1:])-1], 0, delta)
    for i, n in revised:
        p = updated[i]
        c = _rooms(p)[n]
        west, _, east, _ = _bounds(Polygon(c["polygon"]))
        if east-west < max(MIN_WIDTHS[c["role"]], p["door"]+220):
            raise invalid()
    _validate(updated, rules, lang, changed)
    return updated


def _guide_doors(p):
    """Shorten offsets, then limit facing widths without a net travel increase."""
    origin, skip = _approach(p)
    rooms = _rooms(p)
    doors = _doors(p)
    original = [_mid(o) for o in doors]
    saved = 0
    for op in doors:
        if op["a"] == skip or rooms[op["a"]]["role"] in ("bath", "wc", "storage"):
            continue
        minimum, maximum = _opening_limits(p, op, Polygon(rooms[op["a"]]["polygon"]))
        sign = 1 if origin > _mid(op) else -1
        limit = min(800, maximum if sign > 0 else -minimum, floor(abs(origin-_mid(op))))
        for size in range(limit//50*50, 0, -50):
            delta = sign*size
            if any(_opposed(op, o, delta) > _opposed(op, o) for o in doors):
                continue
            _reframe(p, op, 0, delta)
            saved += size
            break
    # Only reduce an existing overlap. Do not trade it for a new one with
    # the next door or consume the entire improvement in door separations.
    for op in doors:
        before = [_opposed(op, other) for other in doors]
        if not any(before) or op["a"] == skip:
            continue
        low, high = _opening_limits(p, op, Polygon(rooms[op["a"]]["polygon"]))
        choices = []
        for delta in range(-800, 801, 50):
            extra = abs(_mid(op)+delta-origin)-abs(_mid(op)-origin)
            if not low <= delta <= high or extra >= saved:
                continue
            after = [_opposed(op, other, delta) for other in doors]
            if sum(after) < sum(before) and all(a <= b for a, b in zip(after, before)):
                choices.append((sum(after), extra, delta))
        if choices:
            _, extra, delta = min(choices)
            _reframe(p, op, 0, delta)
            saved -= extra
    return sum(_mid(o) != x for o, x in zip(doors, original))


def _fit_beds(floors, rules, lang):
    trial = deepcopy(floors)
    try:
        for p in trial:
            site_review.centre_beds(p)
        changed = {i for i,p in enumerate(trial) if p != floors[i]}
        if changed:
            _validate(trial, rules, lang, changed)
            return trial
    except _EXCEPTIONS:
        pass  # Keep the validated layout if the furniture trial fails.
    return floors


def _balanced(floors, rules, lang):
    # First retain the floor programme within ±2% where possible. If there is
    # already a larger deviation, do not widen it to save more circulation.
    _, side, *_ = _hall_edge(floors[0])
    low, high = _hall_limits(floors, tolerance=2)
    maximum = max(0, high if side > 0 else -low)
    if low > high:
        maximum = 0
    best = maximum//10*10
    for grow, improve in dict.fromkeys(((best, True), (best, False), (0, True))):
        if not grow and not improve:
            continue
        plans = deepcopy(floors)
        try:
            if grow:
                for p in plans:
                    _shift_hall(p, side*grow)
            moved = sum(_guide_doors(p) for p in plans) if improve else 0
            if not grow and not moved:
                continue
            changed = {i for i, p in enumerate(plans) if p != floors[i]}
            _validate(plans, rules, lang, changed)
            if metrics(plans)["max_error_pct"] <= max(2, metrics(floors)["max_error_pct"]):
                return _fit_beds(plans, rules, lang), moved
        except _EXCEPTIONS:
            continue
    return _fit_beds(floors, rules, lang), 0


def _scope(text, lang):
    _, _, _, schedules, rules = read(text, lang)
    return levels._scoped(schedules, rules)


def generate(text, lang="fr", *, compact=False, optimize=False, moves=()):
    if optimize and compact:
        raise ValueError("Choose only one layout mode")
    result = levels.generate(text, lang, compact=compact)
    if not result["feasible"] or (not optimize and moves in ((), [])):
        return result
    floors = result["floors"]
    rules = _scope(text, lang)
    if optimize:
        floors, moved = _balanced(floors, rules, lang)
        result["checks"].append(
            f"Recherche équilibrée sur le dégagement par pas de 10 mm. Portes repositionnées pour limiter "
            f"les trajets et les vis-à-vis directs : {moved}." if lang == "fr" else
            f"Hall optimisation in 10 mm steps. Doors moved to reduce access offsets and facing widths: {moved}.")
    if moves != () and moves != []:
        try:
            floors = _direct(floors, moves, rules, lang)
        except _EXCEPTIONS as exc:
            if not isinstance(exc, Invalid):
                exc = Invalid("LEVEL_MOVE_SUPPORT", "Plan", "Paroi ou équipement incompatible.",
                              "Incompatible wall or fixture.", "Réduire le déplacement.", "Reduce the shift.")
            return dict(feasible=False, floors=[], checks=[], issues=[exc.issue(lang)], attempts=result["attempts"])
        result["checks"].append(
            f"{len(moves)} déplacement(s) appliqué(s) sur la proposition." if lang == "fr"
            else f"{len(moves)} shift(s) applied to the proposal.")
    m = metrics(floors)
    width, hall, share = m["landing_mm"], m["corridor_m2"], m["corridor_pct"]
    result["checks"][0] = (
        f"Palier de {width} mm. Dégagements hors escalier sur {len(floors)} niveaux, {hall:.2f} m² "
        f"({share:.1f} % de la surface utile)." if lang == "fr" else
        f"Landing {width} mm. Hallways excluding stairs across {len(floors)} levels, {hall:.2f} m² "
        f"({share:.1f}% of usable area).")
    result.update(floors=floors, issues=[item for p in floors for item in p["issues"]], usable_area=m["useful_m2"])
    return result


def options(text, lang="fr"):
    original = levels.generate(text, lang)
    compact = levels.generate(text, lang, compact=True)
    balanced = _balanced(original["floors"], _scope(text, lang), lang)[0] if original["feasible"] else []
    return dict(standard=metrics(original["floors"]), compact=metrics(compact["floors"]),
                balanced=metrics(balanced))
