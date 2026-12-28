"""Independent parametric stair studies. Model units are millimetres.

Every projected tread is bounded by two consecutive risers. The arrival is
the last riser, never an additional tread. No local rule is asserted here.
"""
from dataclasses import dataclass
from math import atan2, ceil, cos, degrees, dist, floor, pi, sin

from shapely import LineString, Point, Polygon, box, union_all


# Explicit SMK study assumptions. These are not compliance thresholds.
MIN_RISE, MAX_RISE = 140, 185
MIN_INSIDE = 70  # minimum nominal going at the tightest curved string, mm
KINDS = ("straight", "l", "u", "winder", "spiral")


def _rect(x, y, right, top):
    return [(x, y), (right, y), (right, top), (x, top)]


def _step(polygon, nose, label, walk, landing=False):
    return dict(polygon=polygon, nose=nose, label=label, walk=walk, landing=landing)


def _forward(w, g, count, offset=0):
    for i in range(count):
        y = offset+i*g
        yield _step(_rect(0, y, w, y+g), [(0, y), (w, y)],
                    (w*.23, y+g/2), [(w/2, y), (w/2, y+g)])


def _across(w, g, count, x0, y):
    for i in range(count):
        x = x0+i*g
        yield _step(_rect(x, y, x+g, y+w), [(x, y+w), (x, y)],
                    (x+g/2, y+w*.77), [(x, y+w/2), (x+g, y+w/2)])


def _ell(w, g, first, last, landing):
    y = first*g
    top = y+landing
    right = landing+last*g
    steps = list(_forward(w, g, first))
    steps.append(_step(_rect(0, y, landing, top), [(0, y), (w, y)],
                       (w*.23, top-w*.23), [(w/2, y), (w/2, top-w/2), (landing, top-w/2)], True))
    steps.extend(_across(w, g, last, landing, top-w))
    return steps, [(right, top), (right, top-w)]


def _dogleg(w, g, first, last, landing, gap):
    """Equal top and bottom travel when even. Set back the short run when odd."""
    right = 2*w + gap
    y = last*g
    steps = list(_forward(w, g, first, y-first*g))
    steps.append(_step(_rect(0, y, right, y+landing), [(0, y), (w, y)],
                       (right/2, y+.78*landing),
                       [(w/2, y), (w/2, y+landing/2),
                        (right-w/2, y+landing/2), (right-w/2, y)], True))
    for i in range(last):
        v = y-i*g
        steps.append(_step(_rect(right-w, v-g, right, v), [(right, v), (right-w, v)],
                           (right-w*.23, v-g/2), [(right-w/2, v), (right-w/2, v-g)]))
    return steps, [(right, 0), (right-w, 0)]


@dataclass(frozen=True)
class _Bend:
    """Two tangent straight runs and an annular sector. Angles clockwise from west."""
    cx: float
    cy: float
    angle: float

    def point(self, r, s):
        if s <= 0:
            return self.cx-r, self.cy+s
        if s >= self.angle*r:
            v = s-self.angle*r
            return (self.cx-r*cos(self.angle)+v*sin(self.angle),
                    self.cy+r*sin(self.angle)+v*cos(self.angle))
        return self.cx-r*cos(s/r), self.cy+r*sin(s/r)

    def rail(self, r, start, stop):
        # Keep tangent stations and arc extrema. Sample each curved part to
        # <= 1.5 degrees. This bounds the chord/arc difference to <0.012 mm
        # for a 400 mm going. Consecutive polygons share identical corners.
        values = [start]
        a, b = max(0., start/r), min(self.angle, stop/r)
        if a < b:
            if start < 0:
                values.append(0.)
            divisions = ceil((b-a)*120/pi)
            values.extend((a+(b-a)*j/divisions)*r for j in range(1, divisions))
            values.extend(t*r for t in (pi/2, pi, 3*pi/2) if a < t < b)
            if stop > self.angle*r:
                values.append(self.angle*r)
        values.append(stop)
        points = []
        for v in sorted(values):
            p = self.point(r, v)
            if not points or dist(points[-1], p) > .00001:
                points.append(p)
        return points


def _station(j, count, g, radius, r, balance):
    """Station along one string of the riser through walking station j*g.

    For the balanced quarter-turn we spread the change in inside going onto
    the two neighbouring straight treads. Rotate the riser at the walking
    point, never move that point. Its two ends are obtained by intersecting
    the same line with the strings, not two independent approximations.
    """
    angle = count*g/radius
    if not balance:
        return r*(j*g/radius)
    # Five-point smoothing of the nominal inner lengths. At the tangency,
    # pull back by 6/16 of the length lost on the inner arc, one step away
    # by 1/16. The exit transition is the reflection of the entrance.
    def taper(i):
        return (6 if not i else 1 if abs(i) == 1 else 0) / 16

    skew = (taper(j-count)-taper(j))*g/radius
    if j < 0 or (j == 0 and r < radius):
        return j*g + skew*(radius-r)
    if j > count or (j == count and r < radius):
        return angle*r + (j-count)*g + skew*(radius-r)
    # Intersection with the circular part of the string.
    t = (radius - (r*r-skew**2*(radius**2-r*r))**.5)/(1+skew**2)
    return r*(j*g/radius+atan2(skew*t, radius-t))


def _curved(w, g, first, count, last, radius, balance):
    outer, inner = radius+w/2, radius-w/2
    bend = _Bend(outer, first*g if balance else outer, count*g/radius)
    steps = []
    stations = [[_station(j, count, g, radius, r, balance) for r in (outer, inner)]
                for j in range(-first, count+last+1)]
    for j, (before, after) in enumerate(zip(stations, stations[1:]), -first):
        outside = bend.rail(outer, before[0], after[0])
        inside = bend.rail(inner, before[1], after[1])
        walk = bend.rail(radius, j*g, (j+1)*g)
        label_radius = radius+w*.27
        if j < 0:
            station = (j+.5)*g
        elif j >= count:
            station = bend.angle*label_radius+(j+.5-count)*g
        else:
            station = (j+.5)*g/radius*label_radius
        label = bend.point(label_radius, station)
        steps.append(_step(outside+inside[::-1], [outside[0], inside[0]], label, walk))
    return steps, [outside[-1], inside[-1]]


@dataclass(frozen=True)
class _Fit:
    n: int
    width: float
    depth: float
    first: int = 0
    last: int = 0
    bend: int = 0
    radius: float = 0
    landing: int = 0


def _candidates(kind, n, w, g, gap, landing):
    # A landing itself is one tread at mid-height, hence n-2 regular goings.
    if kind == "straight":
        yield _Fit(n, w, (n-1)*g)
    elif kind == "u":
        first = n//2-1
        last = n-2-first
        yield _Fit(n, 2*w+gap, last*g+landing, first, last, landing=landing)
    elif kind == "l":
        for a in range(2, n-3):
            b = n-2-a
            yield _Fit(n, b*g+landing, a*g+landing, a, b, landing=landing)
    elif kind == "winder":
        # Annular centreline follows a quarter circle of integer goings.
        k = max(3, ceil(pi*w/(4*(g-MIN_INSIDE))))
        radius = 2*k*g/pi
        outside = radius+w/2
        for a in range(2, n-2-k):
            b = n-1-k-a
            yield _Fit(n, b*g+outside, a*g+outside, a, b, k, radius)
    elif kind == "spiral":
        # Use a larger central void when required. Full projected circle
        # reserved, at least two goings between the entry and exit rays.
        count = max(n+1, ceil(pi*(gap+w)/g), ceil(pi*w/(g-MIN_INSIDE)))
        radius = count*g/(2*pi)
        diameter = 2*radius+w
        yield _Fit(n, diameter, diameter, bend=n-1, radius=radius)


def _rank(kind, fit, s):
    # Preferences never override a failed fit, a riser or opening conflict.
    h = s["height"]/fit.n
    comfort = abs(2*h+s["going"]-630)/3 + abs(h-170)/3
    share = fit.width*fit.depth/(s["width"]*s["depth"])
    skew = abs(fit.first-fit.last)
    complexity = {"straight": 0, "l": 0, "u": 1, "winder": 5, "spiral": 9}[kind]
    if s.get("mode") == "balanced":
        return .8*comfort + 22*share + 2*skew + complexity
    return comfort + 3*share + 3*skew + complexity


def _layout(kind, fit, spec):
    w, g = spec["flight"], spec["going"]
    if kind == "straight":
        steps = list(_forward(w, g, fit.n-1))
        exit_line = [(0, fit.depth), (w, fit.depth)]
    elif kind == "l":
        steps, exit_line = _ell(w, g, fit.first, fit.last, fit.landing)
    elif kind == "u":
        steps, exit_line = _dogleg(w, g, fit.first, fit.last, fit.landing, spec["gap"])
    else:
        steps, exit_line = _curved(w, g, fit.first, fit.bend, fit.last, fit.radius,
                                   kind == "winder")

    def points(seq):
        return [(round(fit.width-x if spec.get("turn") == "left" else x, 6), round(y, 6))
                for x, y in seq]

    for i, step in enumerate(steps, 1):
        step.update(number=i, z=i*spec["height"]/fit.n)
        for key in ("nose", "walk", "polygon"):
            step[key] = points(step[key])
        step["label"], = points([step["label"]])
    return steps, points(exit_line)


def _checked(fit, steps, exit_line, g):
    areas = []
    bounds = box(-.00001, -.00001, fit.width+.00001, fit.depth+.00001)
    for i, step in enumerate(steps):
        shape, path = Polygon(step["polygon"]), LineString(step["walk"])
        next_nose = exit_line if i == len(steps)-1 else steps[i+1]["nose"]
        if (not shape.is_valid or not bounds.covers(shape) or not shape.contains(Point(step["label"]))
                or not shape.buffer(.00001).covers(path)
                or Point(step["walk"][0]).distance(LineString(step["nose"])) > .00001
                or Point(step["walk"][-1]).distance(LineString(next_nose)) > .00001
                or (not step["landing"] and abs(path.length-g) > .02)):
            return False
        areas.append(shape)
    return len(areas) == fit.n-1 and abs(sum(p.area for p in areas)-union_all(areas).area) < .01


def _reject(kind, reason):
    return dict(kind=kind, ok=False, reasons=[reason], notes=[])


def _compare_one(kind, spec, counts, tr):
    w, g, h, gap = (spec[k] for k in ("flight", "going", "height", "gap"))
    minimum = max(spec.get("landing") or 0, w)
    options = [f for n in counts for f in _candidates(kind, n, w, g, gap, minimum)]
    if not options:
        return _reject(kind, tr("Nombre de marches insuffisant pour équilibrer le tournant.",
                                "Not enough treads to balance the turn."))
    rw, rd = spec["width"], spec["depth"]

    def excess(f):
        return max(0, f.width-rw)+max(0, f.depth-rd)

    options.sort(key=lambda f: (excess(f), _rank(kind, f, spec)))
    best = options[0]
    if excess(best) > 0:
        reason = tr("Emprise candidate", "Candidate footprint")
        link = tr("pour", "for")
        return _reject(kind, f"{reason} {ceil(best.width)} × {ceil(best.depth)} mm "
                             f"{link} {rw} × {rd} mm.")
    reason = None
    for f in options:
        if excess(f):
            break
        ow, od = spec.get("opening_width"), spec.get("opening_depth")
        dx = max(0, (f.width-(ow or f.width))/2)
        dy = max(0, (f.depth-(od or f.depth))/2)
        opening = [dx, dy, f.width-dx, f.depth-dy]
        underside = h-spec["slab"]
        # In all non-circular projections the last tread reaches both an
        # outer X and an outer Y edge. A centred undersized opening covers
        # part of this tread. Do not build every partition just to reject it.
        if kind != "spiral" and (dx or dy):
            if not reason:
                reason = tr("Trémie centrée trop petite. Dalle au-dessus de la marche ",
                            "Centred opening too small. Slab over tread ")+str(f.n-1)+"."
            continue
        steps, edge = _layout(kind, f, spec)
        clear, critical = underside, [0, 0]
        distance = 0
        for step in steps:
            if any(x < dx-.00001 or x > f.width-dx+.00001 or
                   y < dy-.00001 or y > f.depth-dy+.00001 for x, y in step["polygon"]):
                clear = underside-step["z"]
                critical = [distance, step["z"]]
            distance += LineString(step["walk"]).length
        if clear < spec["clearance"]:
            if not reason:
                reason = tr("Échappée insuffisante sous dalle", "Insufficient slab clearance")
                reason += f" ({floor(clear)} < {spec['clearance']} mm)."
            continue
        if not _checked(f, steps, edge, g):
            if not reason:
                reason = tr("Tracé non vérifié. Revoir les dimensions.",
                            "Unverified drawing. Review the dimensions.")
            continue
        notes = []
        if not ow:
            notes.append(tr("Trémie entière supposée.", "Full opening assumed."))
        elif ow > f.width or od > f.depth:
            notes.append(tr("Trémie au-delà du dessin. Raccord d’arrivée à créer.",
                            "Opening extends beyond drawing. Design the exit connection."))
        notes.append(tr("Échappée sous dalle seule, hors poutres et étages superposés.",
                        "Slab clearance only, excluding beams and stacked storeys."))
        if kind == "spiral":
            notes.append(tr("Moins d’un tour. Appuis et palier d’arrivée à concevoir.",
                            "Less than one turn. Design supports and arrival landing."))
        if kind == "winder":
            notes.append(tr("Giron sur l’axe courbe. Collets à vérifier au détail.",
                            "Going along curved centreline. Verify inner ends in detail."))
        if kind not in ("u", "l") and spec.get("landing"):
            notes.append(tr("Aucun palier intermédiaire dans cette forme.",
                            "This shape has no intermediate landing."))
        if kind == "u" and f.first != f.last:
            notes.append(tr("Première volée reculée d’un giron.",
                            "First flight set back by one going."))
        rise = h/f.n
        return dict(kind=kind, ok=True, reasons=[], notes=notes, steps=steps, exit=edge,
                    width=round(f.width, 6), depth=round(f.depth, 6), height=h, risers=f.n,
                    rise=rise, going=g, pitch=degrees(atan2(rise, g)), flight=w,
                    clearance=round(clear, 6), critical=critical, opening=opening,
                    landing=f.landing, gap=(round(2*f.radius-w, 6) if kind == "spiral"
                                            else gap if kind == "u" else 0),
                    walk_length=distance, blondel=2*rise+g,
                    score=round(max(0, 100-_rank(kind, f, spec)), 2))
    return _reject(kind, reason or tr("Aucune répartition compatible.", "No matching partition."))


def compare(spec):
    """Compare all five geometries without changing the brief or claiming approval.

    The API validates the input bounds. The departure is always along +Y.
    Width and depth are independent constraints, never silently transposed.
    """
    def tr(fr, en):
        return en if spec.get("lang") == "en" else fr

    h, n = spec["height"], spec.get("risers")
    counts = [k for k in range(10, 43) if (n is None or k == n) and MIN_RISE <= h/k <= MAX_RISE]
    reason = None
    if not counts:
        reason = tr("Hauteur de marche hors hypothèse SMK (140 à 185 mm).",
                    "Riser outside SMK study range (140 to 185 mm).")
    elif (spec.get("opening_width") is None) != (spec.get("opening_depth") is None):
        reason = tr("Préciser les deux dimensions de la trémie.", "Enter both opening dimensions.")
    elif ((spec.get("opening_width") or 0) > spec["width"] or
          (spec.get("opening_depth") or 0) > spec["depth"]):
        reason = tr("La trémie dépasse la réservation.", "Opening exceeds available space.")
    elif h-spec["slab"] < spec["clearance"]:
        reason = tr("Échappée sous dalle au départ insuffisante",
                    "Insufficient approach clearance below slab")
        reason += f" ({h-spec['slab']} < {spec['clearance']} mm)."
    if reason:
        return [_reject(k, reason) for k in KINDS]
    rows = [_compare_one(k, spec, counts, tr) for k in KINDS]
    return sorted(rows, key=lambda r: (not r["ok"], -r.get("score", 0)))
