"""Generate and compare apartment distributions, independently of names and IDs.

All geometry stays in mm. Reflections here are virtual comparisons only. The
chosen floor plans retain their actual orientation, windows and access.
"""

from functools import cache
from itertools import combinations, islice

from shapely import Polygon, STRtree

import plan_circulation

# Ranking preference, never a validity condition.
SEPARATION = 0.10


def distributions(solutions, rows, size, limit):
    """Keep the solver's first proposals and explore other uses of the same bays.

    A permutation moves the complete private room (dimensions included), not
    its label. Only the north row always has its whole depth. A shortened WC
    on the opposite row must retain the open recess next to the living room.
    """
    w, h, wall, _, door = size
    iw, ih = w - 2 * wall, h - 2 * wall
    by_id = {r["number"]: r["role"] for r in rows}
    closed = any(r.get("closed") for r in rows)
    bases = list(islice(solutions, limit))

    # If the first depth choices only resize the same row of bedrooms,
    # include a second bounded sample before selecting full audit attempts.
    def pattern(sol):
        return tuple(tuple(by_id[n] for n, _, _ in sol[side]) for side in ("north", "south"))

    if bases and len({pattern(s) for s in bases}) == 1 and any(len(s["north"]) > 1 for s in bases):
        bases.extend(islice(solutions, limit))
    yield from bases
    tried = set()
    for sol in bases:
        north = sol["north"]
        tried.add(pattern(sol)[0])
        for i, j in combinations(range(len(north)), 2):
            other = north.copy()
            other[i], other[j] = other[j], other[i]
            key = tuple(by_id[n] for n, _, _ in other)
            if key in tried:
                continue
            if sol.get("axial") and sol["cw"] < iw - sol["ew"] - other[0][1] + door + 225:
                continue
            tried.add(key)
            yield dict(sol, north=other)
            break
    if closed:
        return
    for sol in bases:
        if sol.get("lateral") or "entry_depth" not in sol:
            continue
        # Open kitchen on four or five 600 mm modules, against the side wall or
        # adjoining the entrance. Reserve a usable alcove and the full
        # living depth. Keep the original entry, corridor and kitchen area
        # (integer rounding is rechecked with the other rooms).
        area = sol["day"] * sol["kw"]
        width = 4 * 600 if area <= 4 * 600 * (ih - 2500) else 5 * 600
        gap = sol["kw"] - width
        depth = round(area / width)
        if gap < max(door, 1200) or not 1600 <= depth <= ih - 2500:
            continue
        for shift in (0, gap):
            yield dict(sol, kw=width, day=depth, kitchen_x=shift, entry_x=sol["kw"])
        break


class Allocation:
    """Measure common useful area by function for the four rectangle symmetries."""

    def __init__(self, plan):
        width, height = (round(plan[k] * 1000) for k in ("width", "depth"))
        self.roles = [c["role"] for c in plan["cells"]]
        self.views = []
        for flip_x, flip_y in ((False, False), (True, False), (False, True), (True, True)):
            self.views.append(
                [
                    Polygon(
                        [(width - x if flip_x else x, height - y if flip_y else y) for x, y in c["polygon"]]
                    )
                    for c in plan["cells"]
                ]
            )
        self.total = sum(p.area for r, p in zip(self.roles, self.views[0]) if r != "patio")
        self.tree = STRtree(self.views[0])
        self.key = min(
            tuple(
                sorted(
                    (role, shape.normalize().simplify(0).normalize().wkb)
                    for role, shape in zip(self.roles, view)
                )
            )
            for view in self.views
        )

    def distance(self, other):
        # The rooms of an audited plan do not overlap. Summing pairwise
        # intersections for a role therefore measures its union exactly.
        best = 0
        for view in other.views:
            pairs = self.tree.query(view).T
            common = sum(
                self.views[0][j].intersection(view[i]).area
                for i, j in pairs
                if self.roles[j] == other.roles[i] != "patio"
            )
            best = max(common, best)
        total = max(self.total, other.total)
        return (total - best) / total


def spread(drawings, limit, *, apartment=False, alternate=None):
    """Choose a trio before furnishing. Preserve the bounded full-audit budget.

    Several door configurations can share one shell. Cache intersections
    by shell, while retaining distinct circulation choices until selection.
    """
    options, networks, shells, seen = [], [], {}, set()

    @cache
    def separation_of(a, b):
        return a.distance(b)

    def distance(i, j):
        return separation_of(options[i][1], options[j][1])

    @cache
    def bedroom_breadth(i):
        # For equal routes, prefer a wider bottleneck in the night wing.
        # A slender bedroom leaves little scope to move its shared wall.
        a = options[i][1]
        return min((min(r-x, t-y) for role, shape in zip(a.roles, a.views[0])
                    if role == "bedroom" for x, y, r, t in [shape.bounds]), default=0)

    chosen, best = [], (-1,)
    for batch in (drawings, alternate):
        if batch is None:
            continue
        start = len(options)
        for p in batch:
            coords = tuple((c["role"], tuple(map(tuple, c["polygon"]))) for c in p["cells"])
            if coords not in shells:
                shells[coords] = Allocation(p)
            a = shells[coords]
            graph = plan_circulation.links(p) if apartment else None
            key = a.key, graph
            if key in seen or a.total <= 0 or not all(shape.is_valid for shape in a.views[0]):
                continue
            seen.add(key)
            networks.append(graph)
            options.append((p, a))
        # Multiple doors in one footprint cannot replace a distinct distribution.
        for trio in combinations(range(len(options)), 3):
            if trio[-1] < start or len({options[i][1].key for i in trio}) != 3:
                continue
            graphs = [networks[i] for i in trio]
            if best[0] == 3 and len(set(graphs)) < best[2]:
                continue
            gaps = [distance(i, j) for i, j in combinations(trio, 2)]
            result = (*separation(gaps), *plan_circulation.contrast(graphs)) if apartment else (*separation(gaps), 1)
            if apartment:
                result += (min(map(bedroom_breadth, trio)),)
            if result > best:
                best = result
                chosen = list(trio)
                if best[0] == 3 and not apartment:
                    break
        if best[0] == 3 and best[2] == 3:
            break
    for i in chosen:
        yield options[i][0]
    # Reserve the remaining full audit slots for independent fallbacks.
    # A candidate can still fail a hard constraint (e.g. chair access).
    pool = []
    used = {options[i][1].key for i in chosen}
    for i, (_, allocation) in enumerate(options):
        if allocation.key not in used:
            pool.append(i)
            used.add(allocation.key)
    while pool and len(chosen) < limit:

        def novelty(i):
            return min([SEPARATION] + [distance(min(i, j), max(i, j)) for j in chosen])

        winner = max(pool, key=novelty)
        yield options[winner][0]
        pool.remove(winner)
        chosen.append(winner)


def separation(gaps):
    return sum(d >= SEPARATION for d in gaps), min(SEPARATION, min(gaps))


def select(plans, balanced, *, apartment=False):
    """Choose a set after audit, then preserve each mode's display order."""

    def quality(p):
        return p["score"] if balanced else p["metrics"]["area"]

    ordered = sorted(plans, key=lambda p: (len(p["issues"]), -quality(p)))
    unique = {}
    for plan in ordered:
        allocation = Allocation(plan)
        unique.setdefault(allocation.key, (plan, allocation))
    ordered = [p for p, _ in unique.values()]
    if len(ordered) <= 3:
        return ordered
    allocations = [a for _, a in unique.values()]
    gaps = {
        (i, j): allocations[i].distance(allocations[j]) for i, j in combinations(range(len(ordered)), 2)
    }

    networks = [plan_circulation.walkable(p) for p in ordered] if apartment else []

    from habitat_quality import preference
    # Never trade an accepted route, a hard constraint or P6/P7 diversity
    # for predicted comfort. Standard keeps its original area-based order.
    profiles = ([preference(p["comfort_study"]) for p in ordered]
                if balanced and all(p.get("comfort_study") for p in ordered) else [])

    def rank(trio):
        distances = [gaps[pair] for pair in combinations(trio, 2)]
        return (
            -sum(len(ordered[i]["issues"]) for i in trio),
            separation(distances),
            plan_circulation.contrast([networks[i] for i in trio]) if networks else (),
            tuple(map(sum, zip(*(profiles[i] for i in trio)))) if profiles else (),
            sum(quality(ordered[i]) for i in trio),
        )

    trio = max(combinations(range(len(ordered)), 3), key=rank)
    return [ordered[i] for i in trio]


def describe(plans, summaries, tr):
    """Show the closest comparison in the existing FR/EN review, not in saved drawings."""
    if len(plans) < 2:
        return
    drawings = [Allocation(p) for p in plans]
    nearest = [[] for _ in plans]
    for i, j in combinations(range(len(plans)), 2):
        gap = drawings[i].distance(drawings[j])
        nearest[i].append((gap, j + 1))
        nearest[j].append((gap, i + 1))
    for row, peers in zip(summaries, nearest):
        gap, index = min(peers)
        label = tr("Distribution proche. ", "Similar layout. ") if gap < SEPARATION else ""
        percent = f"{100 * gap:.2f}"
        message = tr(
            f"Écart de répartition avec la variante {index}, effet miroir exclu · "
            f"{percent.replace('.', ',')} % de surface utile.",
            f"Floor allocation differs from option {index} by {percent}% after aligning reflections.",
        )
        row["reasons"] = [*row["reasons"], label + message]
