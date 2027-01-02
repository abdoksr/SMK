"""Common-core search and measured drawings for rectangular stacked floors.

Lengths are integer millimetres. One stair bay, a continuous landing/corridor
and a vertical wet strip are shared by every storey. Transverse room divisions
are free and must not be taken for structural supports.
"""
from itertools import product

from shapely import box

from extended_bands import _equip
from extended_geometry import Drawing
from levels_brief import label
from studio_plan import ellipse, outline, rect

FLIGHT = 1000
RAIL = 100
BAY = 2*FLIGHT + RAIL
LANDING = 1000
MIN_WIDTHS = dict(storage=1050, entry=1200, wc=1070, bath=1620, bedroom=2570,
                  kitchen=1850, living=2650, office=2280)
WET = {"bath", "wc"}


def assignments(rows):
    """Enumerate at most 2^11 arrangements per floor, never a Cartesian product of floors."""
    lower = [r for role in ("living", "kitchen") for r in rows if r["role"] == role]
    upper = [r for r in rows if r["role"] == "entry"]
    wet = [r for role in ("wc", "bath") for r in rows if r["role"] == role]
    free = [r for r in rows if r["role"] in ("bedroom", "office", "storage")]
    # Unmeasured changes to a stair or passage are never permitted.
    for sides in product((0, 1), repeat=len(free)):
        south = lower+[row for flag, row in zip(sides, free) if not flag]
        north = upper+[row for flag, row in zip(sides, free) if flag]+wet
        if south:
            yield south, north


def _band(rows, width, depth, t, door):
    # A compact WC can nest in the wet strip beside a bathroom. The two
    # branch partitions consume a measured L, not a full-width division.
    pair = len(rows) >= 2 and [r["role"] for r in rows[-2:]] == ["wc", "bath"] and rows[-2]["target"] < 3100000
    if pair:
        wc, bath = rows[-2:]
        cw = max(1100, door+220)
        cd = round(wc["target"]/cw)
        if cd < max(1680, door+810) or depth-cd-t < 920 or "wc" in bath["name"].lower():
            return
        target = wc["target"] + bath["target"] + t*(cw+cd+t)
        rows = rows[:-2]+[dict(bath, target=target)]
    joins = [0 if a["role"] == "living" and b["role"] == "kitchen"
             and not (a.get("closed") or b.get("closed")) else t
             for a, b in zip(rows, rows[1:])] + [0]
    available = width - sum(joins)
    target = sum(r["target"] for r in rows)
    ratio = available*depth/target
    if not .95 <= ratio <= 1.05:
        return
    used, left = 0, 0
    span, cost = [], 0
    for row, gap in zip(rows, joins):
        used += row["target"]
        w = round(used*available/target)-left
        if w < max(MIN_WIDTHS[row["role"]], door+220) or abs(w*depth/row["target"]-1) > .05:
            return
        if pair and row is rows[-1]:
            wet = w*depth - t*(cw+cd+t) - cw*cd
            if w-cw-t < door+220 or abs(wet/bath["target"]-1) > .05:
                return
            span.append((wc["number"], cw, t, cd))
            span.append((bath["number"], w-cw-t, 0, 0))
        else:
            span.append((row["number"], w, gap, 0))
        left += w
        cost += abs(w*depth/row["target"]-1) + .002*abs(w/depth-1)
    return cost, span


def options(rows, size, nd, ch, combinations):
    w, h, a, t, door = size
    iw = w-2*a
    sd = h-2*a-2*t-ch-nd
    if not 2650 <= sd <= 6800:
        return []
    for row in rows:
        actual = {"stairs": BAY*(nd+t), "corridor": iw*ch}.get(row["role"])
        if actual and abs(actual/row["target"]-1) > .05:
            return []
    layouts = []
    for low, high in combinations:
        a1 = _band(low, iw, sd, t, door)
        if a1:
            a2 = _band(high, iw-BAY-t, nd, t, door)
            if a2:
                layouts.append((a1[0]+a2[0], a1[1], a2[1]))
    return sorted(layouts)[:5]


def candidates(floors, size, height, *, compact=False, prefer_hall=False):
    """Bounded search over common stair runs and corridor clearances."""
    rows = [list(assignments(group)) for group in floors]
    per_flight = round(height/340)
    common = []
    for g, landing in product((280, 270, 290, 300), (LANDING, LANDING+100)):
        nd = landing+(per_flight-1)*g
        for ch in range(1000, 1801, 50):
            by_floor = []
            for group, placements in zip(floors, rows):
                layouts = options(group, size, nd, ch, placements)
                if not layouts:
                    break
                by_floor.append(layouts)
            if len(by_floor) == len(floors):
                penalty = sum(ls[0][0] for ls in by_floor) + abs(g-280)/1000 + abs(ch-1100)/10000 + (landing-LANDING)/5000
                common.append((penalty, nd, ch, g, per_flight, by_floor))
    if prefer_hall:
        return sorted(common, key=lambda x: (max(0,1200-x[2]), x[0]))[:6]
    if compact:
        # Only vary the common landing within the same validated search.
        # Explicit areas, stair widths, overlap and door access still apply.
        common.sort(key=lambda option: (option[2], option[0]))
        return common[:6]
    return sorted(common)[:6]


def _circulation(rows, role, name, area):
    for c in rows:
        if c["role"] == role:
            return c["number"]
    i = len(rows)+1
    rows.append(dict(number=i, name=name, role=role, group="circulation", master=False,
                     requested=round(area/1e6, 2), target=area, automatic=True))
    return i


def _stairs(d, i, lip, g, per_flight, floor_height, up, down):
    """Draw both flights and midlanding. The near lip faces the floor's landing."""
    x, y = d.a, lip
    r, top = x+BAY, d.h-d.a
    end = lip+d.t+(per_flight-1)*g
    landing = top-end
    d.room(i, box(x, y, r, top))
    # Keep the graphic separate from the measured guardrail obstacles. All
    # strokes are in model mm and undergo the same reflections as the bay.
    rails = d.g["stair_rails"] = []
    treads = d.g["stair_treads"] = []

    def guard(l, b, right, u):
        d.objects.append(dict(cell=i, kind="guardrail", polygon=rect(l, b, right, u)))
        rails.append(outline(l, b, right, u))

    mid = x+FLIGHT
    guard(mid, y, mid+RAIL, end)
    if not up:
        guard(x, y, mid, y+60)
    if not down:
        guard(mid+RAIL, y, r, y+60)
    # The offset from the lip continues the corridor across the partition.
    base = y+d.t
    for l in (x, mid+RAIL):
        for j in range(per_flight):
            axis = base+j*g
            treads.append([(l, axis), (l+FLIGHT, axis)])
    # An unbroken line goes upward on the ground and intermediate floors.
    # On the roofmost floor it traces the actual descending flight.
    start, finish = x+FLIGHT//2, r-FLIGHT//2
    if not up:
        start, finish = finish, start
    # A solid start dot and arrowhead sit inside the first and last goings.
    # Reserve the back of the landing for the name, area and room number.
    turn = end + min(landing//2, max(330, landing-700))
    center = base+g//2
    radius, half = g//3, 3*g//8
    tip, shoulder = center-half, center+half
    d.g["stair_route"] = [
        [(start, center), (start, turn), (finish, turn), (finish, shoulder)],
        ellipse(start, center, radius, radius),
        [(finish, tip), (finish-half, shoulder), (finish+half, shoulder), (finish, tip)],
    ]
    return dict(cell=i, box=[x, y, r, top], landing_mm=landing, rise_mm=round(floor_height/(2*per_flight), 3),
                going_mm=g, risers=2*per_flight, flight_width_mm=FLIGHT, floor_height_mm=floor_height,
                up=up, down=down, run_mm=end-base, rail_mm=RAIL, opening=down)


def label_stair(d, stair):
    """Centre the room tag in the clear space behind the walking line."""
    left, _, right, back = stair["box"]
    turn = d.g["stair_route"][0][1][1]
    d.cells[stair["cell"]]["label"] = ((left+right)//2, (turn+back)//2)


def draw(schedule, env, size, spec, choice, index, total, floor_height, lang):
    _, nd, ch, g, n, _ = spec
    _, low, high = choice
    w, h, a, t, door = size
    fr = lang == "fr"
    upper = h-a-nd
    lip, lower = upper-t, upper-2*t-ch
    rows = [row.copy() for row in schedule]
    hall = _circulation(rows, "corridor", "Dégagement" if fr else "Corridor", (w-2*a)*ch)
    stair_name = (("Trémie" if fr else "Stairwell") if index else ("Escalier" if fr else "Stairs"))
    stair = _circulation(rows, "stairs", stair_name, BAY*(nd+t))
    d = Drawing(rows, env, size, "levels")
    d.room(hall, box(a, lower+t, w-a, lip))
    d.wall(a, lower, w-a, lower+t)
    d.wall(a+BAY, lip, w-a, upper)
    d.wall(a+BAY, upper, a+BAY+t, h-a)
    stairs = _stairs(d, stair, lip, g, n, floor_height, index < total-1, index > 0)
    for north, sector in enumerate((low, high)):
        left = a+BAY+t if north else a
        y, u = (upper, h-a) if north else (a, lower)
        return_area = None
        for i, width, gap, short in sector:
            right = left + width
            row = d.cells[i]
            role = row["role"]
            top = y+short if short else u
            area = box(left, y, right, top)
            equip_left = left
            if return_area is not None:
                area = area.union(return_area)
                equip_left = round(return_area.bounds[0])
                return_area = None
            d.room(i, area)
            if short:
                d.wall(left, top, right, top+t)
                d.wall(right, y, right+t, top+t)
                return_area = box(left, top+t, right+t, u)
            elif gap:
                d.wall(right, y, right+gap, u)
            if role == "entry":
                d.hinged(i, 0, left+100, u, -1)
            d.hinged(i, hall, left+min(140, (width-door-100)//2),
                     lip if north else lower, 1 if north else -1)
            if role not in ("entry", "storage", "wc", "bath"):
                span = min(2600 if role == "living" else 1450, width-260)
                start = left+(width-span)//2
                z = u if north else 0
                d.window(i, [start, z, start+span, z+a])
            if short:
                d.item(i, "toilet", right-550, top-670, 390, 670)
                d.item(i, "basin", left, top-500, 295, 390)
            else:
                _equip(d, role, i, equip_left, right, y, u, north)
            if role == "bath" and "wc" in row["name"].lower():
                if width < 1730:
                    raise ValueError("Combined bathroom needs more width")
                d.item(i, "toilet", right-410, u-1700, 410, 670)
            left = right+gap

    plan = d.finish()
    x, _, right, top = stairs["box"]
    landing = stairs["landing_mm"]
    # In the interactive view the two width dimensions used to obscure
    # the ends of the route. Stack them on the clear approach, before
    # mirroring, with both witnesses still taken at the stair threshold.
    for idx, (vertical, lo, hi, axis, _) in enumerate(plan["dimensions"]):
        if not vertical and (lo, hi) == (x, right) and lip <= axis <= top:
            plan["dimensions"][idx] = (0, x, right, lip-520, lip)
    plan["dimensions"].extend([(0, x, x+FLIGHT, lip-230, lip),
                               (1, top-landing, top, right-235, right),
                               (1, lip+t, top-landing, x+185, x)])
    label_stair(d, stairs)
    plan["level"] = dict(index=index, label=label(index, lang), elevation_mm=index*floor_height,
                         stairs=stairs, landing_depth_mm=ch, landing_cell=hall)
    plan["engine_version"] = "2.10"
    plan["usable_area"] = round(sum(c["area_mm2"] for c in plan["cells"] if c["number"] != stair)/1e6, 2)
    return plan
