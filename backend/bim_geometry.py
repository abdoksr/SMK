"""Measured geometry shared by SMK's 3D view and IFC4 writer.

Coordinates are global millimetres. Layout inputs come only from the audited
2D engine. Assumed vertical sizes are design aids, not a structural design.
"""
from dataclasses import dataclass
from collections import defaultdict

from shapely import Polygon, box, get_parts, union_all

from extended_geometry import _rectangles, envelope_shapes
from plan_quality import audit
import audit_openings

SLAB = 200
DOOR = 2100
SILL = 900
WINDOW = 1200
PANEL = 50


@dataclass(frozen=True)
class Solid:
    shape: Polygon
    z: float
    height: float

    def __post_init__(self):
        if self.height <= 0 or not self.shape.is_valid or not self.shape.area or self.shape.interiors:
            raise ValueError("Invalid construction solid")

    @property
    def volume(self):
        return self.shape.area*self.height/1e9


@dataclass(frozen=True)
class Opening:
    kind: str
    hole: Solid
    clear: float = 0
    folding: bool = False
    tag: str = ""
    operation: str = "NOTDEFINED"
    axis_y: tuple | None = None

    def panel(self):
        """Door and window are schematic infill, centred within the host."""
        if self.kind not in ("door", "window"):
            return None
        x, y, r, t = self.hole.shape.bounds
        width = min(PANEL, r-x, t-y)
        if r-x > t-y:
            y, t = (y+t-width)/2, (y+t+width)/2
        else:
            x, r = (x+r-width)/2, (x+r+width)/2
        return Solid(box(x, y, r, t), self.hole.z, self.hole.height)


@dataclass(frozen=True)
class Host:
    kind: str
    gross: Solid
    cuts: tuple

    @property
    def net(self):
        return self.gross.volume - sum(c.hole.volume for c in self.cuts)

    def parts(self):
        """Return only visible material, never a full wall over the window."""
        if not self.cuts:
            yield self.gross
            return
        start = self.gross.z
        end = start+self.gross.height
        face = self.gross.shape
        for cut in self.cuts:
            hole = cut.hole
            face = face.difference(hole.shape)
            if hole.z > start:
                yield Solid(hole.shape, start, hole.z-start)
            if hole.z+hole.height < end:
                yield Solid(hole.shape, hole.z+hole.height, end-hole.z-hole.height)
        for rect in _rectangles(face):
            yield Solid(Polygon(rect), start, self.gross.height)


def _walls(plan, z, height, exterior):
    """Restore collinear wall runs from their drawn piers and exact gaps.

    Assign every opening to exactly one host. Do not span a room, merge
    perpendicular wall faces or turn an open-plan boundary into a wall.
    """
    kind = "wall" if exterior else "partition"
    thickness = round(plan["envelope"]["wall" if exterior else "partition"]*1000)
    spans = defaultdict(list)

    def insert(shape, cut):
        x, y, r, t = shape.bounds
        if not shape.equals(shape.envelope):
            raise ValueError("Non-rectangular pier")
        key = ("x", y, t) if t-y == thickness else ("y", x, r)
        spans[key].append((shape, cut))

    for points in plan["geometry"][kind+"s"]:
        insert(Polygon(points), None)
    for op, tag in zip(plan["openings"], audit_openings.tags(plan), strict=True):
        ids = op["a"], op["b"]
        if exterior != (0 in ids or plan.get("courtyard") in ids):
            continue
        shape = box(*op["box"])
        if not shape.area:
            continue
        sill = SILL if op["kind"] == "window" else 0
        h = {"window": WINDOW, "door": DOOR, "open": height}[op["kind"]]
        if sill+h > height:
            raise ValueError("Opening above ceiling")
        mode, axis = audit_openings.operation(op)
        insert(shape, Opening(op["kind"], Solid(shape, z+sill, h), op["clear"],
                              bool(op.get("folding")), tag, mode, axis))

    for items in spans.values():
        continuous = union_all([s for s, _ in items])
        for run in get_parts(continuous):
            openings = tuple(c for s, c in items if c and run.covers(s))
            host = Host(kind, Solid(run, z, height), openings)
            if host.net <= 0:
                if all(o.kind == "open" for o in openings):
                    continue
                raise ValueError("Opening has no support")
            yield host


def _stair(plan, z):
    """Follow the same mirrored lip, treads and landing as levels_layout."""
    s = plan["level"]["stairs"]
    x, y, r, top = s["box"]
    south = y == round(plan["envelope"]["wall"]*1000)
    t = round(plan["envelope"]["partition"]*1000)
    w, g, run = s["flight_width_mm"], s["going_mm"], s["run_mm"]
    n = s["risers"]//2
    rise = s["floor_height_mm"]/s["risers"]

    def outline(left, right, a, b):
        lo, hi = (top-t-b, top-t-a) if south else (y+t+a, y+t+b)
        return box(left, lo, right, hi)

    # The threshold at the landing extends to the first/last riser.
    shaft = outline(x, r, 0, run+s["landing_mm"])
    if not s["up"]:
        return shaft, None
    flights = []
    for line, left in enumerate((x, r-w)):
        steps = []
        for step in range(n-1):
            j = n-2-step if line else step
            plane = outline(left, left+w, g*j, g*(j+1))
            surface = (line*n+step+1)*rise
            depth = min(SLAB, surface)
            steps.append(Solid(plane, z+surface-depth, depth))
        flights.append(steps)
    middle = Solid(outline(x, r, run, run+s["landing_mm"]), z+n*rise-SLAB, SLAB)
    return shaft, dict(flights=flights, landing=middle, rise=rise, going=g)


def components(floors, lang):
    if len(floors) > 1:
        from level_review import validate_stack
        validate_stack(floors)
    elif len(floors) != 1 or floors[0].get("level"):
        raise ValueError("Incomplete building")
    for index, plan in enumerate(floors):
        if plan.get("kind") != "architecture" or any(i["severity"] == "critical" for i in audit(plan, lang)):
            raise ValueError("Invalid model")
        level = plan.get("level", {})
        z = level.get("elevation_mm", 0)
        height = level.get("stairs", {}).get("floor_height_mm", 3000)-SLAB
        name = level.get("label", "RDC" if lang == "fr" else "Ground floor")
        rooms, cuts = [], []
        for cell in plan["cells"]:
            if cell["role"] == "stairs":
                continue
            shape = Polygon(cell["polygon"])
            if cell["role"] == "patio" or cell["group"] == "outdoor":
                cuts.append(Opening("patio", Solid(shape, z-SLAB, SLAB)))
            else:
                rooms.append((cell["name"], Solid(shape, z, height)))
        stair = None
        if level:
            shaft, stair = _stair(plan, z)
            if index:
                cuts.append(Opening("shaft", Solid(shaft, z-SLAB, SLAB)))
        outer, _ = envelope_shapes(plan)
        slab = Host("slab", Solid(outer, z-SLAB, SLAB), tuple(cuts))
        hosts = [slab, *_walls(plan, z, height, True), *_walls(plan, z, height, False)]
        if level and index == len(floors)-1 and not any(c.kind == "patio" for c in cuts):
            from roof_sheet import roof_hosts
            hosts.extend(roof_hosts(outer, z+height+SLAB))
        yield index, name, z, rooms, hosts, stair


def assumptions(floors, lang):
    fr = lang == "fr"
    notes = [
        "Esquisse indicative, hors exécution. Toiture, réseaux, garde-corps et structure à étudier."
        if fr else "Concept only. Roof, services, guards and structure need further design.",
        "Hypothèses en mm · dalles et paliers 200, marches jusqu’à 200, portes 2 100, fenêtres 1 200 sur allège 900."
        if fr else "Assumptions in mm · slabs and landings 200, steps up to 200, doors 2,100, windows 1,200 with sill 900.",
        "Menuiseries schématiques. Hauteur libre égale à la hauteur d’étage moins 200 mm."
        if fr else "Schematic doors and windows. Clear height equals storey height less 200 mm."
    ]
    if len(floors) == 1:
        notes.append("Hauteur d’étage supposée de 3 m." if fr else "Assumed storey height of 3 m.")
    else:
        notes.append("Toiture non accessible. Dalle 200 mm, acrotères de 450 mm, deux sorties EP proposées. Pentes et collecte à confirmer."
                     if fr else "Non-accessible roof. Slab 200 mm, parapets 450 mm, two proposed outlets. Verify falls and collection.")
    return notes


def scene(floors, lang="fr"):
    """Serializable net prisms. Grouping and quantities refer to IFC products."""
    elements = []
    q = dict(walls=0, spaces=0, area_m2=0, wall_m3=0, partition_m3=0, slab_m2=0,
             doors=0, windows=0, stairs=0, storeys=len(floors), roof_m2=0, parapet_m3=0)

    def append(index, kind, solid):
        points = [[x, y] for x, y in list(solid.shape.exterior.coords)[:-1]]
        elements.append(dict(index=index, kind=kind, z=solid.z, height=solid.height, polygon=points))

    for index, _, _, spaces, hosts, stair in components(floors, lang):
        q["spaces"] += len(spaces)
        q["area_m2"] += sum(s.shape.area for _, s in spaces)/1e6
        for host in hosts:
            if host.kind in ("roof", "slab"):
                q[host.kind+"_m2"] += host.net*1000/SLAB
            else:
                q["walls"] += 1
                q[host.kind+"_m3"] += host.net
            for part in host.parts():
                append(index, host.kind, part)
            for cut in host.cuts:
                panel = cut.panel()
                if panel:
                    append(index, cut.kind, panel)
                    elements[-1].update(tag=cut.tag, operation=cut.operation,
                                        axis_y=list(cut.axis_y) if cut.axis_y else None)
                    q[cut.kind+"s"] += 1
        if stair:
            q["stairs"] += 1
            for flight in stair["flights"]:
                for step in flight:
                    append(index, "stair", step)
            append(index, "stair", stair["landing"])
    return dict(elements=elements, quantities={k: round(v, 6) for k, v in q.items()},
                assumptions=assumptions(floors, lang))
