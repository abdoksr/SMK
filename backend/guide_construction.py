"""Optional construction view of a confirmed stepped house, in world mm.

The source is the same audited drawing used for the guided SVG and DXF.
Only schematic vertical construction dimensions come from the BIM defaults.
"""
from shapely import Polygon, box, union_all
from shapely.errors import GEOSException

from bim_geometry import SLAB, _stair, _walls
from extended_geometry import _rectangles, envelope_shapes

PARAPET = 1000


def _cap(plan, outer, inside):
    """Close only the stair, landing and laundry on the terrace level.

    Each covered strip runs to the back of the building. Extend it up to
    the exterior face of adjoining walls, preserving the open terrace.
    """
    terrace, = (Polygon(c["polygon"]) for c in plan["cells"] if c["role"] == "terrace")
    a = round(plan["envelope"]["wall"] * 1000)
    _, _, width, depth = outer.bounds
    cx, _, cr, _ = plan["court_mm"]
    strips = []
    for points in _rectangles(inside.difference(terrace)):
        x, y, r, top = Polygon(points).bounds
        if top != depth - a:
            raise ValueError("Unexpected terrace cover")
        if x == a or x == cr + a:
            x -= a
        if r == width - a or r == cx - a:
            r += a
        strips.append(box(x, y, r, depth))
    cap = union_all(strips).intersection(outer).difference(terrace)
    if cap.is_empty or cap.geom_type != "Polygon" or cap.interiors:
        raise ValueError("Unsupported terrace")
    return cap


def _steps(plan, z, add):
    """Cut the actual well and stack one or two pairs of returning flights."""
    level = plan["level"]
    s = level["stairs"]
    x, y, right, _ = s["box"]
    pairs = s["flight_count"] // 2
    if s["flight_count"] not in (2, 4) or s["risers"] % (2 * pairs):
        raise ValueError("Unsupported flight layout")
    if s["up"] and s["floor_height_mm"] != plan["height_mm"]:
        raise ValueError("Stair and level heights differ")
    pair = dict(s, risers=s["risers"] // pairs, floor_height_mm=s["floor_height_mm"] / pairs)
    base = dict(plan, level=dict(level, stairs=pair))
    for i in range(pairs):
        start = z + i * pair["floor_height_mm"]
        shaft, stair = _stair(base, start)
        if not stair:
            break
        if i:
            # For a tall commercial RDC, the second dogleg starts on a
            # suspended landing over the private entrance corridor.
            add("landing", box(x, y-level["landing_depth_mm"], right, shaft.bounds[1]),
                start-SLAB, SLAB)
        flights = stair["flights"]
        for flight in flights:
            for tread in flight:
                shape = tread.shape
                if x > round(plan["envelope"]["wall"] * 1000):
                    # P12 mirrors the stair box and the direction of ascent.
                    l, b, r, t = shape.bounds
                    shape = box(x+right-r, b, x+right-l, t)
                add("stair", shape, tread.z, tread.height)
        landing = stair["landing"]
        add("landing", landing.shape, landing.z, landing.height)
    return shaft


def _floor(plan, first_court):
    elements = []

    def add(kind, shape, z, height):
        if height <= 0 or not shape.is_valid or not shape.area or shape.interiors:
            raise ValueError("Invalid prism")
        elements.append(dict(kind=kind, polygon=[list(p) for p in shape.exterior.coords[:-1]],
                             z=z, height=height))

    def add_parts(kind, shape, z, height):
        for points in _rectangles(shape):
            add(kind, Polygon(points), z, height)

    z = plan["elevation_mm"]
    height = plan["height_mm"] - SLAB
    outer, inside = envelope_shapes(plan)
    court = plan["court_mm"]
    if court and not outer.equals(box(0, 0, *outer.bounds[2:]).difference(box(*court))):
        raise ValueError("Inconsistent court")
    if first_court:
        add("court", box(*court), z-SLAB, SLAB)
    shaft = _steps(plan, z, add)
    slab = outer.difference(shaft) if plan["level"]["stairs"]["down"] else outer
    add_parts("slab", slab, z-SLAB, SLAB)
    cap = None
    if plan["level"]["index"] == 3:
        cap = _cap(plan, outer, inside)
        add("roof", cap, z+height, SLAB)

    for exterior in (True, False):
        for host in _walls(plan, z, height, exterior):
            for part in host.parts():
                if exterior and cap is not None:
                    add_parts("wall", part.shape.intersection(cap), part.z, part.height)
                    add_parts("parapet", part.shape.difference(cap), z, PARAPET)
                else:
                    add(host.kind, part.shape, part.z, part.height)
            for opening in host.cuts:
                panel = opening.panel()
                if panel:
                    add(opening.kind, panel.shape, panel.z, panel.height)
    return dict(label=plan["label"], elevation_mm=z, height_mm=plan["height_mm"], court_mm=court,
                elements=elements,
                objects=[dict(kind=o["kind"], polygon=o["polygon"]) for o in plan["objects"]],
                cells=[dict(name=c["name"], role=c["role"], polygon=c["polygon"]) for c in plan["cells"]])


def construction_model(stack):
    """Keep the approved 2D sketch and P13 preview usable for unsupported inputs."""
    try:
        if len(stack) != 4 or not stack[-1]["court_mm"]:
            return None
        floors = []
        z = 0
        for i, plan in enumerate(stack):
            s = plan["level"]["stairs"]
            if (plan.get("extended") != "stepped_levels" or plan.get("engine_version") != "P12"
                    or plan["level"]["index"] != i or plan["elevation_mm"] != z
                    or s["box"] != stack[0]["level"]["stairs"]["box"]
                    or (s["up"], s["down"]) != (i < 3, i > 0)
                    or (i > 0 and plan["court_mm"] != stack[-1]["court_mm"])):
                return None
            floors.append(_floor(plan, plan["court_mm"] and (i == 0 or not stack[i-1]["court_mm"])))
            z += plan["height_mm"]
        return dict(schema="smk.construction.1", unit="mm", floors=floors)
    except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, GEOSException):
        return None
