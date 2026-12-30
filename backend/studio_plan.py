"""Parametric floor plan for an open studio, in millimetres, origin SW.

North: kitchen, entrance and enclosed shower room. South: living/sleeping.
Only the bathroom is enclosed. Its complete L-shaped wall footprint includes
the sliding door threshold. No zone extends under a wall or a door frame.
"""
from decimal import Decimal
from math import cos, pi, radians, sin
import re
import unicodedata


def folded(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower())
                   if not unicodedata.combining(c))


def roles(rooms):
    """Require one of each role, independent of order and suggested group."""
    result = {}
    patterns = {
        "living": r"(?:sejour|salon|piece de vie|living room|lounge|living area|living)\b",
        "entry": r"(?:entree|hall|entry|entrance|foyer)\b",
        "bath": r"(?:salle d['’ ]eau|salle de bains?|salle de douche|sde|sdb|bathroom|shower room)\b",
        "kitchen": r"(?:cuisine|kitchen|open[- ](?:plan )?kitchen|kitchenette|cuisinette)\b",
    }
    for row in rooms:
        name = folded(row["name"])
        key = next((k for k, pattern in patterns.items() if re.match(pattern, name)), None)
        if (not key or key in result or row["count"] != 1 or not row.get("area") or
                re.search(r"\b(?:fermee|enclosed|closed|separee|separate)\b", name)):
            return {}
        result[key] = row
    return result if len(result) == 4 else {}


def eligible(rooms, envelope):
    return all(k in envelope for k in ("width", "depth", "wall", "partition")) and bool(roles(rooms))


def supported_orientation(text):
    """Refuse explicit conflicting orientations rather than silently mirror the brief."""
    s = folded(text)
    return not re.search(
        r"\b(?:entree|entry|entrance)\b[^,.;\n]{0,22}\b(?:sud|ouest|south|east|west|a l[’']est)\b|"
        r"\b(?:grande fenetre|large window)\b[^,.;\n]{0,22}\b(?:nord|est|ouest|north|east|west)\b|"
        r"\b(?:south|east|west)[ -](?:facing )?(?:entry|entrance)\b|"
        r"\b(?:cuisine fermee|closed kitchen|wc separe|separate toilet)\b", s)


def rect(x, y, right, top):
    return [(x, y), (right, y), (right, top), (x, top)]


def outline(*args):
    points = rect(*args)
    return points + points[:1]


def ellipse(x, y, rx, ry):
    points = [(round(x + rx*cos(i*pi/16)), round(y + ry*sin(i*pi/16))) for i in range(32)]
    return points + points[:1]


def area_mm2(points):
    return abs(sum(x*v-y*u for (x, y), (u, v) in zip(points, points[1:]+points[:1]))) // 2


def _hundredths(area):
    return (area+5000)//10000


def _fit(iw, ih, t, door, main, wants, detailed=False, alternative=False):
    """Bounded search over compact bathroom shapes and open-zone splits.

    Prefer a nearly square bathroom and equal kitchen / bath depths. Fit the
    requested wet room, entry and kitchen to within 0.01 m². All remaining
    floor goes to the living space and any change needs the user's consent.
    """
    best = None
    # Derive compact bounds from kitchen and entrance clearances. Full size
    # footprints are retained and rechecked by the independent audit.
    reserve = 2080 + main + 940 if detailed else 4100
    night_depth = 2200 if detailed else 2450
    for bw in range(1900, min(iw-reserve-t, 3100)+1, 10):
        bh = round(wants["bath"]/bw)
        if not max(1950, 2*door+275-t) <= bh <= min(3000, ih-t-night_depth):
            continue
        available = iw-bw-t
        target = round(wants["kitchen"]/bh)
        for kw in range(max(2080, target-500), min(available-main-940, target+500)+1, 10):
            ew = available-kw
            kh = round(wants["kitchen"]/kw)
            eh = round(wants["entry"]/ew)
            if not (1700 <= kh <= min(ih-2150, bh+t+250) and max(door+320, main+450) <= eh <= bh+t-420):
                continue
            areas = (bw*bh, kw*kh, ew*eh)
            remaining = iw*ih-t*(bw+bh+t)-sum(areas)
            total = sum(areas)+remaining
            if sum(map(_hundredths, (*areas, remaining))) != _hundredths(total):
                continue
            if any(abs(a-wants[k]) > 5000 for a, k in zip(areas, ("bath", "kitchen", "entry"))):
                continue
            score = (2*abs(bw-bh)+abs(kh-bh), abs(eh-1500), abs(remaining-wants["living"]))
            if alternative == "compact_bath":
                # Prioritise frontage for the entrance instead of a square shower room.
                score = (bw, kw, abs(eh-1500))
            elif alternative == "wide_kitchen":
                score = (-kw, bw, abs(eh-1500))
            elif alternative:
                # Explore a deeper kitchen and a different entrance distribution.
                score = (-kh, abs(eh-1500), abs(bw-bh), abs(remaining-wants["living"]))
            if best is None or score < best[0]:
                best = (score, (bw, bh, kw, kh, eh))
    return best[1] if best else None


def generate(rooms, envelope, lang="fr", *, detailed=False, alternative=False, sheet_metadata=False):
    """Single source of geometry for the SVG, PDF, measured areas and DXF."""
    def bad(fr, en):
        raise ValueError(fr if lang == "fr" else en)

    if not eligible(rooms, envelope):
        bad("Indiquez l’enveloppe, les deux épaisseurs et les quatre espaces du studio.",
            "Provide the envelope, both wall thicknesses and all four studio spaces.")
    rows = roles(rooms)
    dims = {k: Decimal(str(v))*1000 for k, v in envelope.items()}
    if any(v != int(v) for v in dims.values()):
        bad("Utilisez des cotes en millimètres entiers.", "Use whole millimetres.")
    W, H, a, t = (int(dims[k]) for k in ("width", "depth", "wall", "partition"))
    door = max(800, int(dims.get("min_door", 800)))
    main = max(900, door)
    R, N = W-a, H-a
    iw, ih = R-a, N-a
    if not (6000 <= iw <= 11000 and (4250 if detailed else 4400) <= ih <= 8000 and 120 <= a <= 450 and
            60 <= t <= 250 and door <= 1200):
        bad("Ces cotes dépassent les possibilités de cette disposition de studio.",
            "These dimensions are outside the range of this studio layout.")
    wants = {k: int(Decimal(str(v["area"]))*1000000) for k, v in rows.items()}
    fit = _fit(iw, ih, t, door, main, wants, detailed, alternative)
    if not fit:
        bad("Impossible de loger les pièces et les passages dans cette disposition. Vérifiez les cotes.",
            "The spaces and door clearances do not fit this layout. Check the dimensions.")
    bw, bh, kw, kh, eh = fit
    X, B = R-bw, N-bh
    P, Y = X-t, B-t
    K, L, E = a+kw, N-kh, N-eh
    # The sliding door runs on the dry side. No leaf swings through the WC.
    upper = N-min(200, bh+t-2*door-125)
    lower = upper-door
    hinge = K+210
    end = hinge+main
    if lower-125-door < Y or P-end < 700:
        bad("Dégagement de porte insuffisant.", "Insufficient door clearance.")
    south = min(3000, round(iw*0.36/100)*100)
    center = a+round((iw-3300)*0.52/50)*50
    s0 = max(a+300, center-south//2)
    s1 = s0+south
    k0 = a+(kw-1100)//2
    b0 = X+(bw-600)//2-150
    open_north = [(k0, k0+1100), (hinge-50, end+50), (b0, b0+600)]
    walls = [rect(0, a, a, N), rect(R, a, W, N), rect(0, 0, s0, a), rect(s1, 0, W, a)]
    cursor = 0
    for left, right in open_north:
        walls.append(rect(cursor, N, left, H))
        cursor = right
    walls.append(rect(cursor, N, W, H))
    partitions = [rect(P, Y, X, lower-50), rect(P, upper+50, X, N), rect(X, Y, R, B)]
    doors = [outline(hinge-50, N, hinge, H), outline(end, N, end+50, H),
             outline(hinge-40, N-main, hinge, N),
             [(round(hinge+main*cos(radians(i))), round(N+main*sin(radians(i)))) for i in range(270, 361, 3)],
             outline(P, upper, X, upper+50), outline(P, lower-50, X, lower),
             outline(P-55, lower-door-125, P-15, lower-75),
             [(P-75, lower-door-125), (P-75, upper+50)],
             [(P-160, upper-135), (P-160, lower+140)],
             [(P-220, lower+230), (P-160, lower+140), (P-100, lower+230)]]
    windows = []
    for left, right, base in [(s0, s1, 0), (k0, k0+1100, N), (b0, b0+600, N)]:
        for z in (a//4, a//2, a-a//4):
            windows.append([(left, base+z), (right, base+z)])
        for x in (left+30, right-30, (left+right)//2):
            windows.append([(x, base+a//4), (x, base+a-a//4)])
    limits = [[(a, L), (K, L)], [(K, L), (K, N)], [(K, E), (P, E)]]
    # Open room boundaries are floor-use limits, not partitions.
    polys = {
        "entry": (rect(K, E, P, N), ((P+K)//2, E+280)),
        "living": ([(a, a), (R, a), (R, Y), (P, Y), (P, E), (K, E), (K, L), (a, L)],
                   (a+min(iw//4+200, iw-4500), a+min(1750, L-a-300))),
        "kitchen": (rect(a, L, K, N), ((K+a+540)//2, N-1060)),
        "bath": (rect(X, B, R, N), (X+min(720, bw//3), (upper+lower)//2)),
    }
    cells = []
    for i, (role, (polygon, label)) in enumerate(polys.items(), 1):
        row = rows[role]
        polygon = [p for j, p in enumerate(polygon) if p != polygon[j-1]]
        measured = area_mm2(polygon)
        cells.append(dict(name=row["name"], group=row["group"], role=role, number=i, polygon=polygon,
                          label=label, requested=float(row["area"]), area=_hundredths(measured)/100,
                          area_mm2=measured))
    actual = sum(c["area_mm2"] for c in cells)
    if actual+t*(bh+bw+t) != iw*ih:
        raise ValueError("Invalid studio geometry")
    # Keep a reachable approach to the bed on the wardrobe side.
    bed = R-2000
    wardrobe = bed-900
    wardrobe_start = a+(820 if detailed else 700)
    sofa_end = a+800
    fixtures = [
        outline(bed, Y-1900, bed+1400, Y), outline(bed+50, Y-400, bed+660, Y-60),
        outline(bed+740, Y-400, bed+1350, Y-60), [(bed, Y-470), (bed+1400, Y-470)],
        outline(wardrobe-600, wardrobe_start, wardrobe, Y-250),
        [(wardrobe-60, wardrobe_start), (wardrobe-60, Y-250)],
        outline(a+60, a+400, sofa_end, a+2020), [(a+230, a+400), (a+230, a+2020)],
        [(a+230, a+1210), (sofa_end, a+1210)], ellipse(a+1440, a+960, 350, 270),
        outline(a, N-600, K, N), outline(a, L+100, a+600, N-600),
        outline(k0+220, N-490, k0+880, N-110),
    ]
    for x in (a+180, a+410):
        for y in (N-890, N-1120):
            fixtures.append(ellipse(x, y, 87, 87))
    sanitary = [
        outline(R-900, B, R, B+900), [(R-900, B), (R, B+900)], [(R, B), (R-900, B+900)],
        outline(X+80, B, X+765, B+430), ellipse(X+420, B+215, 246, 150),
        outline(R-155, N-795, R, N-235), ellipse(R-380, N-515, 225, 179),
    ]
    if detailed:
        # Fit the basin on the short wall beside the sliding door. Keeping
        # it on the rear wall pinched the route into the shower to 385 mm.
        tray = min(900, bw-1100)
        basin = min(430, bw-tray-800)
        sanitary[:5] = [
            outline(R-tray, B, R, B+900), [(R-tray, B), (R, B+900)], [(R, B), (R-tray, B+900)],
            outline(X, B+135, X+basin, B+685), ellipse(X+basin//2, B+410, basin//3, 185),
        ]
    dimensions = [
        (0, 0, W, a//2, a//2), (1, 0, H, a//2, a//2),
        (0, a, R, a+220, a+220), (0, s0, s1, a+85, a),
        (0, hinge, end, N-195, N), (1, lower, upper, X+125, X),
        (0, k0, k0+1100, N-60, N), (0, b0, b0+600, N-190, N),
        (0, a, K, N-735, N-735), (0, K, P, E+65, E+65),
        (0, X, R, B+965, B+965), (1, B, N, R-680, R-680),
        (1, E, N, K+80, K+80), (1, L, N, K-110, K-110),
        (1, a, Y, bed-280, bed-280),
    ]
    plan = dict(kind="studio", width=W/1000, depth=H/1000, envelope=envelope, area=_hundredths(actual)/100,
                requested_area=sum(wants.values())/1e6, outdoor=0, entrance=main, door=door, south_window=south,
                threshold_area=(door+100)*t/1e6, internal_area=iw*ih/1e6, cells=cells,
                geometry=dict(walls=walls, partitions=partitions, doors=doors, windows=windows,
                              limits=limits, fixtures=fixtures, sanitary=sanitary),
                dimensions=dimensions, north=(P-425, N-125), stamp=((K+P)//2, (E+Y)//2))
    if detailed:
        from plan_geometry import add_limits
        # Keep legacy exports byte-compatible by adding the audit model only
        # to new studies. A second opening gives the sleeping area its own bay.
        lft, rgt = bed+100, bed+1300
        if lft <= s1+100:
            bad("Trumeau insuffisant côté nuit.", "Insufficient pier near the bed.")
        walls[3:4] = [rect(s1, 0, lft, a), rect(rgt, 0, W, a)]
        for z in (a//4, a//2, a-a//4):
            windows.append([(lft, z), (rgt, z)])
        for x in (lft+30, rgt-30, (lft+rgt)//2):
            windows.append([(x, a//4), (x, a-a//4)])
        dimensions.append((0, lft, rgt, a+85, a))
    if detailed or sheet_metadata:
        from plan_geometry import opening
        plan["openings"] = [
            opening("door", 1, 0, [hinge-50, N, end+50, H], main, [(hinge, N)]+doors[3]),
            opening("door", 1, 4, [P, lower-50, X, upper+50], door, sliding=True),
            opening("window", 2, 0, [s0, 0, s1, a]),
            *([opening("window", 2, 0, [lft, 0, rgt, a])] if detailed else []),
            opening("window", 3, 0, [k0, N, k0+1100, H]),
            opening("window", 4, 0, [b0, N, b0+600, H]),
        ]
        plan["objects"] = [dict(cell=cell, kind=kind, polygon=p) for cell, kind, p in (
            (2, "bed", fixtures[0]), (2, "wardrobe", fixtures[4]), (2, "sofa", fixtures[6]),
            (2, "table", fixtures[9]), (3, "counter", fixtures[10]), (3, "counter", fixtures[11]),
            (4, "shower", sanitary[0]), (4, "basin", sanitary[3]),
            (4, "toilet", rect(R-605, N-795, R, N-235)))]
    if detailed:
        from comfort import furnish_entrance
        furnish_entrance(plan, 1, studio=True)
        add_limits(plan)
    return plan
