"""Single-storey courtyard search.

One private wing receives the perimeter bedrooms. An L-shaped indoor gallery
connects the entry, sanitary block and bedrooms, so no room relies on crossing
the unroofed patio. The living room is measured as the exact remainder.
"""
from itertools import islice, permutations
from math import sqrt

from shapely import box, union_all

from extended_geometry import Drawing
from furnishing import improve, wall_fridge
from wc_clearance import PAN_DEPTH


def _runs(rows, length, gap):
    available = length-gap*(len(rows)-1)
    total = sum(r["target"] for r in rows)
    if available <= 0 or total <= 0:
        raise ValueError("No usable band")
    start = 0
    cumulative = 0
    for index, row in enumerate(rows):
        cumulative += row["target"]
        end = round(cumulative*available/total)+gap*index
        yield row, start, end
        start = end+gap


def _options(rows, size, gallery_multiplier=1.0):
    W, H, a, t, door = size
    w, h = W-2*a, H-2*a
    beds = [r for r in rows if r["role"] == "bedroom"]
    by_role = {r["role"]: r for r in rows}
    if (not 2 <= len(beds) <= 4 or len(rows) != len(beds)+7 or
            not {"entry", "bath", "wc", "kitchen", "living", "corridor", "patio"}.issubset(by_role)):
        return
    service = [by_role[k] for k in ("entry", "wc", "bath")]
    target = {r["role"]: r["target"] for r in rows}
    total = sum(r["target"] for r in rows)
    # Two estimates of the net / requested ratio, then exact integer verification.
    perimeter = 4*a*(sqrt(target["patio"])+a)
    scale = 1
    for _ in range(2):
        depth = round(sum(r["target"] for r in beds)*scale/(h-(len(beds)-1)*t))
        west = w-depth-t
        if west < 4400:
            return
        cap = round(sum(r["target"] for r in service)*scale/(west-2*t))
        takeoff = (h+west+depth*(len(beds)-1)+cap*2)*t
        scale = (w*h-perimeter-takeoff)/total
    if not .943 < scale < 1.057:
        return
    y = h-cap-t
    if depth < 3120 or cap < 1800:
        return
    for order in permutations(beds):
        spans = list(_runs(order, h, t))
        if any(end-start < 2860 for _, start, end in spans):
            continue
        for width in range(max(900, door+50), 1401, 100):
            # Square inside corner shared by the two gallery segments.
            arm = y-width
            # Permit the gallery to use a different proportion of its
            # existing ±5% area allowance when common scaling cannot reach
            # the bedroom doorways. Exact polygons are still independently
            # verified, including the resulting living-room remainder.
            gallery_area = min(target["corridor"]*1.05,
                               target["corridor"]*scale*gallery_multiplier)
            foot = arm-round((gallery_area-west*width)/width)
            if foot < 1800 or arm-foot < 1900:
                continue
            if any(min(end, y)-max(start, foot) < door+220 for _, start, end in spans):
                continue
            profiles = []
            for ratio in (1, .92, 1.11, 1.24, .8):
                pw = round(sqrt(target["patio"]*scale)*ratio)
                ph = round(target["patio"]*scale/pw)
                left = west-width-pw-2*a
                bottom = arm-ph-2*a
                if (left < 1740 or bottom < 2780 or pw < 2*door+500
                        or not left+a < w//2 < west-width-a or not bottom+a < h//2 < arm-a):
                    continue
                kitchen_y = arm-round(target["kitchen"]*scale/left)
                if kitchen_y < 1550 or kitchen_y > arm-1800:
                    continue
                profiles.append((left, bottom, kitchen_y))
            if profiles:
                # Explore several patio aspect ratios with the same outdoor
                # area before varying bedroom order. Try the square again
                # when an elongated patio leaves no room to dine.
                orders = (service, service[::-1], service[1:]+service[:1])
                for shift in range(len(profiles)):
                    for i, upper in enumerate(orders):
                        shape = profiles[(i+shift) % len(profiles)]
                        yield (spans, upper, west, y, foot, arm, width, *shape)
                break


def _build(rows, env, size, option, seats, *, access, blind):
    d = Drawing(rows, env, size, "patio")
    W, H, a, t, door = size
    spans, service, west, y, foot, arm, width, left, bottom, kitchen_y = option
    by_role = {r["role"]: r["number"] for r in rows}
    k, lounge, hall, patio = (by_role[r] for r in ("kitchen", "living", "corridor", "patio"))
    d.plan["courtyard"] = patio
    x, top, foot, elbow, l, b, ky = (a+n for n in (west, y, foot, arm, left, bottom, kitchen_y))
    east, north = W-a, H-a
    d.wall(x, a, x+t, north)
    d.wall(a, top, x, top+t)
    for index, (row, start, end) in enumerate(spans):
        i = row["number"]
        low, high = start+a, end+a
        if index:
            d.wall(x+t, low-t, east, low)
        d.room(i, box(x+t, low, east, high))
        offset = max(low, foot)+70 if index else min(high, top)-door-170
        d.hinged(i, hall, offset, x, 1, vertical=True, opposite=index == 0)
        edge = low+135 if not index else high-1535
        d.item(i, "bed", east-2000, edge, 1950, 1400)
        d.item(i, "wardrobe", x+t+90, low if not index else high-570, 1330, 570)
        start_window = high-1320 if not index else low+120
        if blind and len(blind) == 2 and len(spans) == 2:
            # Both side walls closed. Each end bedroom can face its gable.
            low_edge = north if index else 0
            d.window(i, [east-1600, low_edge, east-400, low_edge+a])
        else:
            d.window(i, [east, start_window, W, start_window+1200])

    for index, (row, start, end) in enumerate(_runs(service, west, t)):
        i = row["number"]
        lft, r = start+a, end+a
        role = row["role"]
        d.room(i, box(lft, top+t, r, north))
        if index:
            d.wall(lft-t, top+t, lft, north)
        if role == "entry":
            d.hinged(i, 0, lft+110, north, -1)
            d.hinged(i, hall, r-door-200, top, 1, opposite=True)
            d.item(i, "wardrobe", r-915, north-510, 915, 510)
        elif role == "wc":
            d.hinged(i, hall, lft+60, top, 1)
            # Leave the basin clear without forcing the user into its edge.
            centre = max(lft+400, min((lft+r)//2, r-750))
            d.item(i, "toilet", centre-195, north-PAN_DEPTH, 390, PAN_DEPTH)
            d.item(i, "basin", r-350, top+t+240, 350, 410)
        else:
            d.hinged(i, hall, lft+110, top, 1)
            d.item(i, "shower", r-900, north-900, 900, 900)
            d.item(i, "basin", lft+180, north-500, 760, 500)
            d.window(i, [lft+180, north, lft+940, H])

    gallery = box(a, elbow, x, top).union(box(x-width, foot, x, elbow))
    d.room(hall, gallery)
    rim = box(l, b, x-width, elbow)
    d.room(patio, rim.buffer(-a, join_style="mitre"))
    clear = min(1800, (x-width-l-2*a-500)//2)
    if access in ("living", "both"):
        d.sliding(lounge, patio, l+a+180, b, a, clear)
    else:
        d.window(lounge, [l+a+180, b, l+a+180+clear, b+a], to=patio)
    # Daylight reaches the gallery and kitchen through actual cuts in the
    # courtyard walls. These are internal links, never street-facing windows.
    bay = min(2200, x-width-l-2*a-500)
    mid = (l+x-width)//2
    if access in ("gallery", "both"):
        d.sliding(hall, patio, l+a+180, elbow-a, a, clear)
    else:
        d.window(hall, [mid-bay//2, elbow-a, mid-bay//2+bay, elbow], to=patio)
    bay = min(1900, elbow-a-max(ky, b+a)-470)
    if bay >= 720:
        d.window(k, [l, elbow-a-bay-210, l+a, elbow-a-210], to=patio)
    kitchen = box(a, ky, l, elbow)
    d.room(k, kitchen)
    d.item(k, "counter", a, ky+150, 600, min(3900, elbow-ky-300))
    if not blind:
        d.window(k, [0, ky+310, a, ky+1480])
    elif bay < 720:
        raise ValueError("No verified kitchen bay to courtyard")
    living = box(a, a, x, top).difference(union_all([rim, kitchen, gallery]))
    d.room(lounge, living)
    d.item(lounge, "sofa", x-2850, a+150, 2300, 810)
    d.item(lounge, "table", x-2180, a+1400, 920, 560)
    d.window(lounge, [a+600, 0, min(x-3200, a+3600), a])
    # The courtyard wall and its windows must be cut before checking where
    # a full-height cabinet can stand. Use the regular dining and WC fitters.
    plan = d.finish()
    plan["dining_seats"] = seats
    improve(plan)
    if not any(o["kind"] == "fridge" for o in plan["objects"]):
        wall_fridge(plan, d.cells[k])
    return plan


def courtyards(rows, env, size, *, seats=4, blind=()):
    """Vary access to the patio itself as well as the service frontage.

    Cycle access patterns across different room layouts before trying fallbacks.
    Do not count copies of the same allocation as distinct distributions.
    """
    options = list(islice(_options(rows, size), 6))
    if not options:
        # Preserve the previous candidate sequence for programmes it can
        # solve. A proportional fit can otherwise leave the gallery just
        # short of a bedroom threshold, even with spare toleranced area.
        for multiplier in (1.02, 1.04, 1.06):
            options = list(islice(_options(rows, size, multiplier), 6))
            if options:
                break
    alternatives = ("living", "gallery", "both")
    for offset in range(3):
        for index, option in enumerate(options):
            access = alternatives[(index+offset) % 3]
            try:
                yield _build(rows, env, size, option, seats, access=access, blind=blind)
            except ValueError:
                continue
