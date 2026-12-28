"""Check logical apartment components against the strokes sent to both renderers.

Work in integer model coordinates, independently of the display scale. Ignore
path order, drawing direction and the start vertex of a closed outline.
"""
from collections import Counter

from shapely import Polygon

from wc_clearance import COMPACT, STANDARD


def _key(path):
    points = tuple(map(tuple, path))
    if len(points) > 1 and points[0] == points[-1]:
        ring = points[:-1]
        # Only small outlines are matched. Rotate to a common starting vertex.
        i = ring.index(min(ring))
        ring = ring[i:] + ring[:i]
        return (True, min(ring, ring[:1]+ring[:0:-1]))
    return (False, min(points, points[::-1]))


def _door(op, rooms, paths, keys):
    if op.get("folding"):
        system = COMPACT if op.get("compact_fold") else STANDARD
        _, strokes = system.layout(op["box"], Polygon(rooms[op["a"]]["polygon"]))
        return all(_key(s) in keys for s in strokes)
    x, y, r, t = op["box"]
    local = [p for p in paths if all(x <= u <= r and y <= v <= t for u, v in p)]
    axis = int(t-y > r-x)
    lo, hi = op["box"][axis::2]
    ends = [(min(q[axis] for q in p), max(q[axis] for q in p)) for p in local
            if len(p) == 5 and p[0] == p[-1]]
    if not (any(a == lo for a, b in ends) and any(b == hi for a, b in ends)):
        return False
    if op.get("sliding"):
        # A sliding panel and its travel marker are contained by the aperture.
        return len(local) >= 4 and any(b-a == op["clear"] for a, b in ends)
    # Hinged door: jambs alone do not show the leaf or its direction.
    swing = op["swing"]
    if len(swing) < 3 or _key(swing[1:]) not in keys:
        return False
    hinge, tip = tuple(swing[0]), tuple(swing[-1])
    return any(len(p) == 5 and p[0] == p[-1] and hinge in p and tip in p for p in paths)


def _window(bounds, paths):
    x, y, r, t = bounds
    axis = int(t-y > r-x)
    span = max(t-y, r-x)
    lines = [p for p in paths if len(p) == 2 and all(x <= u <= r and y <= v <= t for u, v in p)]
    # Three glazing strokes, two edges and a central mullion, including edits.
    return len(lines) >= 6 and sum(abs(b[axis]-a[axis]) == span for a, b in lines) >= 3


def verify_symbols(plan, lang="fr"):
    """Return critical issues for missing, misplaced or incomplete apartment symbols."""
    # Studios, courtyards and multi-level layouts have their own symbol sets.
    rooms = {c["number"]: c for c in plan["cells"]}
    if not any(c["role"] == "corridor" for c in rooms.values()) or plan.get("level") or plan.get("courtyard"):
        return []
    g = plan["geometry"]
    fr = lang == "fr"
    issues = []

    def mismatch(location, **ref):
        issues.append(dict(id="SYMBOL_MISMATCH", severity="critical", location=location,
                           message=("Le tracé ne correspond pas au composant." if fr else
                                    "The drawing does not match the component."),
                           suggestion=("Régénérer le symbole avant validation." if fr else
                                       "Regenerate the symbol before review."), **ref))

    outlines = {k: Counter(_key(p) for p in g.get(k, ()) if p and p[0] == p[-1])
                for k in ("sanitary", "fixtures", "stair_rails")}
    for i, obj in enumerate(plan["objects"], 1):
        layer = "sanitary" if obj["kind"] in ("toilet", "shower", "basin") else "fixtures"
        if obj["kind"] == "guardrail" and "stair_rails" in g:
            layer = "stair_rails"
        points = obj["polygon"]
        key = _key(points if points[0] == points[-1] else points+points[:1])
        if not outlines[layer][key]:
            mismatch(f'{rooms[obj["cell"]]["name"]} · {obj["kind"]} {i}', object_index=i)
        else:
            outlines[layer][key] -= 1
    doors = [tuple(map(tuple, p)) for p in g.get("doors", ())]
    keys = {_key(p) for p in doors}
    for i, op in enumerate(plan["openings"], 1):
        if ((op["kind"] == "door" and not _door(op, rooms, doors, keys))
                or (op["kind"] == "window" and not _window(op["box"], g.get("windows", ())))):
            mismatch(("Ouverture" if fr else "Opening") + f" {i}", opening_index=i)
    return issues
