"""Geometry and measurable checks for the optional SMK residential brief.

These are studio design choices. They are not construction or zoning rules.
All lengths refer to the actual plan in millimetres.
"""
from shapely import LineString, Polygon, box, union_all

from comfort import _reach
from dining import Table
from studio_plan import outline


def _sedari(d, room, left, front, right, back, *, keep_clear=0):
    """Two perpendicular upholstered runs, joined without counting the corner twice."""
    # Long return against the solid side, away from the window and its reveal.
    x, y, top = left+10, max(front+450, back-3500, keep_clear), back-10
    depth = 700
    end = min(right-1150, x+depth+2550)
    if end-x-depth < 1200 or top-y < 2300:
        raise ValueError("sedari")
    fixtures = d.g["fixtures"]
    for vertical, bounds in ((True, (x, y, x+depth, top)), (False, (x+depth, top-depth, end, top))):
        path = outline(*bounds)
        d.objects.append(dict(cell=room, kind="sofa", style="sedari", polygon=path[:-1]))
        fixtures.append(path)
        a, b, r, t = bounds
        length = (t-b) if vertical else (r-a)
        count = max(2, round(length/650))
        fixtures.append([(a+120,b),(a+120,t)] if vertical else [(a,t-120),(r,t-120)])
        for i in range(1, count):
            k = round(i*length/count)
            fixtures.append([(a+120,b+k),(r,b+k)] if vertical else [(a+k,b),(a+k,t-120)])


def draw_day(d, left, hall, layout):
    """A day band with the kitchen on the court side, mirrored with the house."""
    spec = d.site
    closed = spec.kitchen in ("closed", "courtyard")
    semi = spec.kitchen == "semi"
    traditional = spec.reception != "modern"
    alternate = getattr(d, "alternate_route", False)
    guest_route = alternate and layout == 2
    front, back, right = d.a, d.low, d.right
    margin = d.t if closed or semi else 0
    # The bay leaves room for a full hall door and its two jambs.
    wing = right-d.hall_end
    minimum = max(1850, wing+1050 if closed or layout != 0 else wing)
    # Keep the dining pullback (2850) clear of the deeper modern sofa (820).
    maximum = right-left-margin-(3600 if traditional else 3670)
    if maximum < minimum or back-front < 3550:
        raise ValueError("day")
    width = max(minimum, min(maximum, round((.34,.39,.31)[layout]*(right-left))))
    from residential_edit import edited_width
    width = edited_width(width, minimum, maximum, back-front, right-left-margin)
    k = right-width
    r = k-margin
    if closed:
        d.wall(r,front,k,back)
    stop = d.hall_end+d.t if wing else right
    # Open kitchens keep three genuinely different access patterns: via
    # the salon, a free opening onto the landing, or a separate hinged door.
    open_hall = not closed and layout == 1
    d.wall(left,back,k if open_hall else stop,back+d.t)
    if open_hall and wing:
        d.wall(d.hall_end, back, stop, back+d.t)
    living = d.space("living", d.tr("Salon marocain", "Moroccan salon") if traditional
                     else d.tr("Séjour", "Living room"), box(left,front,r,back))
    kitchen_shape = box(k,front,right,back)
    if open_hall:
        kitchen_shape = kitchen_shape.union(box(k, back, d.hall_end, back+d.t))
    keep_clear = 0
    if guest_route and traditional and not closed:
        # The return of the sedari now borders the kitchen. Keep a clear
        # approach at the front in addition to the rear landing route.
        keep_clear = front+1000
    if semi:
        # Two solid wall segments flank an unframed opening. The threshold
        # belongs to the kitchen and add_limits redraws its measured clear width.
        head = back-1000
        sill = head-(1200,1500,1000)[layout]
        if guest_route and traditional:
            sill, head = front+600, front+1600
            keep_clear = head+100
        if sill-front < 600:
            raise ValueError("day")
        d.wall(r,front,k,sill)
        d.wall(r,head,k,back)
        kitchen_shape = kitchen_shape.union(box(r,sill,k,head))
    if wing:
        kitchen_shape = kitchen_shape.union(box(stop,back,right,d.recess))
    label = (d.tr("Cuisine fermée", "Closed kitchen") if closed else
             d.tr("Cuisine semi-ouverte", "Semi-open kitchen") if semi else
             d.tr("Cuisine ouverte", "Open kitchen"))
    kitchen = d.space("kitchen", label, kitchen_shape)
    # A separate kitchen door avoids crossing the salon. In an open plan,
    # some variants also have a direct kitchen route from the landing.
    if closed or layout == 2 and d.hall_end-k >= 1000:
        d.hinged(kitchen,hall,k+70,back,-1)
    if alternate and layout == 1 and closed:
        # The enclosed kitchen keeps its independent hall access. A second
        # door for serving the salon opens into the kitchen, off its counter.
        d.hinged(kitchen, living, back-2040, r, 1, vertical=True)
    if guest_route:
        # Reception before the stair landing. A solid return wall shields the
        # new door even when it and the street door are both wide open.
        entry = next(i for i, c in d.cells.items() if c["role"] == "entry")
        screen = (front+900, back-1200-d.t, left-d.t, back-1200)
        d.wall(*screen)
        shape = Polygon(d.cells[entry]["polygon"]).difference(box(*screen))
        d.room(entry, shape)
        d.cells[entry]["requested"] = round(shape.area/1e6, 2)
        d.hinged(living, entry, back-980, left-d.t, 1, vertical=True, opposite=True)
    else:
        d.hinged(living,hall,r-1010,back,-1,opposite=True)
    d.frontage(living,left,r,2100)
    d.frontage(kitchen,k,right-600,1150)
    if spec.kitchen == "courtyard":
        d.hinged(kitchen,0,stop+50,d.recess,-1,opposite=True)
        d.ops[-1]["court_access"] = True
    else:
        d.court_daylight(kitchen)
    d.item(kitchen,"counter",right-600,front+160,600,2150)
    d.item(kitchen,"fridge",right-600,front+2360,600,600)
    start = len(d.g["fixtures"])
    if traditional:
        _sedari(d,living,left,front,r,back,keep_clear=keep_clear)
    else:
        d.item(living,"sofa",left+10,front+300,810,1900)
    table = Table(4,r-1450,front+1400,False)
    for kind, contour, line in table.pieces():
        d.objects.append(dict(cell=living,kind=kind,polygon=contour[:-1]))
        d.g["fixtures"].append(contour)
        if line:
            d.g["fixtures"].append(line)
    if guest_route:
        # Free up the entrance side for the new door, including the real
        # drawn joinery. Do not mirror the kitchen or the facade openings.
        def flip(points):
            return [(left+r-x, y) for x, y in points]
        for obj in d.objects:
            if obj["cell"] == living:
                obj["polygon"] = flip(obj["polygon"])
        fixtures = d.g["fixtures"]
        fixtures[start:] = [flip(line) for line in fixtures[start:]]
    d.plan.update(furnishing=True, dining_seats=4)


def _screened(ground):
    """Require a solid shield across the entire street door's field of view.

    In this orthogonal layout the entrance is an edge strip. Intersect the
    convex hull of door and each room with the middle of the separating
    partition. Any gap must be fully shielded by a second solid return:
    all rays from the door to the gap cross its convex hull at that depth.
    """
    roles = {c["number"]: c["role"] for c in ground["cells"]}
    entry = next(c for c in ground["cells"] if c["role"] == "entry")
    door = next(o for o in ground["openings"] if o["kind"] == "door" and not o["b"]
                and o["a"] == entry["number"] and o["box"][1] == 0)
    if any({roles.get(o["a"]),roles.get(o["b"])} == {"entry","kitchen"} for o in ground["openings"]):
        return False
    left, _, right, _ = Polygon(entry["polygon"]).bounds
    half = ground["envelope"]["partition"]*500
    x = right+half if left < ground["width"]*500 else left-half
    section = LineString([(x,0),(x,ground["depth"]*1000)])
    walls = [Polygon(p) for p in ground["geometry"]["partitions"]]
    solid = union_all(walls)
    a, _, b, y = door["box"]
    origin = LineString([(a,y),(b,y)])
    for room in ground["cells"]:
        if room["role"] in ("bedroom","family","kitchen","living"):
            target = Polygon(room["polygon"])
            if not (target.bounds[2] < x < origin.bounds[0] or origin.bounds[2] < x < target.bounds[0]):
                return False
            gap = origin.union(target).convex_hull.intersection(section).difference(solid)
            if gap.is_empty:
                continue
            beam = origin.union(gap).convex_hull
            def blocks(wall):
                depth = wall.centroid.y
                if not y < depth < gap.bounds[1]:
                    return False
                across = LineString([(0, depth), (ground["width"]*1000, depth)])
                return solid.covers(beam.intersection(across))
            if not any(blocks(w) for w in walls):
                return False
    return True


def _run(plan):
    """Check a free, reachable 800 mm deep approach beside each bench."""
    seats = [Polygon(o["polygon"]) for o in plan["objects"] if o.get("style") == "sedari"]
    if not seats:
        return 0
    if len(seats) != 2 or seats[0].intersection(seats[1]).length != 700:
        raise ValueError("sedari")
    obstacles = union_all([Polygon(o["polygon"]) for o in plan["objects"]])
    floors = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    room = next(floors[c["number"]] for c in plan["cells"] if c["role"] == "living")
    reach = _reach(plan,floors,obstacles)
    swings = [Polygon(o["swing"]) for o in plan["openings"] if o["swing"]]
    length = 0
    for seat in seats:
        x,y,r,t = seat.bounds
        vertical = t-y > r-x
        length += max(t-y,r-x)
        mid = (t+y-700)/2 if vertical else (x+r)/2
        zones = ([box(a,mid-400,a+800,mid+400) for a in (x-800,r)] if vertical else
                 [box(mid-400,y-800,mid+400,y)])
        if not any(room.covers(z) and not obstacles.intersection(z).area
                   and not any(s.intersection(z).area for s in swings)
                   and not reach.is_empty and reach.distance(z.centroid) <= .01 for z in zones):
            raise ValueError("sedari")
    return round(length)


def measure(site, floors, *, day_index=None):
    """Read back the final mirrored drawings before accepting the option."""
    plan = floors[int(site.commercial) if day_index is None else day_index]
    roles = {c["number"]: c["role"] for c in plan["cells"]}
    doors = [o for o in plan["openings"] if o["kind"] == "door" and o["clear"] >= 800]
    court_doors = [o for o in doors if o.get("court_access")]
    direct = any(roles[o["a"]] == "kitchen" for o in court_doors)
    guests = [o for o in doors if {roles.get(o["a"]), roles.get(o["b"])} == {"entry", "living"}]
    service = [o for o in doors if {roles.get(o["a"]), roles.get(o["b"])} == {"living", "kitchen"}]
    if direct or guests or service:
        # A connected room does not prove its far doorway is accessible.
        # Trace each additional threshold from the street (or the stair above grade).
        spaces = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
        obstacles = union_all([Polygon(o["polygon"]) for o in plan["objects"]])
        reachable = _reach(plan, spaces, obstacles)
        if direct and (reachable.is_empty or any(reachable.distance(box(*o["box"]).centroid) > .01
                                                  for o in court_doors)):
            raise ValueError("court_route")
        for op in guests + service:
            if reachable.is_empty or reachable.distance(box(*op["box"]).centroid) > .01:
                raise ValueError("day_route")
        if guests and site.kitchen in ("open", "semi"):
            # The rotated bench must also leave 800 mm across the shared edge.
            salon, cooking = [next(spaces[i] for i in roles if roles[i] == role)
                              for role in ("living", "kitchen")]
            if not reachable.intersects(salon.boundary.intersection(cooking.boundary)):
                raise ValueError("day_route")
    hall = any({roles.get(o["a"]),roles.get(o["b"])} == {"corridor","kitchen"} for o in doors)
    rooms = {c["role"]: Polygon(c["polygon"]) for c in plan["cells"]}
    closed = hall and rooms["living"].distance(rooms["kitchen"]) >= site.partition
    opening = max((o["clear"] for o in plan["openings"] if o["kind"] == "open"
                   and {roles[o["a"]], roles[o["b"]]} == {"living", "kitchen"}), default=0)
    if site.kitchen == "semi":
        wall = union_all([Polygon(p) for p in plan["geometry"]["partitions"]])
        shared = wall.intersection(rooms["living"].boundary).intersection(
            rooms["kitchen"].buffer(site.partition + .01, join_style="mitre"))
        if not 1000 <= opening <= 1500 or shared.length < 1500:
            raise ValueError("profile")
    family = any(c["role"] == "family" for p in floors for c in p["cells"])
    sedari = _run(plan)
    screened = _screened(floors[0])
    edges = {c["number"]: c["role"] for c in floors[0]["cells"]}
    street = {edges[o["a"]] for o in floors[0]["openings"] if o["kind"] == "door"
              and not o["b"] and o["box"][1] == 0}
    shop = {"entry","retail"} <= street
    if (closed != (site.kitchen in ("closed", "courtyard")) or direct != (site.kitchen == "courtyard")
            or (not closed and opening < 800) or (closed and opening)
            or site.reception == "both" and not family or (site.reception != "modern") != bool(sedari)
            or (site.privacy or guests) and not screened
            or shop != (site.commercial and (not getattr(site, "garage", 0) or getattr(site, "combined", False)))):
        raise ValueError("profile")
    return dict(reception=site.reception, kitchen=site.kitchen, privacy=site.privacy,
                guest_door=bool(guests), service_door=bool(service),
                sedari_length_mm=sedari, family_room=family, kitchen_closed=closed, kitchen_opening_mm=opening,
                kitchen_court_door=direct, entrance_screened=screened, shop_independent_entry=shop)
