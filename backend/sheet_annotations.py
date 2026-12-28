"""Physical type sizes and shared placement for the three drawing formats.

All output coordinates are measured in model mm. Paper sizes are converted once
at the selected A3 scale. Placement only changes the *presentation* copy.
"""
from math import ceil

import numpy as np
from PIL import Image, ImageDraw
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely import LineString, Polygon, box, covers, get_parts, intersects, prepare, union_all
from shapely.ops import polylabel

from architecture_cad import denominator, step_labels


def _ink(plan):
    """Also honour archived models that only contain the symbol strokes."""
    shapes = [Polygon(o["polygon"]) for o in plan.get("objects", ())]
    shapes.extend(Polygon(o["swing"]) for o in plan.get("openings", ()) if o.get("swing"))
    for key in ("fixtures", "sanitary", "doors", "windows", "stair_treads", "stair_rails", "stair_route"):
        for path in plan["geometry"].get(key, ()):
            if len(path) > 3 and path[0] == path[-1] and Polygon(path).is_valid:
                shapes.append(Polygon(path))
            else:
                xs, ys = zip(*path)
                shapes.append(box(min(xs)-1, min(ys)-1, max(xs)+1, max(ys)+1))
    shapes.extend(box(x-96,y-70,x+96,y+70) for (x,y),_ in step_labels(plan))
    return union_all(shapes)


def _rect(x, y, w, h):
    return x-w/2, y-h/2, x+w/2, y+h/2


def _width(text, pt):
    # Allow for Arial font substitution in a CAD viewer, and for the PNG's
    # DejaVu Sans. DXF text heights are measured on the capitals.
    return 1.16 * stringWidth(text, "Helvetica-Bold", pt) / mm


def _fit(free, target, scale):
    """Find a clear rectangle on a 0.25 mm paper grid in a clipped room.

    Integral images allow an exhaustive search even for concave free regions.
    The final candidate is always checked against the exact vector boundary.
    """
    if free.is_empty:
        return lambda *_: None
    left, bottom, right, top = free.bounds
    step = scale/4
    width = ceil((right-left)/step)+3
    height = ceil((top-bottom)/step)+3
    image = Image.new("L", (width, height), 1)
    draw = ImageDraw.Draw(image)
    for part in get_parts(free):
        if part.geom_type != "Polygon":
            continue
        for i, ring in enumerate((part.exterior, *part.interiors)):
            pts = [(round((x-left)/step)+1, round((y-bottom)/step)+1) for x, y in ring.coords]
            draw.polygon(pts, 0 if i == 0 else 1)
            draw.line(pts, 1)
    table = np.asarray(image).cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32)

    def locate(w, h):
        a, b = ceil(w/step)+1, ceil(h/step)+1
        if a >= width or b >= height:
            return None
        count = table[b:, a:] - table[:-b, a:] - table[b:, :-a] + table[:-b, :-a]
        yy, xx = np.nonzero(count == 0)
        if not xx.size:
            return None
        xx, yy = left+(xx+(a-1)/2)*step, bottom+(yy+(b-1)/2)*step
        cost = (xx-target[0])**2+(yy-target[1])**2
        for _ in range(min(10, len(xx))):
            i = np.argmin(cost)
            x, y = float(xx[i]), float(yy[i])
            if free.covers(box(*_rect(x, y, w, h))):
                return x, y
            cost[i] = np.inf
        return None
    return locate


def _styles(cell, scale, lang):
    name = " ".join(cell["name"].split())
    area = f'{cell["area"]:.2f} m²'
    if lang == "fr":
        area = area.replace(".", ",")
    words = name.split()
    lines = [name]
    if len(words) > 1:
        split = min(range(1, len(words)), key=lambda i: max(
            _width(" ".join(words[:i]), 1), _width(" ".join(words[i:]), 1)))
        lines = [" ".join(words[:split]), " ".join(words[split:])]
    for names, pt, badge, vertical in (
            ([name], 9, True, False), ([name], 8.5, False, False),
            (lines, 8.5, False, False), ([name], 7.6, False, False),
            (lines, 7.6, False, False), ([name], 8, False, True),
            (lines, 7.6, False, True)):
        text = [(s, pt) for s in names]+[(area, max(pt-.6, 7.4))]
        band = 6.6 if badge else 0
        width = 1.5+band+max(_width(s, size) for s, size in text)
        pitch = pt/mm+1
        height = pitch*len(text)+.5
        w, h = (height, width) if vertical else (width, height)
        yield dict(text=text, badge=badge, pitch=pitch*scale, vertical=vertical,
                   width=w*scale, height=h*scale, band=band*scale)


def _label(cell, scale, lang, clear):
    target = cell["label"]
    locate = _fit(clear, target, scale)
    for style in _styles(cell, scale, lang):
        w, h = style["width"], style["height"]
        for extra in (1.8*scale, 0):
            # Leave enough horizontal room for the vertical measurements.
            gutter = 4*scale if style["badge"] else 0
            seat = locate(w+extra+gutter, h+extra)
            if seat:
                return _at(style, seat)
    return None


def _at(style, seat, leader=None):
    x, y = seat
    w, h, band = style["width"], style["height"], style["band"]
    lines = []
    for i, (text, pt) in enumerate(style["text"]):
        dy = ((len(style["text"])-1)/2-i)*style["pitch"]
        u, v = (x-dy, y) if style["vertical"] else (x+band/2, y+dy)
        lines.append((u, v, text, pt))
    return dict(lines=lines, vertical=style["vertical"], bounds=_rect(x, y, w, h),
                number=(x-w/2+band/2, y) if band else None, leader=leader)


def _callout(cell, scale, lang, free, room):
    """Attach a leader to a narrow room, using a spare area of the drawing."""
    parts = [p for p in get_parts(room) if p.geom_type == "Polygon"]
    start = polylabel(max(parts, key=lambda p: p.area) if parts else Polygon(cell["polygon"]),
                      tolerance=.3*scale)
    target = start.x, start.y
    locate = _fit(free, target, scale)
    for style in _styles(cell, scale, lang):
        w, h = style["width"], style["height"]
        seat = locate(w+scale, h+scale)
        if seat:
            x, y = seat
            dx, dy = target[0]-x, target[1]-y
            t = 1/max(abs(dx)*2/w, abs(dy)*2/h, 1)
            end = x+dx*t, y+dy*t
            return _at(style, seat, (target, end))
    raise ValueError("No space for a legible room annotation")


def _overlaps(rectangles, obstacles):
    """Vectorised rectangle intersections for all candidate dimension marks."""
    if not obstacles:
        return 0
    lo, bot, hi, top = np.asarray(obstacles).T
    a, b, c, d = (x[:, None] for x in rectangles)
    return ((lo < c) & (hi > a) & (bot < d) & (top > b)).sum(axis=1)


def _measures(plan, scale, cells, ink):
    """Pick baseline and text offset together. Never move witness points."""
    dims = list(plan["dimensions"])
    offsets = [0]*len(dims)
    bounds = [None]*len(dims)
    prepare(ink)
    symbols = [p.bounds for p in get_parts(ink)]
    labels = [c["annotation"]["bounds"] for c in cells]
    walls = union_all([Polygon(p) for k in ("walls", "partitions") for p in plan["geometry"].get(k, ())])
    prepare(walls)
    leaders = union_all([LineString(c["annotation"]["leader"]).buffer(scale*.55)
                         for c in cells if c["annotation"]["leader"]])
    occupied, strokes, placed = [], [], []
    # Long spans are hard to move without crossing into an adjacent room.
    # Reserve their baselines first, then fit smaller openings around them.
    order = sorted(range(2, len(dims)), key=lambda j: -abs(dims[j][2]-dims[j][1]))
    for i in [*range(min(2, len(dims))), *order]:
        vertical, lo, hi, axis, ref = dims[i]
        outer = i < 2
        span = plan["width" if vertical else "depth"]*1000
        length = plan["depth" if vertical else "width"]*1000
        nominal = 9.7 if outer else 7.4
        w = (_width(f"{abs(hi-lo):,.0f}".replace(",", " "), nominal)+1.5)*scale
        h = (nominal/mm+1.1)*scale
        mid = (lo+hi)/2
        # A short opening may require text beyond an end of its dimension.
        reach = max(0, (hi-lo-w)/2-.8*scale)
        steps = np.arange(0, min(40*scale, reach)+1, 2*scale)
        # If no slot fits between the ticks, keep the dimension and place
        # its text on the extension line, immediately beyond an endpoint.
        tail = (hi-lo+w)/2+scale
        shifts = np.unique(np.r_[-steps, steps, -tail, tail])
        # Small opening dimensions get very few longitudinal positions.
        # Sample the whole perpendicular range at 0.25 mm on paper for these
        # short spans. Coarse 6 mm jumps can skip the only clear strip
        # between a room label and the partition behind a door swing.
        shift = (np.arange(-36, 36.25, .25) if hi-lo <= 2*w else
                 np.r_[np.arange(-18, 19), -36, -30, -24, 24, 30, 36])*scale
        axes = np.array([axis]) if outer else axis+shift
        axes = np.unique(np.clip(axes, h/2, span-h/2))
        centres, lines = np.meshgrid(mid+shifts, axes)
        centres = np.clip(centres.ravel(), w/2, length-w/2)
        lines = lines.ravel()

        def rect(a, b, c, d):
            return (b, a, d, c) if vertical else (a, b, c, d)

        text = rect(centres-w/2, lines-h/2, centres+w/2, lines+h/2)
        same = np.ones_like(lines)
        baseline = rect(same*lo, lines-scale*.24, same*hi, lines+scale*.24)
        outside = np.abs(centres-mid) > reach
        costs = np.abs(lines-axis)/scale + .25*np.abs(centres-mid)/scale
        # Keep interior room dimensions near their original wall, even in
        # crowded rooms where their faint witnesses must cross linework.
        costs += 100*np.maximum(0, np.abs(lines-axis)/scale-9)
        costs += 100*outside + 500*(outside & (hi-lo > 25*scale))
        costs += 1e6*(outside & (np.abs(centres-mid) < tail-.1))
        boxes = box(*text)
        costs += 1e6*_overlaps(text, labels+occupied)
        costs += 1e5*intersects(ink, boxes)
        costs += 5e4*intersects(leaders, boxes)
        if not leaders.is_empty:
            costs += 1000*intersects(leaders, box(*baseline))
        costs += 2e3*_overlaps(text, strokes)
        costs += 5e4*_overlaps(baseline, labels+occupied)
        if not outer:
            costs += 18000*intersects(walls, boxes)
            # Moving a baseline is cheaper than printing it through a table
            # or a door leaf. Never give up a legible value to do so.
            envelope = box(*baseline)
            costs += 500*intersects(ink, envelope)
            # A baseline wholly inside the door sweep would disappear
            # during clipping, even if the value fits beside the opening.
            costs += 16000*covers(ink, envelope)
            costs += 4*_overlaps(baseline, symbols)
            for end in (lo, hi):
                witness = rect(same*end-scale*.18, np.minimum(lines, ref),
                               same*end+scale*.18, np.maximum(lines, ref))
                costs += 800*_overlaps(witness, labels+occupied)
            for v, a, b, at, _ in placed:
                if v == vertical and min(hi, b) > max(lo, a):
                    costs += 4000*(np.abs(lines-at) < 4*scale)
        best = np.argmin(costs)
        line, offset = float(lines[best]), float(centres[best]-mid)
        dims[i] = (vertical, lo, hi, line, ref)
        offsets[i] = offset
        bounds[i] = tuple(float(a[best]) for a in text)
        occupied.append(bounds[i])
        placed.append(dims[i])
        strokes.append(tuple(float(a[best]) for a in baseline))
        for end in (lo, hi):
            strokes.append(_rect(line/2+ref/2, end, abs(line-ref)+1, 1) if vertical else
                           _rect(end, line/2+ref/2, 1, abs(line-ref)+1))
    return dims, offsets, bounds


def visible_segments(start, end, mask):
    """Paper stroke fragments only. Definition points stay at measured edges."""
    stroke = LineString([start, end])
    if not mask.intersects(stroke):
        return [(start, end)]
    return [(seg.coords[0], seg.coords[-1]) for seg in get_parts(stroke.difference(mask))
            if seg.geom_type == "LineString" and seg.length > 1]


def presentation(plan, lang="fr"):
    """Drop-in copy of the approved drawing, with printable notes and leaders."""
    scale = denominator(*(round(plan[k]*1000) for k in ("width", "depth")))
    ink = _ink(plan)
    stair = (plan.get("level") or {}).get("stairs") or {}
    quarter = stair.get("kind") == "l"
    if quarter:
        ink = ink.union(Polygon(next(c["polygon"] for c in plan["cells"] if c["number"]==stair["cell"])))
    cells = []
    rooms = [Polygon(c["polygon"]).difference(ink) for c in plan["cells"]]
    for c, room in zip(plan["cells"], rooms):
        if quarter and c["number"] == stair["cell"]:
            # Room index inside the quarter landing, away from the walking
            # line and riser numbers. The full name remains in the schedule.
            corner = next(t for t in stair["steps"] if t["landing"])
            x, y = corner["label"]
            y -= 510
            note = dict(number=(x,y),bounds=_rect(x,y,6*scale,5*scale),
                        lines=[],leader=None,vertical=False)
        else:
            note = _label(c, scale, lang, room)
        cells.append(dict(c, annotation=note))
    for cell, room in zip(cells, rooms):
        if not cell["annotation"]:
            used = union_all([box(*c["annotation"]["bounds"]) for c in cells if c["annotation"]])
            cell["annotation"] = _callout(cell, scale, lang, union_all(rooms).difference(used), room)
    dims, shifts, bounds = _measures(plan, scale, cells, ink)
    mask = union_all([ink, *(box(*c["annotation"]["bounds"]) for c in cells)]).buffer(.20*scale)
    prepare(mask)
    return dict(plan, cells=cells, dimensions=dims, offsets=shifts, dimension_boxes=bounds, stroke_mask=mask)
