"""Additional apartment distributions, measured in millimetres.

Enumerate façade use and band depths, not individual room widths. The master
solver fits all widths and accounts for every partition using integer areas.
Doorways use the common hall even when the façade bay projects beyond it.
"""
from itertools import product

_ORDER = ("bedroom", "office", "bath", "wc")


def minimum(room, door):
    """Smallest bay with the current furniture, in local frontage/depth order."""
    role = room["role"]
    if role == "bedroom":
        return max(2550, door+1600), 2850
    if role == "office":
        return max(1700, door+800), max(2150, door+1350)
    if role == "bath":
        if room.get("toilet"):
            return max(1850, door+750), max(2100, door+880)
        return max(1480, door+250), max(1550, door+850)
    return door+175, door+700


def _bands(private, door, t, iw, ih):
    """Remove symmetric assignments of interchangeable rooms before searching."""
    ordered = sorted(private, key=lambda r: (_ORDER.index(r["role"]), -r["target"]))
    seen = set()
    for sides in product((0, 1), repeat=len(ordered)):
        if not any(sides) or all(sides):
            continue
        bands = [[r for r, side in zip(ordered, sides) if side == k] for k in (0, 1)]
        key = tuple(tuple((r["role"], r["target"], bool(r.get("master")), bool(r.get("toilet")))
                          for r in band) for band in bands)
        if key in seen:
            continue
        seen.add(key)
        limits = [tuple(minimum(r, door) for r in band) for band in bands]
        if any(sum(x+t for x, _ in band) > iw-reserve
               for band, reserve in zip(limits, (2450, 1800+max(900, door)+200))):
            continue
        depths = [max(d for _, d in band) for band in limits]
        if sum(depths)+2*t+door > ih:
            continue
        yield sides, bands, limits, depths


def _span(band, limits, depth, north, scale, door, t):
    span = shape = 0
    data = []
    for room, (minimum_width, minimum_depth) in zip(band, limits):
        role, area = room["role"], room["target"]
        d = depth
        if role == "wc" and not north:
            # A short south WC leaves a usable recess open towards the day
            # room. A short north WC would leave an inaccessible pocket.
            d = min(depth, max(minimum_depth, min(2100, round(area*scale/max(1100, door+200)))))
            if 0 < depth-d <= t:
                d = depth
        low = max(minimum_width, (95*area+100*d-1)//(100*d))
        high = 105*area//(100*d)
        if low > high:
            return None
        ideal = max(low, min(high, round(area*scale/d)))
        span += ideal+t
        if role in ("bedroom", "office"):
            shape += abs(d-ideal)
        data.append((room, d, low, high, ideal))
    return data, span, shape


def alternatives(rows, private, iw, ih, t, door):
    """Offer CP-SAT a bounded shortlist across distinct distributions."""
    targets = {r["role"]: r["target"] for r in rows}
    main = max(900, door)
    divider = t if any(r.get("closed") for r in rows) else 0
    total = sum(r["target"] for r in rows)
    scale = min(1.045, max(.955, (iw*ih - t*len(private)*5800-divider*5500)/total))
    day_area = targets["kitchen"]+targets["entry"]
    families, direct = {}, {}
    for sides, bands, limits, (smin, nmin) in _bands(private, door, t, iw, ih):
        cache = [{}, {}]

        def band(k, depth):
            if depth not in cache[k]:
                cache[k][depth] = _span(bands[k], limits[k], depth, k, scale, door, t)
            return cache[k][depth]

        # Use slimmest admissible halls only when needed. Keep the unrounded
        # remainder of the envelope in the north band even for odd dimensions.
        for ch in range(door, min(1550, ih-2*t-smin-nmin)+1, 50):
            cw = targets["corridor"]*scale/ch
            if not 1020 <= cw <= iw-1950:
                continue
            for sd in range(max(smin, ih-2*t-ch-5700), min(5800, ih-2*t-ch-nmin)+1, 50):
                nd = ih-2*t-ch-sd
                south, north = band(0, sd), band(1, nd)
                if not south or not north:
                    continue
                sw, nw = south[1], north[1]
                remaining = iw-nw-divider
                if remaining < main+1850 or sw > iw-2180:
                    continue
                if max(b[1]-b[0][-1][-1]+door+160 for b in (south, north)) > 1.105*cw:
                    continue
                low = max(main+150, door+650 if divider else 1250)
                high = min(nd+t+ch-divider-50, ih-2500-divider)
                # Give the private hall a direct connection to the entry.
                # Fit the entry to its own depth, either flush with the head
                # of the corridor or sharing 800 mm of its short side.
                for extra in (0, 800):
                    if (not extra and cw*1.09 < nw+800) or (extra and abs(cw-nw) > cw*.09):
                        continue
                    eh = nd+t+extra
                    ew = targets["entry"]*scale/eh
                    kw = remaining-ew
                    if 105*targets["entry"] < 100*(main+200)*eh or kw < 1680:
                        continue
                    kh = round(targets["kitchen"]*scale/kw)
                    if not low <= kh <= high:
                        continue
                    if divider and kh+800 > nd+ch and sw+800 > nw+ew:
                        continue
                    score = (abs(cw-nw-(0 if extra else 800))+.25*abs(cw-sw)
                             +.1*(south[2]+north[2])+1.4*abs(ch-1050)
                             +.17*abs(kh-2400)+1200*sum(r.get("master", False) for r in bands[1]))
                    params = (sides, sd, nd, ch, kh, scale, south[0]+north[0], len(bands[0]), eh)
                    direct.setdefault(sides, []).append((score, params))
                high = min(high, 105*targets["entry"]//(100*(main+200)))
                if high < low:
                    continue
                ideal = round(day_area*scale/remaining)
                day = min(high, max(low, ideal))
                if day > nd+t and cw > nw:
                    day = nd+t
                if divider and nd < day < nd+t:
                    day = nd
                if divider and day+800 > nd+ch and day-(nd+ch-800) < .06*ideal:
                    day = min(nd, nd+ch-800)
                if day < low or abs(day-ideal) > ideal*.105:
                    continue
                rank = (abs(max(sw, nw)-cw) + .21*abs(sw-nw) + .1*(south[2]+north[2])
                        + 1.4*abs(ch-1050) + 1.7*abs(day-ideal) + .17*abs(day-2450)
                        + 1200*sum(r.get("master", False) for r in bands[1])
                        + .3*max(0, max(sw, nw)-cw))
                args = (sides, sd, nd, ch, day, scale, south[0]+north[0], len(bands[0]))
                families.setdefault(sides, []).append((rank, args))
    # At most 32 distinct solves. Alternate assignments before refining room
    # dimensions and skip close neighbours within one family on the first pass.
    options = []
    for family in families.values():
        selected = []
        for score, args in sorted(family, key=lambda p: p[0]):
            if any(abs(old[1]-args[1])+abs(old[2]-args[2]) < 180 for old in selected):
                continue
            options.append((len(selected), score, args))
            selected.append(args)
            if len(selected) == 6:
                break
        for score, args in sorted(family, key=lambda p: p[0])[:8]:
            if args not in selected:
                options.append((6, score, args))
    # Keep a budget for both direct and through-living-room approaches.
    direct_options = []
    for family in direct.values():
        for index, (cost, params) in enumerate(sorted(family, key=lambda p: p[0])[:4]):
            direct_options.append((index, cost, params))
    direct_options.sort(key=lambda p: p[:2])
    options.sort(key=lambda p: p[:2])
    budget = min(12, len(direct_options))
    for _, _, params in direct_options[:budget]:
        yield params
    for _, _, params in options[:32-budget]:
        yield params
