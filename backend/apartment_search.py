"""Additional apartment distributions, measured in millimetres.

Enumerate façade use and band depths, not individual room widths. The master
solver fits all widths and accounts for every partition using integer areas.
Doorways use the common hall even when the façade bay projects beyond it.
"""
from itertools import product

from wc_clearance import minimum_depth as wc_depth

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
            # Keep the partition budget and ±5% area limits. Re-solve
            # the span after reserving the front square and folded leaves.
            minimum_depth = max(minimum_depth, wc_depth(door, t))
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


def alternatives(rows, private, iw, ih, t, door, *, through_living=False, lateral=False):
    """Offer CP-SAT a bounded shortlist across distinct distributions."""
    targets = {r["role"]: r["target"] for r in rows}
    main = max(900, door)
    divider = t if any(r.get("closed") for r in rows) else 0
    total = sum(r["target"] for r in rows)
    # Keep the original allowance for two-band bedroom layouts. Changing this
    # also changes the depth of the sanitary bay in existing CAD studies.
    classic = (not divider and sum(r["role"]=="bedroom" for r in private) >= 2
               and sum(r["role"]=="bath" for r in private)==1
               and not any(r["role"]=="office" or r.get("toilet") for r in private))
    scale = (min(1.047, max(.953, (iw*ih - t*len(private)*6000)/total)) if classic else
             min(1.045, max(.955, (iw*ih - t*len(private)*5800-divider*5500)/total)))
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
                if lateral:
                    # Stack the kitchen on top of a west-facing entrance. The
                    # entrance shares its southern edge with the private hall.
                    # The final width is a CP-SAT variable, not this estimate.
                    height = nd+t
                    eh = round(height*targets["entry"]/day_area)
                    kh = height-eh
                    if divider or eh < main+300 or kh < 1600 or cw*1.09 < nw+door:
                        continue
                    if abs(height*remaining-day_area) > .18*day_area:
                        continue
                    score = (abs(height*remaining-day_area*scale)/height + abs(cw-nw-door)
                             + 1.4*abs(ch-1050) + .1*(south[2]+north[2])
                             + 1200*sum(r.get("master", False) for r in bands[1]))
                    params = (sides, sd, nd, ch, kh, scale, south[0]+north[0], len(bands[0]), eh)
                    direct.setdefault(sides, []).append((score, params))
                    continue
                # Give the private hall a direct connection to the entry.
                # Fit the entry to its own depth, either flush with the head
                # of the corridor or sharing a doorway width of its short side.
                for extra in (() if through_living else (0, door)):
                    if (not extra and cw*1.09 < nw+door) or (extra and abs(cw-nw) > cw*.09):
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
                    score = (abs(cw-nw-(0 if extra else door))+.25*abs(cw-sw)
                             +.1*(south[2]+north[2])+1.4*abs(ch-1050)
                             +.17*abs(kh-2400)+1200*sum(r.get("master", False) for r in bands[1]))
                    # Retain an adequate landing in front of short wet bays.
                    if classic and any(r["role"] == "wc" for r in bands[1]):
                        score += max(0, main+1000-nd)
                    params = (sides, sd, nd, ch, kh, scale, south[0]+north[0], len(bands[0]), eh)
                    direct.setdefault(sides, []).append((score, params))
                if not through_living:
                    continue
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
    if not through_living:
        # Explore distinct assignments before refining one. On shallow sites
        # a single band depth can survive. Small worktop-depth changes give
        # the solver further width choices within the same exact area bounds.
        choices = []
        for family in direct.values():
            # Let a narrow frontage use the entire existing budget. A run of
            # near-miss depths should not hide a valid jamb further down.
            for index, (cost, params) in enumerate(sorted(family, key=lambda p: p[0])[:32]):
                choices.append((index, cost, params))
        ranked = sorted(choices, key=lambda p: p[:2])
        # Keep two different partition options for the principal bedroom.
        # Sharing its long wall with another large bedroom gives the designer
        # a reversible area transfer without disturbing the landing.
        if not lateral and ranked and any(r.get("master") for r in private):
            def neighbour(item):
                _, _, params = item
                data, cut = params[6:8]
                for band in (data[:cut], data[cut:]):
                    for left, right in zip(band, band[1:]):
                        if left[0].get("master") and right[0]["role"] == "bedroom":
                            return right[0]["target"]
                return 0
            # In a head-on entrance a clear 1.5 m landing, an 800 mm
            # cupboard approach and the door sweep can share the return.
            # Prefer a bay that keeps those areas separate if one exists.
            def reserve(item):
                params = item[2]
                depth = params[-1]
                return (depth == params[2]+t and depth >= 1500+800+main
                        and targets["entry"]*scale/depth >= 1450)
            family = [(0, cost, params) for options in direct.values() for cost, params in options]
            paired = max(family, key=lambda x: (neighbour(x), reserve(x), -x[1]))
            if neighbour(paired) > neighbour(ranked[0]):
                ranked = [item for item in ranked if item[2] != paired[2]]
                ranked.insert(1, paired)
        for _, _, params in ranked[:32]:
            yield params
        if not lateral and len(ranked) < 5:
            for offset in (-30, 30, -50, 50):
                for _, _, params in ranked:
                    _, _, nd, ch, kh, *_ = params
                    if (max(main+150, door+650 if divider else 1250) <= kh+offset <=
                            min(nd+t+ch-divider-50, ih-2500-divider)):
                        yield params[:4]+(kh+offset,)+params[5:]
        return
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
    options.sort(key=lambda p: p[:2])
    for _, _, params in options[:32]:
        yield params
