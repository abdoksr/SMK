"""Additional, advisory use checks on a generated millimetre plan.

SMK's 800 mm passage is also used as a *study assumption* for a clear,
reachable square at a fitting. It is neither a code requirement nor a claim
about accessibility. The geometric gate in plan_quality remains independent.
"""
from itertools import combinations

from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.errors import GEOSException

from plan_quality import EPS, PASSAGE, _channel


NAMES = {"bed": ("Lit", "Bed"), "wardrobe": ("Placard", "Wardrobe"), "fridge": ("Réfrigérateur", "Fridge"),
         "storage": ("Rangement", "Storage"), "basin": ("Lavabo", "Basin"),
         "toilet": ("WC", "Toilet"), "shower": ("Douche", "Shower")}
WET = {"bath", "wc", "kitchen"}
DAY = {"living", "office", "meeting", "reception", "kitchen"}


def bed_offset(depth, wardrobe, preferred=350):
    """Move only as far as necessary to leave 800 mm facing the wardrobe."""
    free = depth - 1400 - wardrobe
    return min(preferred, max(50, free-PASSAGE))


def _reach(plan, floors, obstacles):
    """Origins are the outside of an entry threshold or an upper landing."""
    passages, origins = [], []
    shell = box(0, 0, plan["width"]*1000, plan["depth"]*1000)
    for op in plan["openings"]:
        if op["kind"] == "window":
            continue
        x, y, r, t = op["box"]
        if x == r or y == t:
            continue  # contiguous open uses already share a walkable floor
        outside = 0 in (op["a"], op["b"])
        width = min(op["clear"], max(r-x, t-y) - (100 if op["kind"] == "door" else 0))
        if width < PASSAGE:
            continue
        channel = _channel(op["box"], r-x > t-y, width, outside)
        passages.append(channel)
        if outside:
            origins.append(channel.difference(shell))
    if plan.get("level", {}).get("index", 0):
        origins = [floors[plan["level"]["stairs"]["cell"]]]
    walk = union_all([*floors.values(), *passages]).difference(obstacles)
    centres = walk.buffer(-PASSAGE/2 + EPS, quad_segs=64)
    entry = union_all(origins)
    return union_all([region for region in get_parts(centres) if region.intersects(entry)])


def _fronts(obj, shape, room):
    """Sample the usable sides of actual symbols, including mirrored drawings.

    A toilet is approached from its short end, a bed from a long side.
    A shower has no explicit front in the source drawing. For small fixtures
    allow a shift towards the room, keeping the fixture centre in the strip.
    """
    if obj.get("approach"):
        yield Polygon(obj["approach"])
        return
    x, y, r, t = shape.bounds
    kind = obj["kind"]
    w, h = r-x, t-y
    for vertical, lo, hi, a, b in ((False, x, r, y, t), (True, y, t, x, r)):
        if kind != "shower" and hi-lo != (min(w, h) if kind == "toilet" else max(w, h)):
            continue
        starts = [(lo + hi - PASSAGE)/2, lo, hi-PASSAGE]
        if hi-lo < PASSAGE:
            i = int(vertical)
            starts.append(max(room.bounds[i], min(starts[0], room.bounds[i+2]-PASSAGE)))
        for start in dict.fromkeys(starts):
            if not start <= (lo+hi)/2 <= start+PASSAGE and hi-lo < PASSAGE:
                continue
            for cross in (a-PASSAGE, b):
                left, bottom = (cross, start) if vertical else (start, cross)
                yield box(left, bottom, left+PASSAGE, bottom+PASSAGE)


def _private_routes(plan, rooms):
    """Find separate bedrooms requiring passage through a living room or kitchen."""
    starts = {o["a"] or o["b"] for o in plan["openings"]
              if o["kind"] == "door" and 0 in (o["a"], o["b"])}
    if plan.get("level", {}).get("index", 0):
        starts = {plan["level"]["stairs"]["cell"]}
    graph = {i: set() for i in rooms}
    for op in plan["openings"]:
        i, j = op["a"], op["b"]
        if i and j and op["kind"] != "window" and op["clear"] >= PASSAGE:
            graph[i].add(j)
            graph[j].add(i)

    def visit(avoid):
        seen, rest = set(), list(starts)
        while rest:
            node = rest.pop()
            if node in seen or rooms[node]["role"] in avoid:
                continue
            seen.add(node)
            rest.extend(graph[node] - seen)
        return seen

    crossing = visit(set()) - visit({"living", "kitchen"})
    return [room["name"] for i, room in rooms.items() if room["role"] == "bedroom" and i in crossing]


def _check(plan, lang, add):
    def tr(fr, en):
        return fr if lang == "fr" else en

    rooms = {c["number"]: c for c in plan["cells"]}
    floors = {n: Polygon(c["polygon"]) for n, c in rooms.items()}
    if not rooms or any(not p.is_valid or p.area <= EPS for p in floors.values()):
        raise ValueError("Room")
    fittings = [(obj, Polygon(obj["polygon"])) for obj in plan["objects"]]
    solids = union_all([p for _, p in fittings])
    reached = _reach(plan, floors, solids)

    def name(i):
        return rooms[i]["name"] if i else tr("Extérieur", "Outside")

    def label(obj):
        place = name(obj["cell"])
        item = tr(*NAMES.get(obj["kind"], ("Mobilier", "Furniture")))
        return place if place.casefold() == item.casefold() else place + " · " + item

    swings = [(name(o["a"]) + " / " + name(o["b"]), Polygon(o["swing"]))
              for o in plan["openings"] if o.get("swing")]
    for door in plan["openings"]:
        if door.get("compact_fold"):
            add("FOLDING_DETAIL", name(door["a"]),
                tr(f"Porte pliante compacte proposée. Passage net étudié de {door['clear']} mm.",
                   f"Proposed compact folding door. Assumed clear opening of {door['clear']} mm."),
                tr("Par côté, profil de 12 mm, quatre panneaux de 8 mm et jeux de 6 mm. "
                   "Confirmer le rail dans le tableau et la quincaillerie.",
                   "Each stack allows a 12 mm frame, four 8 mm panels and 6 mm play. "
                   "Verify the recessed track and hardware."))
        elif door.get("folding"):
            add("FOLDING_DETAIL", name(door["a"]),
                tr(f"Porte pliante proposée. Passage net étudié de {door['clear']} mm.",
                   f"Proposed bifold door. Assumed clear opening of {door['clear']} mm."),
                tr("Par côté, 50 mm réservés au profil de 12 mm, aux deux panneaux de 16 mm et aux jeux de 6 mm. Quincaillerie à confirmer.",
                   "Each 50 mm return includes a 12 mm frame, two 16 mm panels and 6 mm play. Verify hardware."))
    if plan.get("furnishing"):
        kinds = [obj["kind"] for obj, _ in fittings]
        if "fridge" not in kinds:
            add("FRIDGE_MISSING", tr("Cuisine", "Kitchen"),
                tr("Aucun module de réfrigérateur de 60 cm n’a pu être placé.",
                   "No 600 mm fridge module could be placed."),
                tr("Revoir le linéaire hors baie, évier et plaque.", "Recheck the run clear of windows, sink and hob."))
        seats = plan.get("dining_seats", 4)
        if kinds.count("dining_table") != 1 or kinds.count("dining_chair") != seats:
            add("DINING_MISSING", tr("Séjour", "Living room"),
                tr(f"Le groupe de repas à {seats} places n’a pas trouvé de position vérifiée.",
                   f"No verified position found for the {seats}-seat dining group."),
                tr("Examiner l’espace libre et le recul des chaises.", "Review free floor space and chair clearance."))
    for (a, p), (b, q) in combinations(swings, 2):
        if p.intersection(q).area > EPS:
            add("SWING_COLLISION", a + " · " + b,
                tr("Les débattements des deux portes se croisent.", "The door swings overlap."),
                tr("Décaler une baie ou revoir le sens d’ouverture.", "Offset a door or change its swing."), True)
    for obj, shape in fittings:
        for door, sweep in swings:
            if sweep.intersection(shape).area > EPS:
                add("SWING_COLLISION", door + " · " + label(obj),
                    tr("Le vantail heurte un équipement.", "The door hits a fitting."),
                    tr("Déplacer la porte ou l’équipement.", "Move the door or the fitting."), True)
        if obj["kind"] not in NAMES:
            continue
        floor = floors[obj["cell"]]
        accessible = False
        for front in _fronts(obj, shape, floor):
            if (not floor.covers(front) or reached.is_empty or reached.distance(front.centroid) > EPS
                    or solids.intersection(front).area > EPS):
                continue
            accessible = True
            if not any(s.intersection(front).area > EPS for _, s in swings):
                break
        else:
            if accessible:
                add("APPROACH_SWING", label(obj),
                    tr("Le débattement empiète sur la zone d’usage étudiée de 80 × 80 cm.",
                       "Door swing enters the assumed 80 × 80 cm use area."),
                    tr("Vérifier l’usage porte fermée ou étudier une porte coulissante avec recul.",
                       "Check use with door shut or study a slider with space for the panel."))
            else:
                add("FITTING_ACCESS", label(obj),
                    tr("Aucune zone d’usage accessible de 80 × 80 cm trouvée sur les faces testées.",
                       "No reachable 80 × 80 cm use area found on the tested sides."),
                    tr("Dégager l’équipement et son chemin d’accès. Dimensions indicatives SMK.",
                       "Clear the fitting and its approach. Indicative SMK dimensions."))

    windows = {n for op in plan["openings"] if op["kind"] == "window"
               and (0 in (op["a"], op["b"]) or plan.get("courtyard") in (op["a"], op["b"]))
               for n in (op["a"], op["b"]) if n}
    for i, c in rooms.items():
        if i in windows:
            continue
        if c["role"] == "wc":
            add("AIR_LIGHT", name(i),
                tr("WC aveugle. Hypothèse d’extraction mécanique et d’éclairage artificiel.",
                   "Windowless WC. Mechanical ventilation and artificial lighting assumed."),
                tr("Valider l’arrivée d’air et le rejet de l’extraction. Réseau non dessiné.",
                   "Verify replacement air and exhaust discharge. Ducting is not modelled."))
            continue
        if c["role"] in WET:
            add("AIR_LIGHT", name(i),
                tr("Sans fenêtre propre sur façade ou patio. Éclairage et ventilation à étudier.",
                   "No dedicated façade or patio window. Review daylight and ventilation."),
                tr("Étudier une baie, la lumière empruntée et le principe d’extraction.",
                   "Assess a window, borrowed light and an extract route."))
        elif c["role"] in DAY | {"bedroom"}:
            add("DAYLIGHT", name(i), tr("Aucune fenêtre directe repérée.", "No direct window detected."),
                tr("Revoir l’implantation et l’éclairage naturel.", "Review layout and natural lighting."))

    through = _private_routes(plan, rooms)
    if through:
        add("NIGHT_ROUTE", ", ".join(through),
            tr("L’accès aux chambres traverse le séjour ou la cuisine.",
               "Bedrooms are reached through the living room or kitchen."),
            tr("Étudier un accès direct depuis l’entrée ou le palier au dégagement de nuit.",
               "Consider a private hall directly off the entrance or landing."))

    # Screens are walls or tall storage. Internal doors are assumed open.
    g = plan["geometry"]
    screens = union_all([Polygon(p) for p in g["walls"]+g["partitions"]]
                        + [s for obj, s in fittings if obj["kind"] == "wardrobe"])
    viewpoints = [box(*o["box"]).centroid for o in plan["openings"]
                  if o["kind"] == "door" and 0 in (o["a"], o["b"])]
    for obj, shape in fittings:
        if obj["kind"] not in ("bed", "shower", "toilet"):
            continue
        if any(not LineString([p, shape.centroid]).intersects(screens) for p in viewpoints):
            add("ENTRANCE_VIEW", label(obj),
                tr("Vue directe possible depuis l’entrée, portes ouvertes.",
                   "Possible direct view from the entrance with doors open."),
                tr("Étudier un décalage de la baie ou un écran sans gêner le passage.",
                   "Consider shifting the opening or adding a screen clear of the route."))


def review(plan, lang="fr"):
    """Return a fresh diagnostic without altering a stored study or its digest."""
    findings = []

    def add(code, where, message, suggestion, critical=False):
        findings.append(dict(id=code, severity="critical" if critical else "warning",
                             location=where, message=message, suggestion=suggestion))

    try:
        _check(plan, lang, add)
    except (ValueError, TypeError, KeyError, IndexError, GEOSException, ArithmeticError):
        add("COMFORT_UNAVAILABLE", "Plan",
            "Contrôle d’usage impossible." if lang == "fr" else "Unable to check usage.",
            "Vérifier les contours et ouvertures." if lang == "fr" else "Check outlines and openings.", True)
    return findings


def furnish_entrance(plan, entry, studio=False):
    """Fit full-height storage to a solid return in the entrance.

    Called before reflection. Storage is drawn, included in usable-route tests
    and survives export as furniture. Leave a full passage beside the cabinet
    and clear of the front door's swept sector.
    """
    zone = Polygon(next(c["polygon"] for c in plan["cells"] if c["number"] == entry))
    x, y, right, top = map(round, zone.bounds)
    door = next(o for o in plan["openings"] if o["a"] == entry and not o["b"])
    if studio:
        # A shallow bookcase against the façade opens to the side facing
        # the bathroom. Leave the whole approach to the sliding door free.
        # Keep a 5 mm fitting allowance beyond the jamb. Compact units
        # of 150–320 mm depth are for small items rather than coat hangers.
        start = door["box"][2]+5
        depth = min(320, 10*((right-start-PASSAGE)//10))
        if depth < 150:
            return
        outside = start+depth
        bottom = top-700
        shelf = box(start, bottom, outside, top)
        support = LineString([(start, top), (outside, top)])
        fronts = [(outside-35, bottom), (outside-35, top)]
    else:
        # The coat cupboard backs onto the wall on the bedroom side.
        if right-x < 1450 or top-y < 2600:
            return
        # Leave the mouth of a head-on hall clear. A further bay against
        # this return can then be fitted without narrowing the passage.
        at_foot = any(c["role"] == "corridor" and
                      zone.boundary.intersection(Polygon(c["polygon"]).boundary).intersection(
                          LineString([(x, y), (right, y)])).length >= PASSAGE
                      for c in plan["cells"])
        bottom = y+400
        if at_foot and top-y >= 1500+PASSAGE+door["clear"]:
            upper = box(right-580, y+1500, right, y+2500)
            if zone.covers(upper) and Polygon(door["swing"]).distance(upper) >= 50:
                bottom = y+1500
        shelf = box(right-580, bottom, right, bottom+1000)
        support = LineString([(right, bottom), (right, bottom+1000)])
        fronts = [(right-520, bottom), (right-520, bottom+1000)]
    g = plan["geometry"]
    if not zone.covers(shelf) or Polygon(door["swing"]).distance(shelf) < 50:
        return
    walls = union_all([Polygon(p) for p in g["walls"]+g["partitions"]])
    if not walls.covers(support):
        return
    front = box(*door["box"]).centroid
    views = [LineString([front, Polygon(item["polygon"]).centroid]) for item in plan["objects"]
             if item["kind"] in ("bed", "toilet", "shower")]
    if studio and not any(not ray.intersects(walls) and ray.intersection(shelf).length >= 100 for ray in views):
        return
    outline = [(round(a), round(b)) for a, b in shelf.exterior.coords]
    plan["objects"].append(dict(cell=entry, kind="wardrobe", polygon=outline[:-1]))
    g["fixtures"].extend([outline, fronts])
