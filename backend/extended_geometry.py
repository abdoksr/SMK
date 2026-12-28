"""Shared millimetre primitives for SMK's orthogonal studies.

Construction starts from faces in the common model. Walls and partitions are
cut by the explicit opening boxes, avoiding the appearance of doors drawn
across unbroken walls. No modelling operation changes an input project.
"""
from math import cos, radians, sin

from shapely import LineString, Polygon, box, get_parts, union_all

from plan_changes import _polygon, _refresh
from plan_geometry import opening
from studio_plan import ellipse, outline, rect


def envelope_shapes(plan):
    """Return outer shell and floor zones, including a distinct outdoor patio.

    The floor mask is the exact mitred inward offset of the stepped envelope.
    The courtyard is a programme cell whose outdoor area is reported separately.
    Its perimeter walls have exterior-wall thickness, including the threshold.
    """
    if plan.get("parcel"):
        from parcel_geometry import shell
        return shell(plan)
    w, h = (round(plan[k]*1000) for k in ("width", "depth"))
    a = round(plan["envelope"]["wall"]*1000)
    outer = box(0, 0, w, h)
    profile = plan.get("footprint")
    if profile and profile.get("shape") == "O" and plan.get("extended") == "stepped_levels":
        x, y, right, top = profile["rect"]
        margin = 2*a+800
        if not (margin <= x < w/2 < right <= w-margin and margin <= y < h/2 < top <= h-margin):
            raise ValueError("Invalid central courtyard")
        outer = outer.difference(box(x, y, right, top))
    elif profile:
        x, y = profile["notch_width_mm"], profile["notch_depth_mm"]
        side = profile["side"]
        if (not 0 < x < w-2*a or not 0 < y < h-2*a or
                (profile["shape"], side) not in {("L", "east"), ("L", "west"), ("U", "center")}):
            raise ValueError("Invalid cutout")
        left = {"east": w-x, "west": 0, "center": (w-x)//2}[side]
        if side == "center" and left < 2*a+800:
            raise ValueError("Insufficient wing depth")
        edge = profile.get("edge", "north")
        if edge not in ("north", "south"):
            raise ValueError("Invalid recess façade")
        bottom = 0 if edge == "south" else h-y
        outer = outer.difference(box(left, bottom, left+x, bottom+y))
    inside = outer.buffer(-a, join_style="mitre")
    if inside.geom_type != "Polygon" or not inside.is_valid or inside.is_empty:
        raise ValueError("Disconnected building")
    if plan.get("courtyard"):
        patios = [c for c in plan["cells"] if c["role"] == "patio"]
        if len(patios) != 1 or plan["courtyard"] != patios[0]["number"]:
            raise ValueError("Invalid patio")
        patio = Polygon(patios[0]["polygon"])
        edged = patio.buffer(a, join_style="mitre")
        if (not patio.is_valid or not patio.equals(patio.envelope) or not patio.covers(outer.centroid)
                or not inside.contains_properly(edged)):
            raise ValueError("Courtyard not central or not wholly enclosed")
        inside = inside.difference(edged.difference(patio))
    return outer, inside


def blind_side(plan, direction):
    """Guard all faces with this outward normal, including recessed returns.

    A party-wall request applies to street-facing openings with a positive
    width. An indoor door or a window to an open courtyard is not such a cut.
    Incomplete shell data must never serve as proof of a blind façade.
    """
    try:
        outer, _ = envelope_shapes(plan)
        edges = outer.boundary
        for op in plan["openings"]:
            if op["a"] and op["b"]:
                continue
            x, y, r, u = op["box"]
            segment = {"west": ((x, y), (x, u)), "east": ((r, y), (r, u)),
                       "south": ((x, y), (r, y)), "north": ((x, u), (r, u))}[direction]
            if edges.intersection(LineString(segment)).length > 0:
                return False
        return True
    except (KeyError, TypeError, ValueError):
        return False


def _rectangles(shape):
    """Partition an orthogonal wall ring at x-events, merging aligned spans."""
    if shape.is_empty:
        return []
    bounds = [p for p in get_parts(shape) if p.area > 0]
    result = []
    for region in bounds:
        _, y, _, top = region.bounds
        xs = sorted({x for ring in (region.exterior, *region.interiors) for x, _ in ring.coords})
        ends = {}
        for left, right in zip(xs, xs[1:]):
            for part in get_parts(region.intersection(box(left, y, right, top))):
                if not part.area:
                    continue
                if not part.equals(part.envelope):
                    raise ValueError("Non-orthogonal wall")
                l, bottom, r, u = map(round, part.bounds)
                key = (l, bottom, u)
                if key in ends:
                    i = ends[key]
                    result[i] = rect(result[i][0][0], bottom, r, u)
                else:
                    i = len(result)
                    result.append(rect(l, bottom, r, u))
                ends[r, bottom, u] = i
    return result


class Drawing:
    def __init__(self, rows, env, size, extended, footprint=None):
        self.w, self.h, self.a, self.t, self.door = size
        self.g = {k: [] for k in ("walls", "partitions", "doors", "windows", "limits", "fixtures", "sanitary")}
        self.cells = {r["number"]: {k: v for k, v in r.items() if k != "target"} for r in rows}
        self.ops, self.objects, self.partitions = [], [], []
        self.plan = dict(kind="architecture", version="2.8", engine_version="2.9", extended=extended,
                         width=self.w/1000, depth=self.h/1000, envelope=env, cells=list(self.cells.values()),
                         door=self.door, entrance=max(900, self.door), geometry=self.g, objects=self.objects,
                         dimensions=[(0, 0, self.w, self.a//2, self.a//2), (1, 0, self.h, self.a//2, self.a//2)],
                         openings=self.ops, requested_area=sum(r["target"] for r in rows)/1e6)
        if footprint:
            self.plan["footprint"] = footprint
        self.outer, self.inside = envelope_shapes(self.plan)

    def room(self, i, shape):
        if shape.area <= 0 or shape.geom_type != "Polygon":
            raise ValueError("Broken room")
        self.cells[i]["polygon"] = _polygon(shape)

    def wall(self, x, y, r, u):
        if x < r and y < u:
            self.partitions.append(box(x, y, r, u))

    def window(self, i, bounds, to=0):
        x, y, r, u = bounds
        self.ops.append(opening("window", i, to, bounds))
        if r-x > u-y:
            for k in (self.a//4, self.a//2, 3*self.a//4):
                self.g["windows"].append([(x, y+k), (r, y+k)])
            for k in (x+25, (x+r)//2, r-25):
                self.g["windows"].append([(k, y+self.a//4), (k, y+3*self.a//4)])
        else:
            for k in (self.a//4, self.a//2, 3*self.a//4):
                self.g["windows"].append([(x+k, y), (x+k, u)])
            for k in (y+25, (y+u)//2, u-25):
                self.g["windows"].append([(x+self.a//4, k), (x+3*self.a//4, k)])

    def hinged(self, i, j, offset, axis, sign, vertical=False, opposite=False):
        """Swing through 90° into room i, with two 50 mm jambs."""
        thickness = self.t if j else self.a
        clear = self.door if j else self.plan["entrance"]
        hinge = offset+50+(clear if opposite else 0)
        base = axis+thickness if sign == 1 else axis
        delta = -1 if opposite else 1

        def point(along, across):
            return (across, along) if vertical else (along, across)

        edge = offset+100+clear
        bounds = [*point(offset, axis), *point(edge, axis+thickness)]
        arc = [point(hinge+delta*round(clear*cos(radians(j))), base+sign*round(clear*sin(radians(j))))
               for j in range(0, 91, 3)]
        self.ops.append(opening("door", i, j, bounds, clear, [point(hinge, base), *arc]))
        for low, high in ((offset, offset+50), (edge-50, edge)):
            self.g["doors"].append(outline(*point(low, axis), *point(high, axis+thickness)))
        leaf = [point(hinge, base), arc[-1]]
        if self.plan.get("footprint") or self.plan.get("extended") == "villa":
            # Stepped shells and villas use the full independent hinged-symbol audit.
            leaf.extend([point(hinge+32*delta, base+sign*clear),
                         point(hinge+32*delta, base), point(hinge, base)])
        self.g["doors"].extend([leaf, arc])

    def sliding(self, i, j, offset, axis, thickness, clear):
        """Surface slider. Caller reserves a free panel length on the other half."""
        left, right = offset+50, offset+50+clear
        track = axis+thickness//2
        self.ops.append(opening("door", i, j, [left-50, axis, right+50, axis+thickness], clear, sliding=True))
        for x in (left-50, right):
            self.g["doors"].append(outline(x, axis, x+50, axis+thickness))
        self.g["doors"].extend([outline(left, track-16, right, track+16),
                                [(left, track), (right, track)]])
        mid = (left+right)//2
        self.g["doors"].append([(mid+x, axis-thickness//3+y)
                                for x, y in ((-180, 0), (180, 0), (85, -60), (180, 0), (85, 60))])

    def item(self, i, kind, x, y, w, h):
        r, u = x+w, y+h
        shape = box(x, y, r, u)
        if not Polygon(self.cells[i]["polygon"]).covers(shape):
            raise ValueError("Item outside room")
        self.objects.append(dict(cell=i, kind=kind, polygon=rect(x, y, r, u)))
        layer = self.g["sanitary" if kind in ("shower", "toilet", "basin") else "fixtures"]
        layer.append(outline(x, y, r, u))
        if kind in ("toilet", "basin", "chair"):
            layer.append(ellipse(x+w//2, y+h//2, w//3, h//3))
        elif kind == "shower":
            layer.extend([[(x, y), (r, u)], [(r, y), (x, u)]])
        elif kind == "bed":
            for mid in (y+h//4, y+3*h//4):
                layer.append(outline(r-420, mid-235, r-75, mid+235))
            layer.append([(r-480, y), (r-480, u)])
        elif kind == "counter":
            if w > h:
                layer.append(outline(x+90, y+60, x+680, u-60))
                cx, cy = r-300, y+300
            else:
                layer.append(outline(x+60, y+90, r-60, y+680))
                cx, cy = x+300, u-300
            for dx in (-115, 115):
                for dy in (-115, 115):
                    layer.append(ellipse(cx+dx, cy+dy, 82, 82))
        elif kind in ("sofa", "wardrobe", "desk", "reception_desk"):
            inset = 125 if kind == "sofa" else 65
            layer.append([(x, y+inset), (r, y+inset)])
            if kind == "sofa":
                for point in (x+w//3, x+2*w//3):
                    layer.append([(point, y+inset), (point, u)])

    def finish(self):
        """Cut real wall openings, then recompute labels, dimensions and totals."""
        outer, inside = envelope_shapes(self.plan)
        external = [box(*o["box"]) for o in self.ops if not o["b"] or self.plan.get("courtyard") in (o["a"], o["b"])]
        self.g["walls"] = _rectangles(outer.difference(inside).difference(union_all(external)))
        cuts = union_all([box(*o["box"]) for o in self.ops if o["b"] and self.plan.get("courtyard") not in (o["a"], o["b"])])
        for partition in self.partitions:
            for p in get_parts(partition.difference(cuts)):
                if p.area:
                    self.g["partitions"].append(_polygon(p))
        _refresh(self.plan, set(self.cells))
        profile = self.plan.get("footprint")
        if profile and profile.get("shape") == "O":
            x, y, r, u = profile["rect"]
            self.plan["dimensions"].extend([
                (0, x, r, u-(u-y)//5, u), (1, y, u, x+(r-x)//5, x)])
        elif profile:
            # Two native dimensions witnessed on the actual edges of the cut.
            nx, ny = profile["notch_width_mm"], profile["notch_depth_mm"]
            left = {"east": self.w-nx, "west": 0, "center": (self.w-nx)//2}[profile["side"]]
            corner = left+nx if profile["side"] == "west" else left
            offset = -1 if profile["side"] == "west" else 1
            south = profile.get("edge") == "south"
            self.plan["dimensions"].extend([
                (0, left, left+nx, ny//4 if south else self.h-ny//4, ny if south else self.h-ny),
                (1, 0 if south else self.h-ny, ny if south else self.h, corner+offset*nx//4, corner),
            ])
        self.plan["internal_area"] = inside.area/1e6
        outdoor = sum(c["area_mm2"] for c in self.cells.values() if c["role"] == "patio")
        self.plan["outdoor"] = round(outdoor/1e6, 2)
        self.plan["indoor_area"] = round((sum(c["area_mm2"] for c in self.cells.values())-outdoor)/1e6, 2)
        return self.plan
