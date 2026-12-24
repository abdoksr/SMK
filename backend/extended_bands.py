"""Area-balanced bands for modular offices, fit-outs and stepped floor plates.

Enumerate admissible service assignments and proportion the two runs by net
area. A north or south recess removes area from a room only for its actual overlap with
the recess. This permits rooms with returns without counting unbuilt areas.
"""
from itertools import islice, permutations, product

from shapely import LineString, Polygon, box

from comfort import bed_offset
from extended_geometry import Drawing
from wc_clearance import PAN_DEPTH


def _roles(rows, office):
    if office:
        required = {"corridor", "reception", "office", "wc"}
        allowed = required | {"meeting", "waiting", "storage"}
    else:
        required = {"corridor", "entry", "living", "kitchen", "bedroom", "bath"}
        allowed = required | {"wc", "office", "storage"}
    roles = [r["role"] for r in rows]
    return (5 <= len(rows) <= 12 and required <= set(roles) <= allowed
            and all(roles.count(s) == 1 for s in required - {"office", "bedroom"}))


def _placements(rows, office):
    south = [r for r in rows if r["role"] in ("living", "kitchen")]
    north = [r for r in rows if r["role"] in ("entry", "reception")]
    free = [r for r in rows if r not in south+north and r["role"] != "corridor"]
    # At most 9 variable rooms. Avoid factorial dependence on identical offices.
    for sides in product((0, 1), repeat=len(free)):
        if (office and all(sides)) or any(side and room.get("master") for side, room in zip(sides, free)):
            continue
        low = south+[r for s, r in zip(sides, free) if not s]
        high = north+[r for s, r in zip(sides, free) if s]
        if not low or not high:
            continue
        yield low, high


def _divide(section, w, depth, t, recess):
    """Piecewise linear sweep. Partition runs stop at the inside wall face."""
    start, end, drop = recess
    strips = [(l, r, d) for l, r, d in ((0, start, depth), (start, end, depth-drop), (end, w, depth))
              if r > l]
    if min(d for _, _, d in strips) < 1300:
        return
    parts = [0 if {c["role"], n["role"]} == {"living", "kitchen"} else t
             for c, n in zip(section, section[1:])] + [0]
    gross = sum((r-l)*d for l, r, d in strips)
    total = sum(r["target"] for r in section)
    net = gross-sum(parts)*depth
    for _ in range(4):
        used = left = 0
        result = []
        for index, (row, gap) in enumerate(zip(section, parts)):
            target = row["target"]*net/total
            previous = left
            remaining = target
            for l, r, d in strips:
                ll = max(l, previous)
                if ll >= r:
                    continue
                if remaining <= (r-ll)*d:
                    previous = ll+round(remaining/d)
                    break
                remaining -= (r-ll)*d
                previous = r
            right = w if index == len(section)-1 else previous
            area = sum(max(0, min(right, r)-max(left, l))*d for l, r, d in strips)
            result.append((row, left, right, gap, area))
            used += area
            left = right+gap
        if net == used:
            break
        net = used
    return result


def _options(rows, size, profile, office):
    W, H, a, t, door = size
    w, h = W-2*a, H-2*a
    if not _roles(rows, office):
        return
    hall = next(r for r in rows if r["role"] == "corridor")
    cut = (0, 0, 0)
    if profile:
        x, y = profile["notch_width_mm"], profile["notch_depth_mm"]
        if profile["shape"] == "U":
            cut = ((W-x)//2-2*a, (W-x)//2+x, y)
        else:
            cut = (0, x, y) if profile["side"] == "west" else (w-x, w, y)
    south_cut = bool(profile and profile.get("edge") == "south")
    low_cut, high_cut = ((cut, (0, 0, 0)) if south_cut else ((0, 0, 0), cut))
    loss = (cut[1]-cut[0])*cut[2]
    gross = w*h-loss
    total = sum(r["target"] for r in rows)
    scale = (gross-2*w*t-(len(rows)-(3 if office else 4))*t*(h-2*t)/2)/max(1, total)
    if not .91 <= scale <= 1.09:
        return
    ch = max(820, round(hall["target"]*scale/w))
    if not .95 <= w*ch/hall["target"] <= 1.05:
        return
    solutions = []
    for low, high in _placements(rows, office):
        usable = w-t*(len(low)-(1 if office else 2))
        if usable <= 0:
            continue
        sd = round((sum(r["target"] for r in low)*scale+(loss if south_cut else 0))/usable)
        nd = h-2*t-ch-sd
        if min(sd, nd) < 1900 or min(nd-high_cut[2], sd-low_cut[2]) < 1300 or max(sd, nd) > 7600:
            continue
        base = _divide(low, w, sd, t, low_cut)
        if not base:
            continue
        for sweep in (islice(permutations(high), min(80, 10000 // (1 << max(len(rows)-4, 1)))) if profile else
                      (high, high[1:]+high[:1], list(reversed(high)))):
            top = _divide(sweep, w, nd, t, high_cut)
            if not top:
                continue
            if any(r-l < max(door+200, {"bedroom": 2620, "office": 2130, "meeting": 2380,
                    "entry": 1150, "living": 2550, "kitchen": 1810, "bath": 1560,
                    "reception": 2620}.get(c["role"], 1050)) or not .95 <= actual/c["target"] <= 1.05
                   for c, l, r, _, actual in base+top):
                continue
            rank = sum(abs(1-actual/c["target"]) for c, _, _, _, actual in base+top)
            rank += .15*sum(abs(1-actual/(r-l)**2) for c, l, r, _, actual in base+top
                           if c["role"] in ("bedroom", "meeting", "office", "living"))
            if south_cut:
                # Rank the actual depth of the neck, not the whole day band.
                # Prefer room for a worktop and two movement zones before
                # spending the limited audit budget on tighter candidates.
                rank += max(0, 600 + 2*door - (sd-cut[2])) / 500
            solutions.append((rank, base, top, sd, nd, hall["number"]))
    seen = set()
    for option in sorted(solutions, key=lambda item: item[0]):
        identity = tuple(c["number"] for c, *_ in option[1]+option[2]), option[3]
        if identity not in seen:
            seen.add(identity)
            yield option[1:]


def _edges(shape, upper=True):
    """Candidate horizontal window runs at actual exterior edges."""
    coords = list(shape.exterior.coords)
    edges = []
    y0 = shape.bounds[1 if upper else 3]
    for (x, y), (r, u) in zip(coords, coords[1:]):
        if y == u and y != y0:
            edges.append(tuple(map(round, (min(x, r), max(x, r), y))))
    return sorted(edges, key=lambda e: e[1]-e[0], reverse=True)


def _equip(d, role, i, l, r, y, top, north, *, pan=665):
    """Fit equipment against the façade, leaving a clear route from the door."""
    w, h = r-l, top-y

    def item(kind, x, offset, width, depth):
        # Positive offset points inward from the façade.
        d.item(i, kind, l+x, top-offset-depth if north else y+offset, width, depth)

    if role == "wc":
        if 1250 <= h < 1500 and w >= max(2720, d.door+1800):
            # A stepped façade can leave a wide, shallow WC. Turn the
            # toilet against the return rather than pointing at the door.
            item("toilet", w-pan, 220, pan, 390)
            item("basin", w-2025, 0, 550, 410)
            return
        item("toilet", w//2-195, 0, 390, pan)
        # Keep the hand basin beyond the WC's 800 mm approach.
        if h >= 1960 + d.door and w >= 1050:
            projection = min(350, w - 800)
            item("basin", w-projection, 1510, projection, 405)
        else:
            item("basin", w-350, 775, 350, 405)
    elif role == "bath":
        item("shower", w-850, 0, 850, 850)
        # A basin beside the tray must leave a clear entry to the shower,
        # including when a toilet occupies the opposite wall on upper floors.
        basin_y = top-1550 if north else y+1000
        room = Polygon(d.cells[i]["polygon"])
        if h >= 1550+d.door and w >= 1620 and room.covers(box(l, basin_y, l+430, basin_y+550)):
            item("basin", 0, 1000, 430, 550)
        else:
            item("basin", 50, 10, 550, 450)
    elif role == "reception":
        item("reception_desk", w-810, min(1300, (h-1250)//2), 700, 1250)
        item("chair", w-1260, min(1450, (h-1250)//2+220), 400, 410)
    elif role == "meeting":
        x, depth = (w-1500)//2, min(1100, h-1850)
        item("meeting_table", x, depth, 1500, 830)
        for dx in (120, 960):
            for dy in (-450, 860):
                item("chair", x+dx, depth+dy, 420, 420)
    elif role == "office":
        item("desk", w-1580, 160, 1460, 710)
        item("chair", w-1100, 920, 450, 460)
        item("storage", w-1160, h-420, 1160, 420)
    elif role == "storage":
        item("storage", 40, 0, w-80, 490)
    elif role == "bedroom":
        item("bed", w-1980, bed_offset(h, 580, 225), 1950, 1400)
        # Where a setback shortens the bay, put storage along a return
        # wall if it leaves the window and a full approach clear.
        if north and h < 2780:
            room = Polygon(d.cells[i]["polygon"])
            for x in (l, r-580):
                start = max(top + 160, int(room.bounds[3]) - 1550)
                bay = box(x if x == l else x-800, start,
                          x+1380 if x == l else x+580, start+1300)
                if room.covers(bay) and start+1400 <= room.bounds[3]:
                    d.item(i, "wardrobe", x, start, 580, 1300)
                    return
        item("wardrobe", w-1300, h-580, 1300, 580)
    elif role in ("living", "waiting"):
        item("sofa", w-2100, 250, 1900, 810)
        item("table", w-1550, 1570, 980, 590)
    elif role == "kitchen":
        item("counter", 0, 0, w, 600)


def _build(rows, env, size, kind, profile, option, *, seats=4, kitchen_route=True):
    d = Drawing(rows, env, size, kind, profile)
    W, H, a, t, door = size
    low, high, sd, nd, hall = option
    south, north = a+sd, H-a-nd
    d.room(hall, box(a, south+t, W-a, north-t))
    d.wall(a, south, W-a, south+t)
    d.wall(a, north-t, W-a, north)
    for is_top, band in enumerate((low, high)):
        edge = north if is_top else south
        for row, left, right, gap, _ in band:
            l, r, i, role = left+a, right+a, row["number"], row["role"]
            y, u = (edge, H-a) if is_top else (a, edge)
            room = d.inside.intersection(box(l, y, r, u)).simplify(0)
            d.room(i, room)
            if gap:
                limit = d.inside.intersection(box(r, y, r+gap, u))
                if not limit.equals(limit.envelope):
                    raise ValueError("Partition on recess corner")
                d.wall(*map(round, limit.bounds))
            entry = role in ("entry", "reception")
            if is_top and entry:
                if not room.boundary.covers(LineString([(l+100, u), (l+200+d.plan["entrance"], u)])):
                    raise ValueError("Door off façade")
                d.hinged(i, 0, l+100, u, -1)
            narrow = profile and profile.get("edge") == "south" and not room.equals(room.envelope)
            if role != "kitchen" or (kitchen_route and not narrow):
                d.hinged(i, hall, l+max(60, min(140, (r-l-door-100)//2)), edge-t if is_top else edge,
                         1 if is_top else -1)
            if role not in ("storage", "entry", "bath", "wc"):
                runs = _edges(room, is_top)
                if entry:
                    runs = [(max(x, l+350+d.plan["entrance"]), end, z) for x, end, z in runs if z == u]
                if not runs:
                    raise ValueError("No façade")
                x, end, z = runs[0]
                span = min(2700 if role == "living" else 1450, end-x-260)
                if span < 620:
                    raise ValueError("No window run")
                start = (x+end-span)//2
                d.window(i, [start, z, start+span, z+a] if is_top else [start, z-a, start+span, z])
            height = int(min(e[2] for e in _edges(room))) if is_top else u
            bottom = y if is_top else max(e[2] for e in _edges(room, False))
            if role == "living" and not room.equals(room.envelope):
                # Use a full-depth wing for the lounge rather than aligning
                # the coffee table on the short edge inside the recess.
                spans = [(end-start, start, end, z) for start, end, z in runs
                         if end-start >= 2100 and height-z >= 2160]
                if not spans:
                    raise ValueError("No continuous bay for the lounge")
                _, l, r, bottom = max(spans)
            _equip(d, role, i, l, r, bottom, height, is_top, pan=PAN_DEPTH if profile or kind == "villa" else 665)
    plan = d.finish()
    if profile or kind == "villa":
        from furnishing import improve, wall_fridge
        plan["dining_seats"] = seats
        improve(plan)
        if not any(o["kind"] == "fridge" for o in plan["objects"]):
            wall_fridge(plan, next(c for c in plan["cells"] if c["role"] == "kitchen"))
    return plan


def bands(rows, env, size, kind, profile, *, seats=4):
    """At most 24 candidate constructions before independent geometry checks."""
    for index, option in enumerate(_options(rows, size, profile, kind == "office")):
        if index >= 24:
            break
        try:
            yield _build(rows, env, size, kind, profile, option, seats=seats, kitchen_route=not profile or not index % 2)
        except ValueError:
            continue
