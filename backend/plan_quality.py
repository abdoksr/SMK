"""Independent geometric gate for SMK sketches. All geometry is in millimetres.

The checks use the physical footprints, not their rounded display areas or SVG
symbols. A dimensionless boundary between open uses has no jambs. A real door
loses 50 mm on both sides. Access checks a 0.8 m diameter disc from the street
into each space, with doors open. These are project criteria, not code compliance.
"""
from itertools import combinations
from math import isfinite

from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.errors import GEOSException
from wc_clearance import COMPACT, MARGIN, STANDARD, USE, front_square

EPS = 0.001  # mm. Permit an exact 800 mm throat to keep a nonempty centre path.
PASSAGE = 800
FRAME = 50
NIGHT_WINDOW = 2500


def _number(value):
    n = float(value)
    if not isfinite(n):
        raise ValueError("Non-finite coordinate")
    return n


def _polygon(points):
    # A cell is encoded as a list of vertices with an implicit closing edge.
    vertices = [(_number(x), _number(y)) for x, y in points]
    if vertices and vertices[-1] == vertices[0]:
        vertices.pop()
    if len(vertices) < 3 or len(set(vertices)) != len(vertices):
        return None
    shape = Polygon(vertices)
    return shape if shape.is_valid and shape.area > EPS and shape.exterior.is_ring else None


def _contacts(shape, bounds, horizontal):
    """Which full edges of an opening are supported by the target room?"""
    x, y, r, t = bounds
    sides = ([(x, y), (r, y)], [(x, t), (r, t)]) if horizontal else (
        [(x, y), (x, t)], [(r, y), (r, t)])
    return {i for i, pts in enumerate(sides) if shape.boundary.covers(LineString(pts))}


def _channel(bounds, horizontal, clear, outside):
    """Add a runway at the street so that erosion also tests crossing the entrance."""
    x, y, r, t = bounds
    if horizontal:
        cx = (x+r)/2
        x, r = cx-clear/2, cx+clear/2
        if outside:
            y, t = (y-PASSAGE, t) if y == 0 else (y, t+PASSAGE)
    else:
        cy = (y+t)/2
        y, t = cy-clear/2, cy+clear/2
        if outside:
            x, r = (x-PASSAGE, r) if x == 0 else (x, r+PASSAGE)
    return box(x, y, r, t)


def _reachable_centres(cells, throats, objects, outside):
    # Erode the union once so a door can connect rooms on either side.
    # Eroding each room first would seal every opening.
    usable = union_all([*cells.values(), *throats]).difference(union_all(objects))
    centres = usable.buffer(-PASSAGE/2+EPS, quad_segs=64)
    return union_all([part for part in get_parts(centres) if part.intersects(outside)])


def _accessible(cells, throats, objects, outside):
    reached = _reachable_centres(cells, throats, objects, outside)
    return _reached_rooms(cells, reached)


def _reached_rooms(cells, reached):
    return {i for i, cell in cells.items() if reached.intersects(cell.buffer(-PASSAGE/2+EPS))}


def private_route(plan, *, via_living=False):
    """Check an audited floor, restricting travel to the permitted rooms.

    An open joint can be narrower than the circulation disc. Check the
    declared links AND erode the actual circulation space, minus furniture.
    Test one bedroom at a time so no bedroom can be used as a shortcut.
    """
    roles = {c["number"]: c["role"] for c in plan["cells"]}
    if not {"entry", "corridor"} <= set(roles.values()):
        return True  # no separate entrance/hall pair on this floor
    passage = {"entry", "corridor"}
    if via_living:
        passage.add("living")
    through = {i for i, role in roles.items() if role in passage}
    bedrooms = {i for i, role in roles.items() if role == "bedroom"}
    corridor = {i for i, role in roles.items() if role == "corridor"}
    geometry = {c["number"]: Polygon(c["polygon"]) for c in plan["cells"]}
    contents = [Polygon(o["polygon"]) for o in plan["objects"]]
    links, channels, outside = {}, [], []
    start = set()
    for op in plan["openings"]:
        if op["kind"] not in ("door", "open") or op["clear"] < PASSAGE:
            continue
        a, b = op["a"], op["b"]
        if not a:
            a, b = b, a
        if not b and (roles[a] != "entry" or op["kind"] != "door"):
            continue
        x, y, r, t = op["box"]
        if b:
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
        if x != r and y != t:
            throat = _channel(op["box"], r-x > t-y, op["clear"], not b)
            channels.append((a, b, throat))
            if not b:
                start.add(a)
                outside.append(throat.difference(box(0, 0, plan["width"]*1000, plan["depth"]*1000)))
    if not start:
        return False
    visited, todo = set(start), list(start)
    while todo:
        for neighbour in links.get(todo.pop(), ()):
            if neighbour in through and neighbour not in visited:
                visited.add(neighbour)
                todo.append(neighbour)
    if not corridor <= visited or any(not links.get(n, set()) & visited for n in bedrooms):
        return False

    def reached(ids):
        throats = [shape for a, b, shape in channels if a in ids and (not b or b in ids)]
        return _accessible({k: geometry[k] for k in ids}, throats, contents, union_all(outside))

    return corridor <= reached(visited) and all(i in reached(visited | {i}) for i in bedrooms)


def audit(plan, lang="fr"):
    """Return JSON-safe findings. A malformed or unreadable plan never passes."""
    issues = []

    def report(code, location, fr, en, remedy, solution, warning=False):
        issues.append(dict(id=code, severity="warning" if warning else "critical",
                           location=str(location), message=fr if lang == "fr" else en,
                           suggestion=remedy if lang == "fr" else solution))

    try:
        _check(plan, report, lang)
    except (KeyError, TypeError, IndexError, ValueError, ArithmeticError, GEOSException):
        report("INVALID_MODEL", "Plan", "Données géométriques invalides.", "Invalid geometric data.",
               "Vérifier les unités, coordonnées et références des objets.",
               "Check units, coordinates and object references.")
    return issues


def _check(plan, report, lang):
    def tr(fr, en):
        return fr if lang == "fr" else en

    width, height = (round(_number(plan[k])*1000, 6) for k in ("width", "depth"))
    envelope = plan["envelope"]
    wall, partition = (round(_number(envelope[k])*1000, 6) for k in ("wall", "partition"))
    minimum = max(PASSAGE, _number(envelope.get("min_door") or 0)*1000)
    if (not 0 < 2*wall < min(width, height) or partition <= 0 or
            any(abs(_number(envelope.get(k, n/1000))*1000-n) > EPS
                for k, n in (("width", width), ("depth", height)))):
        raise ValueError("Envelope mismatch")
    outer = box(0, 0, width, height)
    inside = box(wall, wall, width-wall, height-wall)
    if plan.get("footprint") or plan.get("courtyard"):
        from extended_geometry import envelope_shapes
        outer, inside = envelope_shapes(plan)
        if (not outer.is_valid or not inside.is_valid or not outer.covers(inside)
                or outer.bounds != (0, 0, width, height)):
            raise ValueError("Invalid footprint")
    ring = outer.difference(inside)
    cells, names, bedrooms = {}, {}, set()
    fabric, objects, swings, throats = [], [], [], []
    windows, borders = {}, {}
    entrances = []
    shape_invalid = False

    def shape(points, where):
        nonlocal shape_invalid
        polygon = _polygon(points)
        if polygon is None:
            shape_invalid = True
            report("INVALID_POLYGON", where, "Contour invalide ou de surface nulle.",
                   "Invalid or empty contour.", "Corriger les sommets et fermer le contour.",
                   "Correct vertices and close the outline.")
        return polygon

    for row in plan["cells"]:
        i, name = row["number"], row["name"]
        if not isinstance(i, int) or i <= 0 or i in names:
            raise ValueError("Cell number")
        names[i] = name
        p = shape(row["polygon"], name)
        if p is None:
            continue
        cells[i] = p
        if row["role"] == "bedroom":
            bedrooms.add(i)
        if not inside.covers(p):
            report("OUTSIDE", name, "La pièce dépasse l’enveloppe intérieure.", "Room outside interior.",
                   "Respecter la face intérieure des murs.", "Keep the room inside the wall faces.")
        target = _number(row["requested"])*1_000_000
        if target <= 0 or abs(p.area-target) > target*.05+EPS:
            report("AREA_TOLERANCE", name, "Écart de surface supérieur à 5 %.", "Area differs by more than 5%.",
                   "Revoir la répartition ou soumettre un ajustement.", "Revise the layout or propose an adjustment.")
        if abs(_number(row["area_mm2"])-p.area) > EPS or (
                "area" in row and abs(_number(row["area"])*1_000_000-p.area) > 5000+EPS):
            report("AREA_MISMATCH", name, "Surface incohérente avec le contour.", "Area differs from contour.",
                   "Recalculer la surface sur le polygone.", "Recalculate the polygon area.")
        fabric.append(("cell", name, p))

    if not names:
        raise ValueError("Empty plan")
    if not shape_invalid and "area" in plan and abs(
            _number(plan["area"])*1_000_000 - sum(c.area for c in cells.values())) > 5000+EPS:
        report("TOTAL_AREA", "Plan", "Total des surfaces incohérent.", "Total area mismatch.",
               "Additionner les surfaces exactes avant arrondi.", "Sum unrounded areas before displaying.")

    for key, allowed, label in (("walls", ring, tr("Mur", "Wall")),
                                ("partitions", inside, tr("Cloison", "Partition"))):
        for index, points in enumerate(plan["geometry"][key], 1):
            where = f"{label} {index}"
            p = shape(points, where)
            if p is None:
                continue
            if not allowed.covers(p):
                report("WALL_POSITION", where, "Paroi hors de sa zone.", "Wall outside its zone.",
                       "Rectifier la position ou l’épaisseur.", "Correct position or thickness.")
            if key == "partitions":
                x, y, r, t = p.bounds
                if not p.equals(box(x, y, r, t)) or min(abs(r-x-partition), abs(t-y-partition)) > EPS:
                    report("PARTITION_THICKNESS", where, "Épaisseur de cloison incohérente.",
                           "Incorrect partition thickness.", "Appliquer l’épaisseur prévue au programme.",
                           "Use the partition thickness in the brief.")
            fabric.append(("wall", where, p))

    if shape_invalid:
        return
    for index, obj in enumerate(plan["objects"], 1):
        i, kind = obj["cell"], obj["kind"]
        where = f"{names[i]} · {kind} {index}"
        p = shape(obj["polygon"], where)
        if p is None:
            continue
        if not cells[i].covers(p):
            report("OBJECT_OUTSIDE", where, "Équipement hors de sa pièce.", "Fixture outside its room.",
                   "Déplacer l’équipement dans sa pièce.", "Move the fixture into its room.")
        objects.append((i, kind, where, p))
    for (_, _, a, one), (_, _, b, two) in combinations(objects, 2):
        if one.intersection(two).area > EPS:
            report("COLLISION", f"{a} / {b}", "Équipements superposés.", "Overlapping fixtures.",
                   "Repositionner les équipements.", "Move the fixtures apart.")

    # Stored pre-P5 plans remain readable with their original checks.
    wc_rooms = {c["number"] for c in plan["cells"] if c["role"] == "wc" and "wc_clearance_mm" in plan}
    for index, op in enumerate(plan["openings"], 1):
        label = tr("Ouverture", "Opening") + f" {index}"
        kind, a, b = op["kind"], op["a"], op["b"]
        first = cells[a] if a else outer
        second = cells[b] if b else outer
        outside = a == 0 or b == 0
        bounds = tuple(map(_number, op["box"]))
        x, y, r, t = bounds
        horizontal = r-x > t-y
        length, depth = max(r-x, t-y), min(r-x, t-y)
        if kind not in ("window", "door", "open") or a == b or length <= 0 or depth < 0:
            raise ValueError("Opening")
        faces_a, faces_b = (_contacts(face, bounds, horizontal) for face in (first, second))
        valid = any(i != j for i in faces_a for j in faces_b)
        if not depth and kind == "open" and not outside:
            edge = LineString([(x, y), (r, t)])
            pair = frozenset((a, b))
            fragments = borders.setdefault(pair, [])
            if any(edge.intersection(segment).length > EPS for segment in fragments):
                report("DUPLICATE_BOUNDARY", label, "Limite ouverte dessinée plusieurs fois.",
                       "Duplicated open boundary.", "Supprimer le segment en double.",
                       "Remove the duplicate segment.")
            fragments.append(edge)
        else:
            valid = valid and abs(depth-(wall if outside or plan.get("courtyard") in (a, b) else partition)) <= EPS
            if depth:
                fabric.append(("opening", label, box(*bounds)))
        if not valid or (kind == "window" and not outside and plan.get("courtyard") not in (a, b)):
            report("OPENING_POSITION", label, "Ouverture sans appui correct sur les deux faces.",
                   "Opening does not meet its two faces.", "Recaler la baie dans la bonne paroi.",
                   "Align the opening with its wall and adjacent rooms.")
            continue
        if kind == "window":
            windows.setdefault(a or b, []).append(box(*bounds))
            continue
        if not depth:
            continue  # The eroded union checks all open boundaries jointly.
        clear = _number(op["clear"])
        required = minimum if kind == "door" else PASSAGE
        geometric = length - (2*FRAME if kind == "door" else 0)
        if clear+EPS < required or clear > geometric+EPS:
            report("DOOR_WIDTH", label, f"Passage libre requis de {required:g} mm après huisseries.",
                   f"Required clear width after frames is {required:g} mm.",
                   "Élargir la baie ou rectifier les huisseries.", "Widen the opening or correct the frames.")
        clear = min(clear, geometric)
        if clear > 0:
            throat = _channel(bounds, horizontal, clear, outside)
            throats.append(throat)
            if outside:
                # A door to the recessed court is not a second street
                # entrance. Keep the checks on support, swing and clear width.
                court = plan.get("court_mm") if plan.get("extended") == "stepped_levels" else None
                if not (court and kind == "door" and op.get("court_access") is True
                        and horizontal and court[0] <= x < r <= court[2] and t == court[1]
                        and t < height and outer.disjoint(box(x, t+1, r, t+PASSAGE))):
                    entrances.append(throat.difference(outer))
        if kind == "door" and (not op.get("sliding") or op.get("swing")):
            swing = shape(op.get("swing", []), label)
            if swing is not None:
                owners = [cells[i] for i in (a, b) if i]
                contained = any(room.covers(swing) for room in owners)
                if op.get("compact_fold") or (op.get("folding") and a in wc_rooms):
                    # The compact track lies inside this opening. Reconstruct
                    # the full sweep, including the reveal, and reject a tiny
                    # or relocated polygon even when the recorded width fits.
                    assembly = COMPACT if op.get("compact_fold") else STANDARD
                    expected, _ = assembly.layout(bounds, first)
                    contained = (a in wc_rooms and op.get("folding") and not op.get("sliding")
                                 and length-2*assembly.stack == clear
                                 and first.union(box(*bounds)).covers(swing)
                                 and swing.equals(Polygon(expected)))
                if swing.distance(box(*bounds)) > EPS or not contained:
                    report("DOOR_SWING", label, "Débattement hors de la pièce.", "Door swing outside the room.",
                           "Vérifier la paumelle et le sens d’ouverture.", "Check the hinge and swing direction.")
                swings.append((label, swing))
    for (i, one), (j, two) in combinations(cells.items(), 2):
        common = one.boundary.intersection(two.boundary)
        if common.length > EPS and common.difference(union_all(borders.get(frozenset((i, j)), []))).length > EPS:
            report("MISSING_BOUNDARY", f"{names[i]} / {names[j]}", "Limite sans paroi ni liaison déclarée.",
                   "Shared edge without a partition or open connection.",
                   "Ajouter une cloison ou déclarer la limite ouverte.", "Add a partition or declare this open edge.")
    for (k, a, one), (m, b, two) in combinations(fabric, 2):
        if one.intersects(two) and one.intersection(two).area > EPS:
            code = "DUPLICATE_WALL" if k == m == "wall" and one.equals(two) else "OVERLAP"
            report(code, f"{a} / {b}", "Superposition d’éléments du plan.", "Overlapping plan elements.",
                   "Supprimer les doublons ou corriger les contours.", "Remove duplicates or adjust the outlines.")
    if union_all([q for _, _, q in fabric]).symmetric_difference(outer).area > EPS:
        report("COVERAGE", "Plan", "Vide inexpliqué ou débordement de l’enveloppe.",
               "Unassigned area or envelope overflow.", "Vérifier les raccords des murs et les seuils.",
               "Check wall joints and thresholds.")
    for index, (label, swing) in enumerate(swings):
        for where, p in swings[:index] + [(name, q) for _, _, name, q in objects]:
            if swing.intersection(p).area > EPS:
                report("SWING_COLLISION", f"{label} / {where}", "Débattement obstrué.", "Obstructed door swing.",
                       "Déplacer la porte ou l’obstacle.", "Move the door or obstacle.")

    bedrooms.update(i for i, kind, _, _ in objects if kind == "bed")
    for i in sorted(bedrooms):
        if not windows.get(i):
            report("NIGHT_WINDOW", names[i], "Espace de nuit sans fenêtre extérieure.",
                   "Sleeping area without an exterior window.", "Prévoir une baie côté façade.",
                   "Provide an exterior window.")
    for i, kind, where, footprint in objects:
        if kind == "bed" and windows.get(i) and min(footprint.distance(w) for w in windows[i]) > NIGHT_WINDOW+EPS:
            report("BED_WINDOW", where, "Lit à plus de 2,50 m de la fenêtre.", "Bed over 2.50 m from the window.",
                   "Rapprocher le lit ou proposer une autre fenêtre.", "Move the bed closer or add another window.")
        if kind == "shower" and windows.get(i):
            gap = min(footprint.distance(w) for w in windows[i])
            if gap < 300:
                report("SHOWER_WINDOW", where, "Douche à proximité immédiate d’une fenêtre.",
                       "Shower next to a window.", "Éloigner la douche de la baie.",
                       "Move the shower away from the opening.", warning=gap > EPS)

    level = plan.get("level")
    if level and (level["index"] in (1, 2) or
                  (level["index"] in (3, 4) and plan.get("extended") == "stepped_levels")):
        # Above grade the checked stair, never a fictitious street door, is the origin.
        stairs = level["stairs"]
        matches = [c["number"] for c in plan["cells"] if c["role"] == "stairs"]
        expected = box(*stairs["box"])
        if stairs.get("kind") == "l":
            from corner_stair import footprint
            actual = footprint(stairs)
            if actual.bounds != expected.bounds or not Polygon(stairs["opening_polygon"]).equals(actual):
                raise ValueError("Invalid L opening")
            expected = actual
        if (entrances or matches != [stairs["cell"]] or stairs["down"] is not True
                or not cells[stairs["cell"]].equals(expected)):
            raise ValueError("Invalid upper landing")
        entrances.append(cells[stairs["cell"]])
    if not entrances:
        report("NO_ENTRANCE", "Plan", "Aucune entrée extérieure.", "Missing entrance.",
               "Ajouter une porte d’entrée.", "Provide an entrance.")
    else:
        centres = _reachable_centres(cells, throats, [p for _, _, _, p in objects], union_all(entrances))
        reached = _reached_rooms(cells, centres)
        for i in wc_rooms:
            pans = [p for n, kind, _, p in objects if n == i and kind == "toilet"]
            doors = [o for o in plan["openings"] if o["kind"] == "door" and i in (o["a"], o["b"])]
            zone = front_square(cells[i], pans[0]) if len(pans) == 1 else None
            if (plan["wc_clearance_mm"] != USE or zone is None or not cells[i].covers(zone)
                    or len(doors) != 1 or centres.is_empty or centres.distance(zone.centroid) > EPS
                    or any(zone.intersection(p).area > EPS for _, _, _, p in objects)
                    or any(zone.intersection(p).area > EPS for _, p in swings)
                    or (doors[0].get("folding") and (not doors[0].get("swing") or
                        zone.distance(Polygon(doors[0]["swing"])) < MARGIN))):
                report("WC_CLEARANCE", names[i],
                       "Zone de 80 × 80 cm devant la cuvette non dégagée ou inaccessible.",
                       "The 800 × 800 mm square in front of the toilet is obstructed or unreachable.",
                       "Revoir la profondeur du WC, la porte et le passage libre après huisserie.",
                       "Review WC depth, door operation and clear width after framing.")
        for i in sorted(cells.keys()-reached):
            report("UNREACHABLE", names[i], "Aucun chemin libre de 800 mm depuis l’accès.",
                   "No continuous 800 mm route from the access point.", "Dégager un passage et vérifier les seuils.",
                   "Clear a route and check the thresholds.")
