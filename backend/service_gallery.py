"""Full transverse hall and a service frontage opposite screened bedrooms.

The two-band certificate does not apply here. The hall has walls on *both*
sides. The kitchen spans the depth of the hall plus the service rooms.
Each room's usable polygon excludes real privacy/screens and upstands,
but includes the floor under fitted furniture. There is no residual space.
"""

from itertools import permutations
import re

from shapely import box

from extended_geometry import Drawing
from studio_plan import folded, outline
from wc_clearance import PAN_DEPTH, minimum_depth

# Fixed design modules in mm. Never derived from an area surplus.
TRAY = 850
CABINET = 600
DRESSING = 1500


def _return(room, aisle):
    """Return (coefficient, constant) of screen length as a function of width."""
    role = room["role"]
    if role == "bedroom":
        return 1, -aisle  # leave a clear path around the dressing screen
    if role == "bath":
        return 0, TRAY  # shower cheek
    if role in ("entry", "kitchen"):
        return 0, CABINET  # end of the cupboard or refrigerator
    return 0, 0


def _span(room, depth, t, aisle):
    k, b = _return(room, aisle)
    slope = depth - k * t
    minimum = {
        "entry": 2400,
        "kitchen": 3000,
        "bath": 1950,
        "wc": 975,
        "bedroom": 1900 + aisle,
        "living": 4100,
        "corridor": 800,
    }
    target = room["target"]
    low = max(minimum[room["role"]], (95 * target + 100 * b * t + 100 * slope - 1) // (100 * slope))
    high = (105 * target + 100 * b * t) // (100 * slope)
    return low, high


def _fit(rooms, span, depth, t, aisle):
    """Exact interval sum for parallel bays. Balance errors within feasible widths."""
    available = span - (len(rooms) - 1) * t
    widths = [_span(r, depth, t, aisle) for r in rooms]
    low, high = map(sum, zip(*widths))
    if not low <= available <= high or any(a > b for a, b in widths):
        return None
    left, extent, result = available - low, high - low, {}
    for room, (lo, hi) in zip(rooms, widths):
        add = round(left * (hi - lo) / extent) if extent else 0
        result[room["number"]] = lo + add
        left -= add
        extent -= hi - lo
    return result


def _dimensions(south, north, kitchen, hall, size):
    W, H, a, t, clear = size
    w, h = W - 2 * a, H - 2 * a
    aisle = max(950, clear + 100)
    # Project the area intervals of the entire sleeping frontage onto depth.
    # Net south area = available * sd - sum(screen lengths)*t.
    usable = w - t * (len(south) - 1)
    if usable <= 0:
        return
    target = sum(r["target"] for r in south)
    low = max(DRESSING + t + 2500, 95 * target // (100 * usable))
    high = min(h - 2 * t - 800 - 1950, 105 * target // (100 * usable) + t)
    choices = []
    for sd in range(low, high + 1):
        lower = _fit(south, w, sd, t, aisle)
        if lower is None:
            continue
        kh = h - sd - t
        kmin, kmax = _span(kitchen, kh, t, aisle)
        if kmax < kmin:
            continue
        # The upper width/height pair maximises the room left for the hall
        # and wet rooms at tight budgets. Also try more balanced envelopes.
        for kw in dict.fromkeys((kmax, (kmin + kmax) // 2, kmin)):
            cw = w - kw - t
            if cw <= 0:
                continue
            cmin, cmax = _span(hall, cw, 0, aisle)
            if cmin > cmax:
                continue
            for ch in dict.fromkeys((cmax, (cmin + cmax) // 2, cmin)):
                nd = kh - ch - t
                if nd < max(1950, minimum_depth(clear, t), clear + 1050):
                    continue
                upper = _fit(north, cw, nd, t, aisle)
                if not upper:
                    continue
                widths = lower | upper | {kitchen["number"]: kw, hall["number"]: cw}
                errors = []
                for rows, depth in ((south, sd), (north, nd), ([kitchen], kh), ([hall], ch)):
                    for room in rows:
                        k, b = _return(room, aisle)
                        width = widths[room["number"]]
                        errors.append(abs((width * depth - (k * width + b) * t) / room["target"] - 1))
                choices.append(((max(errors), sum(errors), abs(ch - 1000)), (widths, sd, ch, aisle)))
    if choices:
        yield min(choices, key=lambda c: c[0])[1]


class _Apartment(Drawing):
    """Use the apartment leaf symbol (solid panel rather than a single line)."""

    def hinged(self, *args, **kwargs):
        super().hinged(*args, **kwargs)
        hinge, end = self.g["doors"][-2]
        x, y = hinge
        r, u = end
        if x == r:
            self.g["doors"][-2] = outline(x - 36, min(y, u), x, max(y, u))
        else:
            self.g["doors"][-2] = outline(min(x, r), y - 36, max(x, r), y)

    def pocket(self, i, j, start, end, axis, *, left=False):
        """A partition pocket, never a projecting track in the clear aisle.

        Keep the parking panel and 50 mm of return within the shared wall.
        Reflect the actual arrow as well as checking the opposite return.
        """
        if end - start < 2 * self.door + 275:
            raise ValueError("Insufficient sliding return")
        offset = end - self.door - 225 if left else start + 125
        self.sliding(i, j, offset, axis, self.t, self.door)
        if left:
            mid = offset + 50 + self.door // 2
            self.g["doors"][-1] = [(2 * mid - x, y) for x, y in self.g["doors"][-1]]
        self.ops[-1]["pocket"] = "left" if left else "right"

    def bay(self, room, x, y, right, top, screen=None):
        floor = box(x, y, right, top)
        if screen:
            self.wall(*screen)
            floor = floor.difference(box(*screen))
        self.room(room["number"], floor)


def _drawing(rows, env, size, south, north, kitchen, hall, dims, access):
    W, H, a, t, door = size
    widths, sd, ch, aisle = dims
    R, N, D = W - a, H - a, a + sd
    U, K = D + t + ch + t, a + widths[kitchen["number"]]
    d = _Apartment(rows, env, size, None)
    d.plan.pop("extended")
    d.plan["distribution"] = "service_gallery"
    h, k = hall["number"], kitchen["number"]
    d.cells[k]["closed"] = True
    d.wall(a, D, R, D + t)
    d.wall(K, D + t, K + t, N)
    d.wall(K + t, U - t, R, U)
    d.bay(hall, K + t, D + t, R, U - t)
    d.bay(kitchen, a, D + t, K, N, (a + CABINET, N - CABINET, a + CABINET + t, N))
    from furnishing import _draw_fridge

    _draw_fridge(d.plan, k, box(a, N - CABINET, a + CABINET, N), lambda x, y: (x, y), a, N, -1)
    d.item(k, "counter", a + CABINET + t, N - CABINET, K - CABINET - t - a, CABINET)
    d.window(k, [a + CABINET + t + 50, N, K - 850, H])
    living = south[0]["number"]
    if access != "entry":
        d.pocket(k, living, a, K, D)
    if access in ("entry", "both"):
        d.hinged(k, north[0]["number"], U + 80, K, -1, vertical=True)

    x = a
    for room in south:
        n = room["number"]
        right = x + widths[n]
        if n == living:
            d.bay(room, x, a, right, D)
            d.item(n, "sofa", x + 120, a + 500, 750, 1820)
            d.item(n, "table", x + 1330, a + 990, 620, 820)
            mid = (right + x) // 2
            d.window(n, [mid - 1400, 0, mid + 1400, a])
            # No leaf crosses the dining area or the bedroom doors.
            d.pocket(living, h, K + t, right, D)
        else:
            d.bay(room, x, a, right, D, (x + aisle, D - DRESSING - t, right, D - DRESSING))
            d.hinged(n, h, x + (aisle - door - 100) // 2, D, -1)
            d.window(n, [x + 400, 0, x + 1900, a])
            d.item(n, "bed", right - 1900, a + 475, 1900, 1400)
            d.item(n, "wardrobe", right - 1450, D - 565, 1450, 565)
        if right < R:
            d.wall(right, a, right + t, D)
        x = right + t
    x = K + t
    for index, room in enumerate(north):
        n, role = room["number"], room["role"]
        right = x + widths[n]
        if role == "entry":
            d.bay(room, x, U, right, N, (right - 1100 - t, N - CABINET, right - 1100, N))
            d.item(n, "wardrobe", right - 1100, N - 565, 1100, 565)
            d.hinged(n, 0, x + 100, N, -1)
            d.pocket(n, h, x, right, U - t, left=True)
        elif role == "bath":
            d.bay(room, x, U, right, N, (right - TRAY - t, N - TRAY, right - TRAY, N))
            d.item(n, "shower", right - TRAY, N - TRAY, TRAY, TRAY)
            d.item(n, "basin", x + 205, N - 430, 550, 430)
            d.window(n, [x + 100, N, min(x + 700, right - TRAY - 300), H])
            if access == "bath" and index and north[index - 1]["role"] == "entry":
                d.hinged(n, north[index - 1]["number"], U + 25, x - t, 1, vertical=True)
            else:
                d.pocket(n, h, x, right, U - t)
        else:
            d.bay(room, x, U, right, N)
            centre = (x + right) // 2
            d.item(n, "toilet", centre - 195, N - PAN_DEPTH, 390, PAN_DEPTH)
            d.hinged(n, h, centre - door // 2 - 50, U - t, 1)
            d.window(n, [centre - 175, N, centre + 175, H])
        if right < R:
            d.wall(right, U, right + t, N)
        x = right + t
    return d


def _options(rows, env, size):
    """Only an enclosed kitchen is supported. No change to explicit open briefs."""
    if any(
        r["role"] not in {"entry", "living", "bedroom", "bath", "wc", "kitchen", "corridor"}
        or r.get("toilet")
        for r in rows
    ):
        return
    kitchen = next(r for r in rows if r["role"] == "kitchen")
    if kitchen.get("open_kitchen") or re.search(r"\b(?:ouverte|open)\b", folded(kitchen["name"])):
        return
    hall = next(r for r in rows if r["role"] == "corridor")
    south = sorted(
        (r for r in rows if r["role"] in ("living", "bedroom")),
        key=lambda r: (r["role"] != "living", -r["target"]),
    )
    north = [r for r in rows if r["role"] in ("entry", "bath", "wc")]
    for dims in _dimensions(south, north, kitchen, hall, size):
        for group in permutations(north):
            ways = ["living"]
            if group[0]["role"] == "entry":
                ways = ["entry", "both"]
            if any(a["role"] == "entry" and b["role"] == "bath" for a, b in zip(group, group[1:])):
                ways.append("bath")
            for access in ways:
                try:
                    yield _drawing(rows, env, size, south, group, kitchen, hall, dims, access)
                except ValueError:
                    continue


def candidates(rows, env, size, limit):
    """Choose allocations and access graphs before annotation and the full audit."""
    from plan_diversity import spread

    def shells():
        for drawing in _options(rows, env, size):
            yield dict(drawing.plan, drawing=drawing)

    for shell in spread(shells(), limit, apartment=True):
        try:
            yield shell["drawing"].finish()
        except ValueError:
            continue
