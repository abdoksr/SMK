"""Direct apartment routes. Changing the location, symbol or type of an
opening between the same two uses never counts as a new route.
"""
from itertools import combinations

from shapely import Polygon, get_parts, union_all

from plan_quality import EPS, PASSAGE, _channel


def links(plan):
    """Unlabelled room uses prevent a bedroom renumbering from adding variety."""
    roles = {cell["number"]: cell["role"] for cell in plan["cells"]}
    return frozenset(
        tuple(sorted((roles[o["a"]], roles[o["b"]])))
        for o in plan["openings"]
        if o["kind"] in ("open", "door") and o["a"] and o["b"] and o["clear"] >= PASSAGE
    )


def walkable(plan, *, by_opening=False):
    """Direct links after furnishing. Test only the two rooms and the clear
    threshold. A detour through a third room cannot validate this link.
    The whole route from outside is audited separately in plan_quality.
    """
    roles = {c["number"]: c["role"] for c in plan["cells"]}
    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    solid = union_all([Polygon(o["polygon"]) for o in plan["objects"]])
    radius = PASSAGE/2 - EPS
    cores = {n: p.buffer(-radius) for n, p in floors.items()}
    verified = set()
    for index, op in enumerate(plan["openings"], 1):
        a, b = op["a"], op["b"]
        if not a or not b or op["kind"] not in ("door", "open") or op["clear"] < PASSAGE:
            continue
        edge = index if by_opening else tuple(sorted((roles[a], roles[b])))
        if edge in verified:
            continue
        region = floors[a].union(floors[b])
        x, y, r, t = op["box"]
        if x != r and y != t:
            region = region.union(_channel(op["box"], r-x > t-y, op["clear"], False))
        centres = region.difference(solid).buffer(-radius, quad_segs=64)
        if any(part.intersects(cores[a]) and part.intersects(cores[b]) for part in get_parts(centres)):
            verified.add(edge)
    return frozenset(verified)


def contrast(graphs):
    """Prefer genuinely different access, including where the private wing begins."""
    changed = {role for a, b in combinations(graphs, 2) for edge in a ^ b for role in edge}
    return len(set(graphs)), len(changed & {"bath", "office", "wc"})


def routes(solutions, rows, size):
    """Keep the solved shells, then offer other physically buildable doorways.

    The solver's north row runs from right to left. Only its last bay can
    receive a side door from the foyer. No access through another bedroom.
    """
    by_number = {r["number"]: r for r in rows}
    closed = any(r.get("closed") for r in rows)
    _, h, wall, part, door = size
    offered = set()
    for sol in solutions:
        yield sol
        if not sol.get("axial") and ("entry_depth" not in sol or sol.get("lateral")):
            continue
        adjacent = by_number[sol["north"][-1][0]]
        if adjacent["role"] in ("bath", "office") and not adjacent.get("toilet"):
            yield dict(sol, foyer_room=adjacent["number"])
        if not closed:
            continue
        yield dict(sol, kitchen_door="entry")
        yield dict(sol, kitchen_door="both")
        # A compact kitchen against the foyer frees up a north-facing
        # living alcove. Its extra return wall is deducted from the actual
        # residual living polygon and must pass the same area check.
        for width in (3000, 2400):
            shift = sol["kw"] - width
            depth = round(sol["day"] * sol["kw"] / width)
            if (width in offered or shift < 1200 + part or
                    not max(900, door)+door+250 <= depth <= min(h-2*wall-2500, sol["entry_depth"])):
                continue
            offered.add(width)
            yield dict(sol, kitchen_door="entry", kitchen_x=shift, entry_x=sol["kw"],
                       kw=width, day=depth)


def describe(plans, summaries, tr):
    """Describe the selected connections in the existing review panel only."""
    if len(plans) < 2 or not all(any(c["role"] == "corridor" for c in p["cells"]) for p in plans):
        return
    networks = [walkable(p) for p in plans]
    for i, (plan, network, row) in enumerate(zip(plans, networks, summaries, strict=True)):
        names = {c["role"]: c["name"] for c in plan["cells"]}

        def neighbours(role):
            return ", ".join(names[b if a == role else a] for a, b in sorted(network) if role in (a, b))

        unknown = tr("aucun accès direct vérifié", "no verified direct connection")
        entry = neighbours("entry") or unknown
        kitchen = neighbours("kitchen") or unknown
        living = neighbours("living") or unknown
        closed = any(c.get("closed") for c in plan["cells"] if c["role"] == "kitchen")
        kitchen_type = tr("Cuisine fermée", "Enclosed kitchen") if closed else tr("Cuisine ouverte", "Open kitchen")
        line = tr(f"Accès directs depuis l’entrée · {entry}. {kitchen_type} · {kitchen}. Séjour · {living}.",
                  f"Direct from entrance · {entry}. {kitchen_type} · {kitchen}. Living room · {living}.")
        peers = [str(j+1) for j, g in enumerate(networks) if j != i and g == network]
        if peers:
            line += tr(" Mêmes liaisons que la variante ", " Same connections as option ") + ", ".join(peers) + "."
        row["reasons"] = [*row["reasons"], line]
