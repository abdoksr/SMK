"""Dining groups for millimetre sketches. No search may change the room boundaries.

Allow 600 mm of table length per guest, two rows of 430 mm chairs, 45 mm
between tabletop and seats. Prefer an extra 600 mm of pull-back, retaining the
studio's 450 mm minimum and an 800 mm aisle at each end. These are furniture
assumptions for an early study, not an accessibility certificate.
"""

from dataclasses import dataclass
from itertools import product

from shapely import LineString, Point, Polygon, box, prepare, union_all

from comfort import _reach
from plan_quality import EPS, PASSAGE
from studio_plan import outline

GROUP = ("dining_table", "dining_chair")
PULL = 450
ROW_EDGE = 850  # 375 + 45 + 430


@dataclass(frozen=True)
class Table:
    count: int
    x: int
    y: int
    rotated: bool

    @property
    def half(self):
        return 600 * self.count // 4

    def point(self, u, v):
        return (self.x + v, self.y + u) if self.rotated else (self.x + u, self.y + v)

    def outline(self, a, b, r, t):
        return [self.point(u, v) for u, v in outline(a, b, r, t)]

    def pieces(self):
        yield "dining_table", self.outline(-self.half, -375, self.half, 375), None
        for mid in range(300 - self.half, self.half, 600):
            for side in (-1, 1):
                shape = self.outline(mid - 215, side * 420, mid + 215, side * ROW_EDGE)
                back = [self.point(u, side * 795) for u in (mid - 215, mid + 215)]
                yield "dining_chair", shape, back

    def zone(self, aisle=PASSAGE, pull=PULL):
        a, b = self.half + aisle, ROW_EDGE + pull
        return box(*self.point(-a, -b), *self.point(a, b))

    def reachable(self, plan, floors, obstacles):
        # Test the whole occupied rectangle, including the gaps between chairs.
        routes = _reach(plan, floors, obstacles.union(self.zone(0, 0)))
        if routes.is_empty or not all(
            routes.intersects(f.buffer(-PASSAGE / 2 + EPS)) for f in floors.values()
        ):
            return False
        return self.connected(routes)

    def connected(self, routes):
        # Both reserved side strips serve the two rows. At least one must
        # connect to the actual 800 mm route from the entrance.
        return any(
            routes.distance(Point(self.point(sign * (self.half + PASSAGE // 2), 0))) <= EPS
            for sign in (-1, 1)
        )


def _elements(plan):
    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    sweeps = [Polygon(o["swing"]) for o in plan["openings"] if o.get("swing")]
    return floors, sweeps


def dining_valid(plan):
    """Re-measure the drawn seats, their clearance and route, also after editing."""
    seats = plan.get("dining_seats")
    living = next((c["number"] for c in plan["cells"] if c["role"] == "living"), None)
    group = [o for o in plan["objects"] if o["kind"] in GROUP]
    plates = [o for o in group if o["kind"] == "dining_table"]
    if (
        seats not in (4, 6)
        or not living
        or len(plates) != 1
        or len(group) != seats + 1
        or any(o["cell"] != living for o in group)
    ):
        return False
    x, y, r, t = Polygon(plates[0]["polygon"]).bounds
    table = Table(seats, (x + r) / 2, (y + t) / 2, t - y > r - x)
    # Compare actual rectangles, independent of vertex order, reflection and serialization.
    drawn = {(o["kind"], Polygon(o["polygon"]).normalize().wkb) for o in group}
    if drawn != {(kind, Polygon(path).normalize().wkb) for kind, path, _ in table.pieces()}:
        return False
    floors, sweeps = _elements(plan)
    objects = union_all([Polygon(o["polygon"]) for o in plan["objects"] if o["kind"] not in GROUP])
    zone = table.zone()
    return (
        floors[living].covers(zone)
        and objects.intersection(zone).area <= EPS
        and not any(s.intersection(zone).area > EPS for s in sweeps)
        and table.reachable(plan, floors, objects)
    )


def _axes(low, high, margin, points):
    values = [(low + high) // 2, low + margin, high - margin]
    values.extend(coord + delta for coord in points for delta in (margin, -margin))
    return list(dict.fromkeys(round(v) for v in values if low + margin <= v <= high - margin))


def _lounge_positions(room, couch, coffee):
    """Move the coffee table closer first. Only then try the pair on another wall."""
    x, y, r, t = couch.bounds
    a, b, u, v = coffee.bounds
    vertical = t - y >= r - x
    if vertical:
        dx = r + 300 - a if a >= r else x - 300 - u
        if a >= r or u <= x:
            yield couch, box(a + dx, b, u + dx, v)
    elif b >= t or v <= y:
        dy = t + 300 - b if b >= t else y - 300 - v
        yield couch, box(a, b + dy, u, v + dy)
    length, depth = max(t - y, r - x), min(t - y, r - x)
    long, short = max(u - a, v - b), min(u - a, v - b)
    # Whole millimetres, same two pieces. Leave 10 mm behind the sofa and 300 mm to the coffee table.
    left, bottom, right, top = room.bounds
    for swap in (False, True):
        w, h = (length, depth) if swap else (depth, length)
        xs = (left + 10, right - w - 10, (left + right - w) // 2)
        ys = (bottom + 10, top - h - 10, (bottom + top - h) // 2)
        for origin_x, origin_y in product(xs[: 3 if swap else 2], ys[: 2 if swap else 3]):
            i, j = round(origin_x), round(origin_y)
            seat = box(i, j, i + w, j + h)
            if swap:
                ca = i + round((w - long) / 2)
                cb = j + h + 300 if origin_y == ys[0] else j - 300 - short
                side = box(ca, cb, ca + long, cb + short)
            else:
                cb = j + round((h - long) / 2)
                ca = i + w + 300 if origin_x == xs[0] else i - 300 - short
                side = box(ca, cb, ca + short, cb + long)
            yield seat, side


def _install_lounge(plan, living, sofa, coffee):
    """Replace footprints and all related CAD strokes as one operation."""
    old = [o for o in plan["objects"] if o["cell"] == living and o["kind"] in ("sofa", "table")]
    shapes = [Polygon(o["polygon"]) for o in old]
    fixtures = plan["geometry"]["fixtures"]
    fixtures[:] = [path for path in fixtures if not any(s.covers(LineString(path)) for s in shapes)]
    for item in old:
        shape = sofa if item["kind"] == "sofa" else coffee
        path = outline(*map(round, shape.bounds))
        item["polygon"] = path[:-1]
        fixtures.append(path)
    x, y, r, t = map(round, sofa.bounds)
    if t - y >= r - x:
        back, face = (x + 170, r) if coffee.centroid.x > sofa.centroid.x else (r - 170, x)
        fixtures.extend([[(back, y), (back, t)], [(back, (y + t) // 2), (face, (y + t) // 2)]])
    else:
        back, face = (y + 170, t) if coffee.centroid.y > sofa.centroid.y else (t - 170, y)
        fixtures.extend([[(x, back), (r, back)], [((x + r) // 2, back), ((x + r) // 2, face)]])


def fit(plan, living, *, move_lounge):
    """Search a finite set of wall and obstacle contacts, commit only a verified fit."""
    count = plan["dining_seats"]
    if count not in (4, 6):
        return False
    floors, sweeps = _elements(plan)
    room = floors[living]
    lounge = [o for o in plan["objects"] if o["cell"] == living and o["kind"] in ("sofa", "table")]
    fixed = union_all([Polygon(o["polygon"]) for o in plan["objects"] if o not in lounge])
    available = room.difference(union_all([fixed, *sweeps]))
    if available.area < (count * 300 + 2 * PASSAGE) * 2 * (ROW_EDGE + PULL):
        return False
    prepare(available)
    initial = tuple(Polygon(o["polygon"]) for o in sorted(lounge, key=lambda o: o["kind"]))
    positions = [initial]
    if move_lounge and sorted(o["kind"] for o in lounge) == ["sofa", "table"]:
        positions.extend(_lounge_positions(room, *initial))
    x, y, r, t = room.bounds
    vertices = list(room.exterior.coords)
    # Limit expensive passage tests even on an awkward, highly notched plan.
    # Prefer a full 600 mm pull-back even if the sofa needs repositioning.
    # Set aside a separate route-check budget for the 450 mm pass.
    for pull in (600, PULL):
        budget = 20
        for idx, pair in enumerate(positions):
            solids = union_all(list(pair))
            if idx and not available.covers(solids.envelope):
                continue
            free = available.difference(solids)
            prepare(free)
            obstacles = fixed.union(solids)
            points = [pt for s in pair for pt in s.exterior.coords] + vertices
            reachable_floor = None
            if budget <= 0:
                break
            for rotate in (False, True):
                width, height = count * 150 + PASSAGE, ROW_EDGE + pull
                if rotate:
                    width, height = height, width
                for cx, cy in product(
                    _axes(x, r, width, (p[0] for p in points)), _axes(y, t, height, (p[1] for p in points))
                ):
                    table = Table(count, cx, cy, rotate)
                    if not free.covers(table.zone(pull=pull)):
                        continue
                    # A sofa can split a notched room. Adding more furniture will
                    # never reconnect it. Prune inaccessible ends before spending
                    # the search budget on the final route with occupied seats.
                    if reachable_floor is None:
                        reachable_floor = _reach(plan, floors, obstacles)
                    if not table.connected(reachable_floor):
                        continue
                    if budget <= 0:
                        break
                    budget -= 1
                    if not table.reachable(plan, floors, obstacles):
                        continue
                    if idx:
                        _install_lounge(plan, living, *pair)
                    for kind, path, back in table.pieces():
                        plan["objects"].append(dict(kind=kind, cell=living, polygon=path[:-1]))
                        plan["geometry"]["fixtures"].append(path)
                        if back:
                            plan["geometry"]["fixtures"].append(back)
                    return True
    return False
