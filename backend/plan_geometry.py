"""Convert solver decisions to one closed, measured, format-neutral 2D model."""
from itertools import combinations
from math import cos, radians, sin

from comfort import bed_offset, furnish_entrance
from shapely import Polygon, box, get_parts, union_all
from shapely.ops import polylabel
from studio_plan import ellipse, outline, rect
from wc_clearance import PAN_DEPTH


def opening(kind, a, b, bounds, clear=None, swing=None, sliding=False):
    x, y, r, u = bounds
    return dict(kind=kind, a=a, b=b, box=bounds, clear=clear or max(r-x, u-y),
                sliding=sliding, swing=swing or [])


def add_limits(plan):
    limits = plan["geometry"]["limits"] = []
    for a, b in combinations(plan["cells"], 2):
        common = Polygon(a["polygon"]).boundary.intersection(Polygon(b["polygon"]).boundary)
        for part in get_parts(common):
            if part.length:
                pts = [(round(x), round(y)) for x, y in part.coords]
                for p, q in zip(pts, pts[1:]):
                    limits.append([p, q])
                    plan["openings"].append(opening("open", a["number"], b["number"],
                                                    [min(p[0], q[0]), min(p[1], q[1]),
                                                     max(p[0], q[0]), max(p[1], q[1])]))


def reflect(plan, east=False, south=False):
    """Reflect every primitive, including hinge sectors, clearances and dimensions."""
    if not east and not south:
        return plan
    w, h = round(plan["width"]*1000), round(plan["depth"]*1000)

    def point(p):
        x, y = p
        return (w-x if east else x, h-y if south else y)

    def path(pts):
        return [point(p) for p in pts]

    for c in plan["cells"]:
        c["polygon"], c["label"] = path(c["polygon"]), point(c["label"])
    for shape in plan["objects"]:
        shape["polygon"] = path(shape["polygon"])
    for op in plan["openings"]:
        op["swing"] = path(op["swing"])
        a, b = point(op["box"][:2]), point(op["box"][2:])
        op["box"] = [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]
    for k, paths in plan["geometry"].items():
        plan["geometry"][k] = [path(p) for p in paths]
    dims = []
    for v, start, end, axis, ref in plan["dimensions"]:
        along, across = (h if south else 0, w if east else 0) if v else (w if east else 0, h if south else 0)
        if along:
            start, end = along-end, along-start
        if across:
            axis, ref = across-axis, across-ref
        dims.append((v, start, end, axis, ref))
    plan["dimensions"] = dims
    for tag in ("north", "stamp"):
        if tag in plan:
            plan[tag] = point(plan[tag])
    return plan


def apartment(rows, envelope, size, sol):
    W, H, a, t, door = size
    R, N = W-a, H-a
    D, U = a+sol["sd"], N-sol["nd"]
    cells = {r["number"]: {k: v for k, v in r.items() if k != "target"} for r in rows}
    ids = {c["role"]: i for i, c in cells.items()}
    living, entry, kitchen, corridor = (ids[r] for r in ("living", "entry", "kitchen", "corridor"))
    g = {k: [] for k in ("walls", "partitions", "doors", "windows", "limits", "fixtures", "sanitary")}
    dims = [(0, 0, W, a//2, a//2), (1, 0, H, a//2, a//2)]
    ops, objects = [], []
    plan = dict(kind="architecture", width=W/1000, depth=H/1000, envelope=envelope, cells=list(cells.values()),
                geometry=g, openings=ops, objects=objects, dimensions=dims, door=door, entrance=max(900, door),
                internal_area=(R-a)*(N-a)/1e6, requested_area=sum(r["target"] for r in rows)/1e6, outdoor=0)

    def space(i, x, y, r, u):
        cells[i]["polygon"] = rect(x, y, r, u)
        dims.extend([(0, x, r, y+140, y), (1, y, u, r-125, r)])

    def item(i, kind, x, y, r, u, sanitary=False):
        objects.append(dict(cell=i, kind=kind, polygon=rect(x, y, r, u)))
        layer = g["sanitary" if sanitary else "fixtures"]
        layer.append(outline(x, y, r, u))
        if kind == "shower":
            layer.extend([[(x, y), (r, u)], [(x, u), (r, y)]])
        elif kind in ("basin", "toilet"):
            layer.append(ellipse((x+r)//2, (y+u)//2, (r-x)//3, (u-y)//3))
        elif kind == "bed":
            for mid in ((3*y+u)//4, (y+3*u)//4):
                layer.append(outline(r-420, mid-235, r-75, mid+235))
            layer.append([(r-485, y), (r-485, u)])
        elif kind == "wardrobe":
            front = u-55 if y == min(p[1] for p in cells[i]["polygon"]) else y+55
            layer.append([(x, front), (r, front)])
        elif kind == "sofa":
            layer.extend([[(x+170, y), (x+170, u)], [(x+170, (y+u)//2), (r, (y+u)//2)]])

    def window(i, center, width, north):
        x, r, y = center-width//2, center+width//2, N if north else 0
        ops.append(opening("window", i, 0, [x, y, r, y+a]))
        for k in (a//4, a//2, 3*a//4):
            g["windows"].append([(x, y+k), (r, y+k)])
        for k in (x+25, center, r-25):
            g["windows"].append([(k, y+a//4), (k, y+3*a//4)])
        dims.append((0, x, r, y+a//2, y))

    def hinged(i, adjacent, left, y, direction, clear):
        # Jamb width 50 mm per side. The sector is checked in its entirety.
        thick = t if adjacent else a
        right = left+clear+100
        hinge = left+50
        base = y+thick if direction == 1 else y
        arc = [(hinge+round(clear*cos(radians(j))), base+direction*round(clear*sin(radians(j))))
               for j in range(0, 91, 3)]
        ops.append(opening("door", i, adjacent, [left, y, right, y+thick], clear, [(hinge, base)]+arc))
        g["doors"].extend([outline(left, y, hinge, y+thick), outline(right-50, y, right, y+thick),
                           outline(hinge-36, min(base, base+direction*clear), hinge, max(base, base+direction*clear)),
                           arc])
        dims.append((0, hinge, hinge+clear, base+direction*165, base))
        return right

    def sliding_door(i, left, y):
        # Only when the panel fits within this bay’s own return. Keep the
        # marker inside the bay so mirrored plans and saved DXFs agree.
        lo, hi = left+50, left+50+door
        track, mid = y+t//2, (lo+hi)//2
        right = hi+50
        ops.append(opening("door", i, corridor, [left, y, right, y+t], door, sliding=True))
        g["doors"].extend([outline(left, y, lo, y+t), outline(hi, y, right, y+t),
                           outline(lo, track-16, hi, track+16),
                           [(mid-135, track), (mid+135, track), (mid+75, track-12),
                            (mid+135, track), (mid+75, track+12)]])
        dims.append((0, lo, hi, y-165, y))
        return right

    def foyer_door(room, x, bottom, left=False):
        """Cut a door from the entrance, swinging into the adjacent room.

        Work in the unreflected north-entry frame. Leave clear returns at the
        front door and at the corner. All jambs, leaf, threshold, partition
        and dimensions are then reflected along with the rest of the plan.
        """
        from side_entry import wall_opening

        hinge = N - plan["entrance"] - 100
        if cells[room]["role"] == "bath" and N-bottom >= door+2650:
            # Leave the entire shower approach beyond the arc even when
            # the room is too narrow for a lateral approach to the tray.
            hinge = N-1750
        lo, hi = hinge-door-50, hinge+50
        foyer_bottom = D+t if sol.get("axial") else N-sol["entry_depth"]
        if lo < max(bottom, foyer_bottom)+100:
            raise ValueError("Insufficient wall beside foyer")
        _, swing, paths = wall_opening(t, hinge, door)

        def place(path):
            return [(x+t-u if left else x+u, v) for u, v in path]

        ops.append(opening("door", room, entry, [x, lo, x+t, hi], door, place(swing)))
        g["doors"].extend(place(path) for path in paths)
        g["partitions"].extend([rect(x, bottom, x+t, lo), rect(x, hi, x+t, N)])
        dims.append((1, hinge-door, hinge, x-165 if left else x+t+165, x))

    axial = sol.get("axial")
    hall_left = a+sol["ew"] if axial else R-sol["cw"]
    hall_right = hall_left+sol["cw"]
    space(corridor, hall_left, D+t, hall_right, U-t)
    for north, band in enumerate(("south", "north")):
        edge = U if north else D
        x = hall_right if axial and not north else R
        for i, width, depth in sol[band]:
            lft = x-width
            y, u = (edge, edge+depth) if north else (edge-depth, edge)
            space(i, lft, y, x, u)
            base = U-t if north else D
            first = max(hall_left, lft+min(125, (width-door-100)//2))
            shallow_bath = cells[i]["role"] == "bath" and depth < door+1550
            from_entry = sol.get("foyer_room") == i
            if from_entry:
                if not north or i != sol["north"][-1][0] or cells[i]["role"] not in ("bath", "office"):
                    raise ValueError("No shared wall with foyer")
                foyer_door(i, lft-t, y)
                g["partitions"].append(rect(lft-t, base, x, base+t))
            else:
                if (cells[i]["role"] == "wc" or shallow_bath) and x-first >= 2*door+150:
                    end = sliding_door(i, first, base)
                else:
                    end = hinged(i, corridor, first, base, 1 if north else -1, door)
                g["partitions"].extend([rect(lft-t, y, lft, u), rect(lft-t, base, first, base+t),
                                        rect(end, base, x, base+t)])
            if not north and y > a:
                g["partitions"].append(rect(lft-t, y-t, x, y))
                if axial:
                    g["partitions"].append(rect(x, y-t, x+t, base+t))
            role = cells[i]["role"]
            if role == "bedroom":
                window(i, lft+width//3, min(1600, width//2), north)
                offset = bed_offset(u-y, 565)
                by = u-1400-offset if north else y+offset
                item(i, "bed", x-1900, by, x, by+1400)
                fy = y if north else u-565
                item(i, "wardrobe", x-1250, fy, x, fy+565)
            elif role == "office":
                centre = x-min(820, width//2)
                window(i, centre, min(1350, width-350), north)
                dy, cy = (u-650, u-1250) if north else (y, y+750)
                item(i, "desk", centre-700, dy, centre+700, dy+650)
                item(i, "chair", centre-225, cy, centre+225, cy+500)
            elif role == "bath":
                sy = u-850 if north else y
                item(i, "shower", x-850, sy, x, sy+850, True)
                # Reserve a pier beside the tray, even after a reflection.
                span = min(700, width-850-300-100)
                if span >= 350 and (u-y >= door+1550 or cells[i].get("toilet")):
                    window(i, lft+100+span//2, span, north)
                elif u-y < door+1550 and width >= 2190:
                    # On a shallow bay the basin sits on the façade. Use only
                    # the unoccupied pier between it and the shower tray.
                    opening_width = min(700, width-850-300-690)
                    window(i, lft+690+opening_width//2, opening_width, north)
                # Fix the basin to the side wall beyond the shower so its user
                # faces a usable floor strip instead of a narrow gap.
                if cells[i].get("toilet"):
                    # Keep the basin on the door-side return and the WC on
                    # the façade, away from the shower and its 300 mm pier.
                    ty = u-PAN_DEPTH if north else y
                    item(i, "toilet", lft+225, ty, lft+615, ty+PAN_DEPTH, True)
                    by = y+50 if north else u-600
                    item(i, "basin", x-430, by, x, by+550, True)
                elif from_entry:
                    # Keep the entire side threshold and its approach free.
                    item(i, "basin", x-430, y+100, x, y+650, True)
                elif u-y >= door+1550:
                    by = u-1550 if north else y+1000
                    item(i, "basin", lft, by, lft+430, by+550, True)
                else:
                    by = u-430 if north else y
                    item(i, "basin", lft+40, by, lft+590, by+430, True)
            else:
                ty = u-PAN_DEPTH if north else y
                if (north or y == a) and width >= 1030:
                    side = min(500, width-730)
                    window(i, x-80-side//2, side, north)
                    centre = lft+410
                else:
                    centre = (x+lft)//2
                item(i, "toilet", centre-195, ty, centre+195, ty+PAN_DEPTH, True)
            x = lft-t

    west = a+sol.get("kitchen_x", 0)
    K = west+sol["kw"]
    L = N-sol["day"]
    if axial:
        space(kitchen, a, a, K, D+t)
    else:
        space(kitchen, west, L, K, N)
    start = a+sol.get("entry_x", sol["kw"])
    if cells[kitchen].get("closed"):
        # The two returns and the door threshold consume real floor area.
        # Both are included in the width solver before this drawing is made.
        start += t
        if west > a:
            g["partitions"].append(rect(west-t, L-t, west, N))
        access = sol.get("kitchen_door", "living")
        if access == "living":
            g["partitions"].append(rect(K, L, start, N))
        else:
            foyer_door(kitchen, K, L, left=True)
        if access == "entry":
            g["partitions"].append(rect(west, L-t, start, L))
        else:
            first = K-door-225
            last = hinged(kitchen, living, first, L-t, 1, door)
            g["partitions"].extend([rect(west, L-t, first, L), rect(last, L-t, start, L)])
    if sol.get("lateral"):
        from side_entry import wall_opening
        if axial:
            space(entry, a, D+t, hall_left, N)
        else:
            space(entry, a, U-t, K, L)
        width = plan["entrance"]
        hinge = (D+t+width+150) if axial else (L+U-t+width)//2
        bounds, swing, paths = wall_opening(a, hinge, width)
        ops.append(opening("door", entry, 0, bounds, width, swing=swing))
        g["doors"].extend(paths)
        dims.append((1, hinge-width, hinge, a//2, 0))
    else:
        space(entry, start, N-sol.get("entry_depth", sol["day"]), start+sol["ew"], N)
        hinged(entry, 0, start+100, N, -1, plan["entrance"])
    window(kitchen, west+sol["kw"]//2, 1100, not axial)
    old_fixtures = len(g["fixtures"])
    item(kitchen, "counter", west, N-600, K, N)
    # For a side entrance, leave the corner beside the worktop free so
    # that an 800 mm turn into the kitchen fits after the furniture too.
    setback = max(800, door) if axial and sol["ew"] < 600+door else 100
    item(kitchen, "counter", west, L+setback, west+600, N-600)
    g["fixtures"].append(outline(west+sol["kw"]//2-325, N-480, west+sol["kw"]//2+325, N-110))
    for dx in (160, 410):
        for dy in (780, 1020):
            g["fixtures"].append(ellipse(west+dx, N-dy, 84, 84))

    if axial:
        for o in objects:
            if o["cell"] == kitchen:
                o["polygon"] = [(x, H-y) for x,y in o["polygon"]]
        g["fixtures"][old_fixtures:] = [[(x, H-y) for x,y in path] for path in g["fixtures"][old_fixtures:]]

    occupied = [Polygon(c["polygon"]) for i, c in cells.items() if i != living]
    occupied += [Polygon(p) for p in g["partitions"]]
    occupied += [box(*o["box"]) for o in ops if o["b"]]
    floor = box(a, a, R, N).difference(union_all(occupied)).simplify(0)
    if floor.geom_type != "Polygon" or floor.interiors or not floor.is_valid:
        raise ValueError("Disconnected living area")
    cells[living]["polygon"] = [(int(x), int(y)) for x, y in list(floor.exterior.coords)[:-1]]
    left = K if axial else a
    yspan = sol["day"] if axial else (U-t if sol.get("lateral") else L)-a
    if west > a:
        yspan = N-a  # The west wall now belongs to the living room.
    xspan = hall_right-left-sum(width+t for _, width, _ in sol["south"])
    dims.extend([(0, left, left+xspan, D-170, D), (1, a, a+yspan, left+880, a)])
    window(living, left+xspan//2, min(2800, xspan-430), False)
    item(living, "sofa", left+35, a+475, left+785, a+min(2295, yspan-80))
    item(living, "table", left+1240, a+990, left+1860, a+1810)
    if sol.get("lateral"):
        bottom, top = bounds[1], bounds[3]
        g["walls"] = [rect(0, a, a, bottom), rect(0, top, a, N), rect(R, a, W, N)]
    else:
        g["walls"] = [rect(0, a, a, N), rect(R, a, W, N)]
    for y in (0, N):
        cursor = 0
        for left, _, right, _ in sorted(o["box"] for o in ops if o["b"] == 0 and o["box"][1] == y):
            if left < cursor:
                raise ValueError("Overlapping façade openings")
            g["walls"].append(rect(cursor, y, left, y+a))
            cursor = right
        g["walls"].append(rect(cursor, y, W, y+a))
    furnish_entrance(plan, entry)
    for i, c in cells.items():
        p = Polygon(c["polygon"])
        free = p.difference(union_all([Polygon(o["polygon"]) for o in objects if o["cell"] == i]+
                                      [Polygon(o["swing"]) for o in ops if o["a"] == i and o["swing"]]))
        largest = max(get_parts(free), key=lambda r: r.area)
        label = polylabel(largest, tolerance=60)
        c.update(area_mm2=int(p.area), area=round(p.area/1e6, 2), label=(round(label.x), round(label.y)))
    plan["area"] = round(sum(c["area_mm2"] for c in cells.values())/1e6, 2)
    add_limits(plan)
    return plan
