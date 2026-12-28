"""Concept IFC4 for reviewed, vertically coordinated residential guide stacks.

This source never reconstructs a turn from a stair's bounding rectangle. Its
treads, landing and floor openings are the projections on the accepted plans.
"""
from math import isclose

from shapely import Polygon, get_parts, union_all
from shapely.affinity import scale

import bim_geometry as bim
from extended_geometry import envelope_shapes
from spatial_ifc import _write


def _quarter(stair, base, thickness):
    flights = [[]]
    landing = None
    count = stair["risers"]
    rise = stair["floor_height_mm"] / count
    if len(stair["steps"]) != count - 1:
        raise ValueError("Missing projected steps")
    for j, step in enumerate(stair["steps"], 1):
        if j != step["number"] or not isclose(j*rise, step["z"], abs_tol=.01):
            raise ValueError("Inconsistent riser height")
        depth = min(step["z"], thickness)
        part = bim.Solid(Polygon(step["polygon"]), base + step["z"] - depth, depth)
        if step["landing"]:
            landing = part
            flights.append([])
        else:
            flights[-1].append(part)
    if len(flights) != 2 or not all(flights) or landing is None:
        raise ValueError("Expected two flights and one landing")
    body = [s.shape for flight in flights for s in flight] + [landing.shape]
    shaft = union_all(body)
    if (shaft.geom_type != "Polygon" or shaft.interiors or
            abs(shaft.area - sum(p.area for p in body)) > .01):
        raise ValueError("Inconsistent quarter turn projection")
    return shaft, dict(flights=flights, landing=landing, rise=rise, going=stair["going_mm"], kind="l")


def _half(plan, base):
    s = plan["level"]["stairs"]
    if s.get("flight_count", 2) != 2:
        raise ValueError("Stacked flights unsupported")
    shaft, stair = bim._stair(plan, base)
    # The common generator starts on the left. Use the real route when
    # the entire stepped plan, including the stair, has been reflected.
    if plan["geometry"]["stair_route"][0][0][0] > shaft.centroid.x:
        def mirrored(part):
            shape = scale(part.shape, xfact=-1, origin=shaft.centroid)
            return bim.Solid(shape, part.z, part.height)
        stair["flights"] = [[mirrored(p) for p in run] for run in stair["flights"]]
    return shaft, stair


def _walls(plan, base, height):
    """Omit roof parapets with no explicit height instead of turning them into storey walls."""
    yield from bim._walls(plan, base, height, False)
    roof = any(c["role"] == "terrace" for c in plan["cells"])
    if roof:
        enclosed = union_all([Polygon(c["polygon"]) for c in plan["cells"] if c["role"] != "terrace"])
        closed_shell = enclosed.buffer(1000*plan["envelope"]["wall"], join_style="mitre")
    for wall in bim._walls(plan, base, height, True):
        if not roof:
            yield wall
            continue
        clipped = wall.gross.shape.intersection(closed_shell)
        remaining = list(wall.cuts)
        for face in get_parts(clipped):
            if face.area > 0:
                cuts = tuple(cut for cut in remaining if face.covers(cut.hole.shape))
                for cut in cuts:
                    remaining.remove(cut)
                yield bim.Host("wall", bim.Solid(face, base, height), cuts)
        if remaining:
            raise ValueError("Roof opening lacks an enclosing wall")


def _parts(stack, quarter, slab):
    previous = None
    base = 0
    for index, plan in enumerate(stack):
        level = plan["level"]
        s = level["stairs"]
        if (level["index"] != index or base != level["elevation_mm"] or base != plan["elevation_mm"]
                or s["up"] != (index < len(stack)-1) or s["down"] != (index > 0)
                or (s.get("kind") == "l") != quarter):
            raise ValueError("Inconsistent stack")
        height = plan["height_mm"] - slab
        outer, _ = envelope_shapes(plan)
        if outer.interiors or plan.get("parcel"):
            raise ValueError("Unsupported shell")
        openings = []
        if index:
            if not outer.covers(previous):
                raise ValueError("Opening outside slab")
            if quarter and not previous.equals(Polygon(s["opening_polygon"])):
                raise ValueError("Opening differs from flight below")
            openings.append(bim.Opening("shaft", bim.Solid(previous, base-slab, slab)))
        hosts = [bim.Host("slab", bim.Solid(outer, base-slab, slab), tuple(openings)),
                 *_walls(plan, base, height)]
        rooms = [(c["name"], bim.Solid(Polygon(c["polygon"]), base, height))
                 for c in plan["cells"] if c["role"] not in ("stairs", "terrace")]
        stair = None
        if s["up"]:
            if s["floor_height_mm"] != plan["height_mm"]:
                raise ValueError("Stair does not reach upper storey")
            previous, stair = _quarter(s, base, slab) if quarter else _half(plan, base)
            if not outer.covers(previous):
                raise ValueError("Stair outside building")
        yield index, plan["label"], base, rooms, hosts, stair
        base += plan["height_mm"]


def export(stack, lang="fr"):
    quarter = stack[0]["level"]["stairs"].get("kind") == "l"
    slab = stack[0]["level"]["stairs"]["slab_mm"] if quarter else bim.SLAB
    notes = (f"Étude préliminaire. Dalles {slab} mm. Baies schématiques. Hors structure, réseaux, "
             "acrotères de terrasse, garde-corps et couverture. Vérifier le traducteur et les raccords."
             if lang == "fr" else
             f"Concept. Slabs {slab} mm. Schematic openings. Structure, services, parapets, rails and "
             "roof covering excluded. Check translator and connections.")
    return _write(_parts(stack, quarter, slab), [notes], lang)
