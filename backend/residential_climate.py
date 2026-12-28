"""Read back P14 geometry. Indicators for sketch review, never a compliance decision.

Street is the outward normal at y=0. A back-right court has one face
normal to +x, hence street azimuth minus 90 degrees. Do not use the DXF
sheet axes as cardinal directions without an explicit site orientation.

Solar reference: https://www.gml.noaa.gov/grad/solcalc/solareqns.PDF
At solar noon the hour angle is zero. Nominal Marrakech latitude rounded
to 31.6 N (https://www.geonames.org/6547285/marrakech.html). The model
ignores neighbours, parapets, roof structures and atmospheric refraction.
"""
import math
import re

from guide_rules import norm
from residential_brief import STREET, CARDINALS


_COMPASS = ("north", "east", "south", "west")
_ROAD = re.compile(r"(?<!facade sur )\b(?:voie|rue|street|road) (?:de |width )?(\d+(?:[.,]\d+)?)\s*m\b")


def _face(bounds, court, width):
    x, y, r, u = bounds
    if y == 0 and 0 <= x < r <= width:
        return "street", 0, r-x
    if court:
        a, b, c, d = court
        if u == b and a <= x < r <= c:
            return "court", 2, r-x
        if y == d and a <= x < r <= c:
            return "court", 0, r-x
        if b <= y < u <= d:
            if r == a and x < a:
                return "court", -1, u-y
            if x == c and r > c:
                return "court", 1, u-y
    return "boundary", None, None


def _bays(floors, front, by_floor=None):
    bays, blind_violations, dual = [], 0, []
    for p in floors:
        rooms = {c["number"]: c for c in p["cells"]}
        faces = {}
        if by_floor is not None:
            by_floor.append([])
        for o in p["openings"]:
            if o["a"] and o["b"]:
                continue
            side, shift, length = _face(o["box"], p.get("court_mm"), round(p["width"]*1000))
            if side == "boundary" and o.get("side_street") and o["kind"] == "window":
                side, shift, length = "side_street", (1 if not o["box"][0] else -1), o["box"][3]-o["box"][1]
            if side == "boundary":
                blind_violations += 1
                continue
            if o["kind"] != "window":
                continue
            n = o["a"] or o["b"]
            bearing = _COMPASS[(_COMPASS.index(front)+shift) % 4] if front else None
            bays.append(dict(level=p["label"], room=rooms[n]["name"], side=side,
                             orientation=bearing, width_mm=length))
            if by_floor is not None:
                x, y, r, u = o["box"]
                by_floor[-1].append((n, dict(side=side, axis=shift % 4, orientation=bearing,
                                             width_mm=length, box=o["box"], reveal_mm=min(r-x, u-y),
                                             fixed=o.get("operable") is False or bool(o.get("fixed")))))
            faces.setdefault(n, set()).add(side)
        dual.extend(dict(level=p["label"], room=rooms[n]["name"]) for n, sides in faces.items()
                    if {"street", "court"} <= sides)
    return bays, blind_violations, dual


def diagnostics(stack, front=None):
    """Read P17 and P18 stacks with exactly the same geometry checks."""
    from residential_airlight import analyse
    by_floor = []
    _bays(stack, front, by_floor)
    return analyse(stack, by_floor)


def _sun(front, court, wall, patio=False, *, left=None):
    """An unobstructed vertical wall's noon shadow, not total hours of sunshine."""
    latitude = 31.6
    noon = {season: 90-abs(latitude-dec) for season, dec in (("summer", 23.44), ("winter", -23.44))}
    shadows = {s: round(wall/math.tan(math.radians(a))) for s, a in noon.items()}
    # At both solstices the noon sun is in the south at this latitude.
    # Project the main facade on the court only if that face points north.
    x, y, r, u = court
    if left is None:
        left = x == 0
    span = None
    if front == "south" or patio and front == "north":
        span = u-y
    elif patio and front in ("east", "west") or (left and front == "west") or (not left and front == "east"):
        span = r-x
    fraction = {s: round(100*min(1, length/span), 1) for s, length in shadows.items()} if span else None
    return dict(latitude_deg=latitude, wall_mm=wall, altitude_noon_deg={s: round(a, 2) for s,a in noon.items()},
                shadow_noon_mm=shadows, court_shade_pct=fraction)


def _references(rules, raw, text, height):
    """Bind typed values to the visible excerpts for this confirmed lot only."""
    def ident(row):
        return row.get("page"), row.get("source"), row.get("value")
    typed = {ident(row): row for row in raw}
    sources = []
    for row in rules:
        rule = typed.get(ident(row), {})
        code = rule.get("code", "lot" if row["label"].startswith("Lot ") else None)
        if code in ("lot", "maximum", "impact", "road", "start", "boundary", "roof", "hsp", "projection"):
            sources.append(dict(code=code, **{k: row.get(k) for k in ("label", "value", "source", "page", "status")}))
    def unique(key):
        values = [typed[ident(r)]["number"] for r in sources if r["code"] == key and r["status"] != "blocked"]
        if values and all(v == values[0] for v in values):
            return values[0]
    maximum = unique("maximum")
    roads = {float(s.replace(",", ".")) for s in _ROAD.findall(text)}
    road = roads.pop() if len(roads) == 1 else None
    limits = unique("road")
    projection = None
    if limits and road is not None and road >= limits[0]:
        projection = limits[1 if road == limits[0] else 2]
    return dict(sources=sources, road_m=road, reference_projection_m=projection,
                height_margin_mm=round(maximum*1000)-height if maximum else None)


def assess(floors, *, phrase, rules, lang="fr", raw_rules=()):
    """A localized summary and its measurable inputs. No writes to the plan."""
    fr = lang == "fr"
    def tr(f, e):
        return f if fr else e
    def fmt(v):
        return f"{v:g}".replace(".", ",") if fr else f"{v:g}"
    def metres(mm):
        return fmt(mm/1000)+" m"

    text = norm(phrase)
    marrakech = re.search(r"\bmarrake(?:ch|sh)\b", text)
    excluded = re.search(r"\b(?:hors|sauf|pas a|not in|outside) marrake(?:ch|sh)\b", text)
    city = "Marrakech" if marrakech and not excluded else None
    bearings = {CARDINALS.get(s, s) for s in STREET.findall(text)}
    bearings.update(p.get("quality", {}).get("frontage") for p in floors if p.get("quality", {}).get("frontage"))
    front = bearings.pop() if len(bearings) == 1 and bearings.issubset(_COMPASS) else None
    from residential_airlight import analyse
    by_floor = []
    bays, violations, dual = _bays(floors, front, by_floor)
    street, court = (sum(w["width_mm"] for w in bays if w["side"] == side) for side in ("street","court"))
    west = sum(w["width_mm"] for w in bays if w["orientation"] == "west") if front else None
    if floors[0].get("parcel"):
        from parcel_geometry import Parcel
        area = Parcel(**floors[0]["parcel"]).plot.area / 1_000_000
    else:
        area = round(floors[0]["width"]*floors[0]["depth"], 6)
    height = max(p["elevation_mm"]+p["height_mm"] for p in floors)
    start = next(p for p in floors if p.get("court_mm"))
    a, b, c, d = start["court_mm"]
    void = (c-a)*(d-b)/1e6
    wall = floors[-1]["elevation_mm"]-start["elevation_mm"]
    # A taper can place the left rear corner several metres from the x origin.
    parcel = start.get("parcel") or {}
    left = parcel["left"] if parcel.get("shoulder") else a == 0
    solar = _sun(front, start["court_mm"], wall, (start.get("footprint") or {}).get("shape") == "O",
                 left=left) if city else None
    refs = _references(rules, raw_rules, text, height)

    lines = [
        tr(f"Terrain de {fmt(area)} m². Cour de {fmt(void)} m² dès {start['label']}. Hauteur totale de {metres(height)}.",
           f"{fmt(area)} m² plot. {fmt(void)} m² court from {start['label']}. Total height {metres(height)}."),
        tr(f"Largeur cumulée des fenêtres de tous niveaux, {metres(street)} sur rue et {metres(court)} sur cour.",
           f"Combined window widths across all levels, {metres(street)} on the street and {metres(court)} on the court."),
    ]
    if front:
        names = ", ".join(dict.fromkeys(w["level"]+" · "+w["room"] for w in bays if w["orientation"] == "west"))
        lines.append(tr(f"{metres(west)} de fenêtres à l’ouest. Étudier une protection pour {names}.",
                        f"{metres(west)} of west-facing windows. Review shading for {names}.") if west else
                     tr("Aucune fenêtre orientée ouest.", "No west-facing window."))
    else:
        lines.append(tr("Précisez l’orientation de la façade sur rue pour situer les baies ouest.",
                        "Specify the street orientation to locate west-facing windows."))
    rooms = ", ".join(x["level"]+" · "+x["room"] for x in dual)
    lines.append(tr(f"Fenêtres sur rue et sur cour dans la même pièce ({rooms}). Aération à vérifier.",
                    f"Street and court windows in the same room ({rooms}). Check ventilation.") if dual else
                 tr("Aucune pièce avec fenêtres à la fois sur rue et sur cour. Étudier l’aération.",
                    "No room has windows on both street and court. Review ventilation."))
    lines.append(tr(f"{violations} ouverture(s) sur les limites latérales ou de fond. Vérifier les vis-à-vis.",
                    f"{violations} opening(s) on side or rear boundaries. Check overlooking."))
    if solar:
        sun = solar["shadow_noon_mm"]
        lengths = metres(sun["summer"])+" / "+metres(sun["winter"])
        lines.append(tr(f"Marrakech (31,6° N). À midi solaire aux solstices d’été et d’hiver, un mur de {metres(wall)} porte une ombre de {lengths} sur sol plat.",
                        f"Marrakech (31.6° N). At summer and winter solstice solar noon a {metres(wall)} wall casts a shadow of {lengths} on level ground."))
        shade = solar["court_shade_pct"]
        if shade:
            share = fmt(shade["summer"])+" % / "+fmt(shade["winter"])+" %"
            lines.append(tr(f"Ombre théorique du mur sud sur la cour en été et hiver à ces instants, {share}.",
                            f"Estimated court shade from its southern wall at those times, summer and winter, {share}."))
        lines.append(tr("Hors voisins et volumes de toiture. Aucune simulation thermique.",
                        "Excludes neighbours and rooftop structures. No thermal simulation."))
    else:
        lines.append(tr("Ombres non calculées. Le modèle solaire est disponible pour Marrakech.",
                        "Shadows not calculated. The solar model is available for Marrakech."))
    # The guided flow already checks the lot area against both site dimensions.
    lot = next((r for r in refs["sources"] if r["code"] == "lot"), None)
    if lot:
        lines.append(f"{lot['label']} · p. {lot['page']}")
    else:
        lines.append(tr("Surface issue des cotes saisies, sans ligne de lot vérifiée.",
                        "Plot area from entered dimensions, no verified lot row."))
    for code, name, value in (("maximum", tr("Marge de hauteur","Height margin"), refs["height_margin_mm"]),
                              ("road", tr("Saillie de référence, non dessinée","Reference projection, not drawn"),
                               refs["reference_projection_m"])):
        if value is not None:
            source = next(r for r in refs["sources"] if r["code"] == code and r["status"] != "blocked")
            length = metres(value) if code == "maximum" else fmt(value)+" m"
            lines.append(f"{name} · {length} · p. {source['page']}")
    lines.append(tr("Relire les sources et la note urbanistique du lot. Aucune conformité certifiée.",
                    "Review the sources and plot planning notice. No certified compliance."))
    return dict(lines=lines, city=city, frontage=front, street_mm=street, court_mm=court, west_mm=west,
                diagnostics=analyse(floors, by_floor),
                boundary_openings=violations, dual_aspect_levels=list(dict.fromkeys(x["level"] for x in dual)),
                dual_aspect_rooms=dual, windows=bays, solar=solar, site_m2=area, court_m2=void, height_mm=height, **refs)


def add_court_window(plate):
    """Try one protected landing bay before cutting walls and validating the floor.

    The residential plate is drawn before reflection. Never cut a neighbour's
    side, use a shop/family boundary or replace the entrance to the courtyard.
    Dimensions are design choices in mm. No allowance for an inward swing.
    """
    if (not plate.site.reception or not plate.cut or plate.roof or plate.shop
            or getattr(plate.site, "units", "family") != "family"):
        return
    from shapely import Polygon, box
    hall = next((i for i, c in plate.cells.items() if c["role"] == "corridor"), None)
    if hall is None or any(o.get("unit_access") for o in plate.ops):
        return
    # The recess is on the right in the local frame even for a left courtyard.
    room = Polygon(plate.cells[hall]["polygon"])
    y = plate.recess
    left = plate.corner + plate.a
    right = min(plate.hall_end, left + plate.site.court_width, room.bounds[2])
    margin, span = 150, 900
    if right - left < span + 2*margin:
        return
    occupied = [Polygon(o["polygon"]) for o in plate.objects]
    occupied += [Polygon(o["swing"]) for o in plate.ops if o.get("swing")]
    slots = [box(*o["box"]) for o in plate.ops if o["kind"] != "open"]
    mid = (left+right-span)/2
    for x in sorted(range(left+margin, int(right)-margin-span+1, 50), key=lambda pos: abs(pos-mid)):
        bay = [x, y, x+span, y+plate.a]
        opening = box(*bay)
        approach = box(x, y-800, x+span, y)
        if (room.covers(approach) and plate.outer.covers(opening)
                and not plate.inside.intersection(opening).area
                and all(opening.distance(other) >= margin for other in slots)
                and all(approach.intersection(other).area == 0 for other in occupied)):
            plate.window(hall, bay)
            plate.ops[-1]["court_landing_bay"] = True
            return
