"""Constrained single-storey layouts. All CP-SAT lengths in mm, areas in mm².

Enumerate coarse depths and façade assignments, then solve the actual spans
jointly. The open living room receives the exact residual, including recesses
next to short sanitary cells. Door thresholds belong to the wall footprint.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from itertools import product
import re

from studio_plan import folded

_work = ContextVar("layout_work", default=None)


@contextmanager
def spatial_work():
    """Request-local CP-SAT diagnostics, including bounded unknown outcomes."""
    counts = dict(solved=0, infeasible=0, interrupted=0)
    token = _work.set(counts)
    try:
        yield counts
    finally:
        _work.reset(token)


PATTERNS = {
    "bedroom": r"(?:chambre|bedroom|master bedroom|primary bedroom)",
    "bath": r"(?:salle de bains?|salle d['’ ]eau|salle de douche|sdb|sde|bathroom|shower room)",
    "entry": r"(?:entree|hall|entry|entrance|foyer)",
    "corridor": r"(?:degagement|couloir|circulation|hallway|corridor)",
    "kitchen": r"(?:cuisine|kitchenette|(?:closed|enclosed|separate) kitchen|open[- ](?:plan )?kitchen|kitchen)",
    "office": r"(?:bureau|office|home office|study)",
    "living": r"(?:sejour|salon|piece de vie|living room|lounge|living area|living)",
    "wc": r"(?:wc|toilettes?|water closet)",
}


def expand(rooms):
    result = []
    for row in rooms:
        name = folded(row["name"])
        role = next((key for key, pattern in PATTERNS.items() if re.match(pattern+r"\b", name)), "other")
        for i in range(row["count"]):
            result.append(dict(number=len(result)+1, name=row["name"]+(f" {i+1}" if row["count"] > 1 else ""),
                               role=role, group=row["group"], master=bool(re.search("parental|master|primary", name)),
                               requested=float(row["area"]), target=round(float(row["area"])*1e6)))
            if role == "kitchen" and re.search(r"\b(?:fermee|separee|closed|enclosed|separate)\b", name):
                result[-1]["closed"] = True
            if role == "bath" and re.search(r"\b(?:avec|with)\s+(?:wc|toilettes?|toilet)\b", name):
                result[-1]["toilet"] = True
    return result


def _options(rows, iw, ih, t, door):
    private = [r for r in rows if r["role"] in ("bedroom", "bath", "wc")]
    total = sum(r["target"] for r in rows)
    target = {r["role"]: r["target"] for r in rows}
    # Seed with an approximate wall take-off. The exact areas are constrained below.
    scale = min(1.047, max(.953, (iw*ih - t*len(private)*6000)/total))
    main = max(900, door)
    group = target["kitchen"]+target["entry"]
    for sides in product((0, 1), repeat=len(private)):
        # A short WC along the northern edge would leave an enclosed pocket
        # between the entry and the bedrooms. Keep the recess open to the south.
        if len(set(sides)) < 2 or any(s and r["role"] == "wc" for r, s in zip(private, sides)):
            continue
        # Bedrooms on the perimeter, sanitary core towards the day area.
        bands = [sorted([r for r, v in zip(private, sides) if v == s],
                        key=lambda r: (("bedroom", "bath", "wc").index(r["role"]), -r["target"])) for s in range(2)]
        for ch in range(max(950, door+50), 1501, 50):
            cw = target["corridor"]*scale/ch
            if cw > iw-2200:
                continue
            for sd in range(2350, min(ih-2*t-ch-2100, 5101), 50):
                nd = ih-2*t-ch-sd
                if nd > 5100:
                    continue
                data, spans, shape_cost = [], [], 0
                for band, depth in zip(bands, (sd, nd)):
                    span = 0
                    for r in band:
                        role, area = r["role"], r["target"]
                        if role == "wc":
                            d = min(depth, max(door+800, min(2100, round(area*scale/max(1100, door+200)))))
                            minimum = door+180
                        elif role == "bath":
                            d, minimum = depth, max(1460, door+200)
                        else:
                            d, minimum = depth, max(2550, door+1600)
                            if d < 2850:
                                break
                        low = max(minimum, (95*area+100*d-1)//(100*d))
                        high = (105*area)//(100*d)
                        if low > high:
                            break
                        ideal = max(low, min(high, round(area*scale/d)))
                        span += ideal + t
                        data.append((r, d, low, high, ideal))
                        shape_cost += abs(d-ideal) if role == "bedroom" else 0
                    spans.append(span)
                if len(data) != len(private):
                    continue
                sw, nw = spans
                remaining = iw-nw
                if max(spans) > cw*1.09 or remaining < 2900 or sw > iw-2750:
                    continue
                day = round(group*scale/remaining)
                if not main+190 <= day <= nd+t+80 or remaining*target["entry"]/group < main+170:
                    continue
                if not (1800 <= remaining*target["kitchen"]/group):
                    continue
                rank = (abs(max(spans)-cw) + .27*abs(sw-nw) + .12*shape_cost
                        + .3*abs(ch-1100) + .18*abs(day-2600)
                        + 1000*sum(r["master"] for r in bands[1]))
                yield rank, (sides, sd, nd, ch, day, scale, data, len(bands[0]))


def _solve(params, rows, iw, ih, t, door, *, adaptive=False, lateral=False):
    from ortools.sat.python import cp_model
    _, sd, nd, ch, day, scale, data, cut, *landing = params
    eh = landing[0] if landing else day
    target = {r["role"]: r["target"] for r in rows}
    model = cp_model.CpModel()
    costs, widths, closed, walls = [], [], [], []

    def aim(expr, ideal, weight):
        error = model.new_int_var(0, iw*ih, "deviation")
        model.add_abs_equality(error, expr-round(ideal))
        costs.append(weight*error)

    for room, depth, low, high, ideal in data:
        x = model.new_int_var(low, high, "width_"+str(room["number"]))
        widths.append(x)
        aim(x, ideal, 12)
        if landing and room["role"] == "bath" and not room.get("toilet") and depth >= door+1550:
            # Prefer enough frontage to retain a bathroom window when moving
            # the hall. Tray + dry pier + minimum bay + end return (mm).
            frontage = 850 + 300 + 350 + 100
            deficit = model.new_int_var(0, frontage, "bath_frontage_shortfall")
            model.add(deficit >= frontage-x)
            costs.append(5*depth*deficit)
        if landing and room["role"] == "bedroom":
            # Keep headroom for later private partition movements. A room
            # right on the lower bound cannot donate any of its footprint.
            shortfall = model.new_int_var(0, iw*ih, "bedroom_reserve")
            model.add(shortfall >= round(room["target"]*min(scale, .975))-x*depth)
            costs.append(2*shortfall)
        closed.append(x*depth)
        walls.append(t*(depth+x+t) + (t*(x+t) if room["role"] == "wc" and depth < (sd if len(widths) <= cut else nd) else 0))
    sw = sum(widths[:cut])+cut*t
    nw = sum(widths[cut:])+(len(widths)-cut)*t
    cw = model.new_int_var(1100, iw-2150, "corridor_length")
    kitchen_wall = t if any(r.get("closed") for r in rows) else 0
    if adaptive:
        # Only the doorway needs frontage on the hall. The adjoining bay
        # can extend past its mouth, leaving an open alcove to the living area.
        for count, edge in ((cut, sw), (len(data), nw)):
            last = count-1
            room = data[last][0]
            side = 1260 if room["role"] == "bedroom" else (500 if room.get("toilet") else 60)
            model.add(cw >= edge-widths[last]+door+100+side)
            loss = model.new_int_var(0, iw, "hall_recess")
            model.add(loss >= edge-cw)
            costs.append(25*loss)
        model.add(sw <= iw-2450)
        if landing:
            if lateral or eh == nd+t:
                model.add(cw >= nw+door)
            else:
                model.add(cw == nw)
        elif day > nd+t:
            model.add(cw <= nw)
    else:
        model.add(cw >= sw)
        model.add(cw >= nw)
        model.add(sw <= iw-2750)
        model.add(day <= nd+t)
    model.add(day >= max(900, door)+150)
    if lateral:
        ew = kw = iw-nw
    else:
        ew = model.new_int_var(max(900, door)+200, iw, "entry_width")
        kw = iw-nw-ew-kitchen_wall
    min_kw = max(1800, door+950) if kitchen_wall else 1800
    model.add(kw >= min_kw)
    if landing:
        if day+kitchen_wall > nd+t:
            model.add(cw <= nw+ew)
    if kitchen_wall:
        if not landing and day > nd:
            # A corridor projecting under the entry cannot lie across the
            # south kitchen wall, or leave an enclosed sliver above it.
            model.add(cw <= nw if day < nd+t else cw <= nw+ew)
        if day+800 > nd+ch:
            # The kitchen return would pinch the route towards the living
            # room. Leave a full landing to the right of the return instead.
            model.add(sw+800 <= nw+ew)
    area = {"entry": ew*eh, "kitchen": kw*day, "corridor": cw*ch}
    area["living"] = (iw*ih-sum(closed)-sum(walls)-sum(area.values())
                      - kitchen_wall*(day+kw+kitchen_wall))
    for key, val in area.items():
        a = target[key]
        model.add(val*100 >= 95*a)
        model.add(val*100 <= 105*a)
        aim(val, a*scale, 1)
    # Balance single-room deviations and keep travel along the corridor short.
    model.minimize(sum(costs)+cw*2)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    # At the upper area clamp, CP-SAT presolve can spend most of its time
    # reducing almost saturated integer equalities before the first branch.
    # Solve this small width model directly. Keep every constraint, objective,
    # deterministic search budget and post-solve geometry check unchanged.
    if adaptive and scale >= 1.045:
        solver.parameters.cp_model_presolve = False
    solver.parameters.max_deterministic_time = .016
    status = solver.solve(model)
    success = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    counts = _work.get()
    if counts is not None:
        if status == cp_model.MODEL_INVALID:
            raise ValueError("Invalid spatial constraint model")
        counts["solved" if success else "infeasible" if status == cp_model.INFEASIBLE else "interrupted"] += 1
    if not success:
        return None
    spans = [(r["number"], solver.value(x), d) for (r, d, *_), x in zip(data, widths)]
    result = dict(south=spans[:cut], north=spans[cut:], sd=sd, nd=nd, ch=ch, cw=solver.value(cw),
                  ew=solver.value(ew), kw=solver.value(kw), day=day)
    if landing:
        result['entry_depth'] = eh
    if lateral:
        result["lateral"] = True
    return result


def _basic(rows, private):
    return (len(private) <= 6 and sum(r["role"] == "bath" for r in private) == 1 and
            not any(r.get("closed") or r.get("toilet") or r["role"] == "office" for r in rows))


def living_possible(rows, size):
    """Preflight only. A surviving parameter family is not a verified plan.

    Stop at coarse feasibility bounds, before CP-SAT or drawing. This allows
    the caller to ask before even attempting a route through the day room.
    """
    from apartment_search import alternatives

    w, h, a, t, door = size
    iw, ih = w-2*a, h-2*a
    private = [r for r in rows if r["role"] in ("bedroom", "office", "bath", "wc")]
    if _basic(rows, private) and next(_options(rows, iw, ih, t, door), None) is not None:
        return True
    options = alternatives(rows, private, iw, ih, t, door, through_living=True)
    return next(options, None) is not None


def layouts(rows, size, *, allow_living=False, lateral=False):
    """Search a single family per call. The default requires a private landing.

    A separate, explicitly authorised pass may use the historic day-room
    layouts. Never spend the initial candidate budget on those alternatives.
    """
    w, h, a, t, door = size
    iw, ih = w-2*a, h-2*a
    private = [r for r in rows if r["role"] in ("bedroom", "office", "bath", "wc")]
    if not allow_living:
        if lateral:
            from side_entry import axial
            # Prefer a straight hall with the kitchen beside the lounge.
            # If the two day rooms need not touch, also try a side landing
            # between them. That layout still keeps the night route private.
            yield from axial(rows, private, iw, ih, t, door)
            kitchen = next(r for r in rows if r["role"] == "kitchen")
            if not kitchen.get("open_kitchen") and not re.search(
                    r"\b(?:ouverte|open)\b", folded(kitchen["name"])):
                yield from _adaptive(rows, private, iw, ih, t, door, lateral=True)
        else:
            yield from _adaptive(rows, private, iw, ih, t, door)
        return
    basic = _basic(rows, private)
    compact = sum(r["role"] == "bedroom" for r in private) == 1
    if compact or not basic:
        yield from _adaptive(rows, private, iw, ih, t, door, through_living=True)
        if not basic:
            return
    options = sorted(_options(rows, iw, ih, t, door), key=lambda item: item[0])
    # Prioritise distinct distributions over barely different room dimensions.
    seen, schedule = set(), []
    for _, params in options:
        family = params[0]
        if family not in seen:
            schedule.append(params)
            seen.add(family)
    schedule += [opt for _, opt in options[:24] if opt not in schedule]
    yielded = 0
    for params in schedule[:32]:
        solution = _solve(params, rows, iw, ih, t, door)
        if solution is not None:
            yielded += 1
            yield solution
    if yielded < 3 and not compact:
        yield from _adaptive(rows, private, iw, ih, t, door, through_living=True)


def _adaptive(rows, private, iw, ih, t, door, *, through_living=False, lateral=False):
    from apartment_search import alternatives
    for params in alternatives(rows, private, iw, ih, t, door,
                               through_living=through_living, lateral=lateral):
        solution = _solve(params, rows, iw, ih, t, door, adaptive=True, lateral=lateral)
        if solution is not None:
            yield solution


def rejection(rows, size, lang="fr"):
    """Explain the first provable bound for this solver, never project feasibility."""
    from apartment_search import minimum

    def tr(fr, en):
        return fr if lang == "fr" else en

    def metres(n):
        value = f"{n:.2f}"
        return value.replace(".", ",") if lang == "fr" else value

    w, h, a, t, door = size
    iw, ih = w-2*a, h-2*a
    private = [r for r in rows if r["role"] in ("bedroom", "office", "wc", "bath")]
    reserved = 0
    for r in private:
        width, depth = minimum(r, door)
        if r["target"]*105 < width*depth*100:
            dims = f"{metres(width/1000)} × {metres(depth/1000)} m"
            return (tr(f"{r['name']} ne reçoit pas le mobilier et la porte de cette famille de plans.",
                       f"{r['name']} cannot fit the furniture and door in this layout family."),
                    tr(f"Prévoir une zone utile d’au moins {dims} pour ce module ou revoir son équipement.",
                       f"Allow at least {dims} of clear floor for this module or revise the fittings."))
        reserved += t*(width+depth+t)
    if any(r.get("closed") for r in rows):
        reserved += t*(max(1800, door+950)+max(max(900, door)+150, door+650)+t)
    target = sum(r["target"] for r in rows)
    if iw*ih < target*.95+reserved:
        wall_area = metres(reserved/1e6)
        usable = metres((iw*ih-reserved)/1e6)
        return (tr(f"Ces implantations réservent au moins {wall_area} m² aux cloisons et seuils.",
                   f"These layouts reserve at least {wall_area} m² for partitions and thresholds."),
                tr(f"Il reste au plus {usable} m² utiles. Augmenter l’emprise ou réduire les surfaces.",
                   f"At most {usable} m² remain usable. Enlarge the envelope or reduce room areas."))
    hall = next((r for r in rows if r["role"] == "corridor"), None)
    if hall:
        length = hall["target"]*1.05/door
        required = ((len(private)+1)//2)*(door+100+t)
        if length < required:
            return (tr(f"Le dégagement offre au plus {metres(length/1000)} m de longueur pour ces accès.",
                       f"The hall can be at most {metres(length/1000)} m long for these doors."),
                    tr(f"Il faut au moins {metres(required/1000)} m sur la façade de dégagement la plus chargée.",
                       f"At least {metres(required/1000)} m is needed on the busier hall side."))
    inner = f"{metres(iw/1000)} × {metres(ih/1000)} m"
    return (tr(f"Aucun agencement vérifié dans les deux bandes desservies par le dégagement ({inner} intérieurs).",
               f"No verified two-band layout with a shared hall in the {inner} interior."),
            tr("Étudier une autre proportion d’enveloppe ou déplacer le dégagement. La recherche est limitée à ces implantations.",
               "Try another envelope aspect ratio or hall location. The search is limited to these layouts."))
