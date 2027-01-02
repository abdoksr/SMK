"""Studio preferences for hinged leaves and fitted bedrooms in rectangular studies.

The caller supplies one editable floor, then validates and re-identifies the
entire stack. No aperture or threshold moves here. All distances are in mm.
"""
from shapely import LineString, Point, Polygon, box, union_all
from shapely.ops import nearest_points

from audit_openings import operation, tags
from revision_geometry import _bounds, _move_symbols, _translate
from studio_plan import rect


def _walls(plan):
    return union_all([Polygon(stroke) for layer in ("walls", "partitions")
                      for stroke in plan["geometry"][layer]])


def _head(item, room, walls):
    """Check all of the headboard, not just its midpoint or a room boundary."""
    x,y,r,t = _bounds(Polygon(item["polygon"]))
    west,_,east,_ = _bounds(room)
    left = x-west < east-r
    edge, back = (x,west) if left else (r,east)
    support = walls.covers(LineString([(back,y),(back,t)]))
    return dict(cell=item["cell"],head="west" if left else "east",
                gap_mm=abs(back-edge),solid=support and edge==back), back-edge, support


def _storage(item, room):
    """Dressing shelves count as wardrobes. Exclude desk units and utility shelves."""
    return item["kind"] == "wardrobe" or (
        item["kind"] == "storage" and room["role"] == "storage"
        and any(w in room["name"].casefold() for w in ("dressing","placard","wardrobe","closet")))


def _depth(item):
    x,y,r,t = _bounds(Polygon(item["polygon"]))
    return min(r-x,t-y)


def _can_place(plan, room, item, shape):
    if not room.covers(shape):
        return False
    obstacles = [Polygon(o["polygon"]) for o in plan["objects"]
                 if o is not item and o["cell"] == item["cell"]]
    obstacles += [Polygon(o["swing"]) for o in plan["openings"] if o.get("swing")]
    return not any(shape.intersection(p).area > 0 for p in obstacles)


def _fit_depth(plan, item, room):
    """Prefer 600 with an 800 approach. Try 550 before sacrificing existing clearance."""
    if _depth(item) in (550,600) or item.get("approach"):
        return False
    shape = Polygon(item["polygon"])
    old = _bounds(shape)
    axis = int(old[2]-old[0] >= old[3]-old[1])
    if not room.equals(room.envelope):
        return False
    bounds = _bounds(room)
    if old[axis] == bounds[axis]:
        back, front, sign = axis, axis+2, 1
    elif old[axis+2] == bounds[axis+2]:
        back, front, sign = axis+2, axis, -1
    else:
        return False
    paths = plan["geometry"]["fixtures"]
    indices = [i for i,path in enumerate(paths) if shape.covers(LineString(path))]
    if not any(len(paths[i]) == 5 and Polygon(paths[i]).equals(shape) for i in indices):
        return False
    for depth in (600,550):
        new = list(old)
        new[front] = new[back]+sign*depth
        apron = new.copy()
        apron[front] += sign*800
        if not _can_place(plan,room,item,box(*new)):
            continue
        if depth > _depth(item) and not _can_place(plan,room,item,box(*apron)):
            continue
        # The outline and each interior stroke move with the physical panel.
        def resize(pt):
            p = list(pt)
            p[axis] = new[back]+round((pt[axis]-old[back])*depth/abs(old[front]-old[back]))
            return tuple(p)
        for i in indices:
            paths[i] = [resize(pt) for pt in paths[i]]
        item["polygon"] = rect(*new)
        return True
    return False


def _door_choices(plan, op, room, walls):
    """Compare the two hinge positions at the same opening, including mirrored floors.

    A corridor or landing is never used as overspill for an inward swing.
    Rank collisions first, then a clear view of the basin, then how closely
    the door folds against a solid wall without obstructing the room approach.
    """
    x,y,r,t = op["box"]
    swing = op["swing"]
    objects = [(o["kind"], Polygon(o["polygon"])) for o in plan["objects"]
               if o["cell"] == op["a"]]
    fittings = [p for _,p in objects]
    swings = [Polygon(o["swing"]) for o in plan["openings"]
              if o is not op and o.get("swing") and op["a"] in (o["a"],o["b"])]
    # Use a fixed room target independent of which hand is currently drawn.
    free = room.difference(union_all(fittings)).buffer(-300, join_style="mitre")
    midpoint = (x+r)/2
    threshold = (midpoint,swing[0][1])
    local, target = room.bounds, room.centroid
    if not room.equals(room.envelope):
        # In a split bathroom the centre of the entire L can lie through
        # the WC partition. Follow the entry leg until the leaf is passed.
        low,high = local[0],local[2]
        base = threshold[1]
        local = room.intersection(LineString([(low,base),(high,base)])).bounds
        target = Point((local[0]+local[2])/2,swing[-1][1])
    centre = target if free.is_empty else nearest_points(target,free)[1]
    route = LineString([threshold,centre.coords[0]])
    basin = next((p for kind,p in objects if kind=="basin"),None)
    view = LineString([threshold,basin.centroid.coords[0]]) if basin is not None else None
    def trial(path):
        sector, leaf = Polygon(path), LineString([path[0],path[-1]])
        conflicts = int(not room.covers(sector)) + sum(
            shape.intersection(sector).area > 0 for shape in fittings+swings)
        gap = min((round(sector.distance(p)) for p in fittings), default=None)
        hand = operation({**op, "swing":path})[0].removeprefix("SINGLE_SWING_").lower()
        # A virtual boundary to the open kitchen cannot serve as a door stop.
        edge = local[0 if path[0][0] < midpoint else 2]
        side = LineString([(edge,path[0][1]),(edge,path[-1][1])])
        wall = round(abs(edge-path[0][0])) if walls.covers(side) else None
        approach = round(leaf.distance(route))
        visible = view.disjoint(leaf) if view is not None else None
        # Internal preferences, not regulatory minima. Never accept a collision.
        side_cost = 1000 if wall is None else min(wall,1000)
        cost = (side_cost + max(0,300-approach)*4
                + (max(0,150-gap)*3 if gap is not None else 0))
        return (conflicts, visible is False, cost), path, dict(
            hinge=hand,wall_mm=wall,obstacle_mm=gap,conflicts=conflicts,
            approach_mm=approach,basin_visible=visible)
    return trial(swing),trial([(x+r-a,b) for a,b in swing])


def _doors(plan,cells,walls):
    for op,tag in zip(plan["openings"],tags(plan)):
        if op["kind"] != "door":
            continue
        if (op.get("folding") or op.get("sliding") or not op.get("swing")
                or op["swing"][0][0] != op["swing"][-1][0]):
            continue
        room = Polygon(cells[op["a"]]["polygon"])
        current,flip = _door_choices(plan,op,room,walls)
        yield op,tag,current,flip


def _switch(geometry,old,new):
    """Maintain the same layer references in DXF, SVG and the opening schedule."""
    paths = geometry["doors"]
    def index(path):
        hits = [i for i,p in enumerate(paths) if list(map(tuple,p)) == list(map(tuple,path))]
        if len(hits)!=1:
            raise ValueError("Missing or duplicate door stroke")
        return hits[0]
    leaf,arc = index([old[0],old[-1]]),index(old[1:])
    paths[leaf],paths[arc] = [new[0],new[-1]],new[1:]


def apply(plan):
    """Update an uncommitted floor in place. The caller must revalidate the stack."""
    changed = dict(flipped=[], beds_moved=[], wardrobes_resized=[])
    cells = {c["number"]:c for c in plan["cells"]}
    walls = _walls(plan)
    for item in plan["objects"]:
        if item["kind"] != "bed":
            continue
        room = Polygon(cells[item["cell"]]["polygon"])
        _,shift,supported = _head(item,room,walls)
        if not shift or not supported:
            continue
        moved = _translate(item["polygon"],0,shift)
        if _can_place(plan,room,item,Polygon(moved)):
            _move_symbols(plan["geometry"]["fixtures"],Polygon(item["polygon"]),0,shift)
            item["polygon"] = moved
            changed["beds_moved"].append(item["cell"])
    for item in plan["objects"]:
        cell = cells[item["cell"]]
        if _storage(item,cell) and _fit_depth(plan,item,Polygon(cell["polygon"])):
            changed["wardrobes_resized"].append(item["cell"])
    for op,tag,current,flip in _doors(plan,cells,walls):
        if not flip[0][0] and flip[0] < current[0]:
            _switch(plan["geometry"],op["swing"],flip[1])
            op["swing"] = flip[1]
            changed["flipped"].append(tag)
    return changed


def assess(plan):
    """Recompute the evidence from the geometry, independently of prior edits."""
    cells = {c["number"]:c for c in plan["cells"]}
    walls = _walls(plan)
    doors,beds,wardrobes = [],[],[]
    for item in plan["objects"]:
        n = item["cell"]
        if item["kind"] == "bed":
            beds.append(_head(item,Polygon(cells[n]["polygon"]),walls)[0])
        if _storage(item,cells[n]):
            depth = _depth(item)
            wardrobes.append(dict(cell=n,depth_mm=depth,preferred=depth in (550,600)))
    for op,tag,current,flip in _doors(plan,cells,walls):
        n = op["a"]
        doors.append(dict(tag=tag,cell=n,role=cells[n]["role"],
                          width_mm=op["box"][2]-op["box"][0],clear_mm=op["clear"],
                          **current[2],alternatives=sum(t[0][0]==0 for t in (current,flip)),
                          preferred=not current[0][0] and current[0] <= flip[0]))
    return dict(doors=doors,beds=beds,wardrobes=wardrobes)


def choose_hinges(floors, requested, lang):
    """Apply explicit push-side hinges on a working copy after all wall moves.

    A blocked swing, missing tag or stale choice invalidates the entire variant.
    No coordinates or arcs come from the client.
    """
    from levels_brief import Invalid
    pending = dict(requested)
    for p in floors:
        cells = {c["number"]:c for c in p["cells"]}
        for op,tag,current,flip in _doors(p,cells,_walls(p)):
            if tag not in pending:
                continue
            hand=pending.pop(tag)
            if hand not in ("left","right"):
                raise ValueError("Invalid hinge")
            selected=current if current[2]["hinge"]==hand else flip
            if selected[0][0] or selected[2]["hinge"]!=hand:
                raise Invalid("STUDIO_PIVOT",tag,
                    "Le débattement demandé heurte un obstacle ou sort de la pièce.",
                    "The requested swing hits an obstacle or leaves the room.",
                    "Conserver le pivot proposé ou repositionner la baie.",
                    "Keep the proposed hinge or move the opening.")
            if selected is flip:
                _switch(p["geometry"],op["swing"],flip[1])
                op["swing"]=flip[1]
    if pending:
        raise Invalid("STUDIO_PIVOT","Plan",
            "Le repère de porte ne correspond plus au plan.","Door tag no longer matches.",
            "Reprendre le carnet des portes.","Check the door schedule.")
