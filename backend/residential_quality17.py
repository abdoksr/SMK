"""Conseils de lecture des dessins résidentiels. Aucun seuil réglementaire.

Les vues sont des témoins positifs en plan, portes ouvertes. L'absence de
témoin ne garantit pas l'intimité. Pas de parois vitrées supposées, ni de
mobilier mobile traité comme écran. Largeur de baies, pas d'éclairement en lux.
"""
from collections import Counter
from math import atan2, degrees
from typing import NamedTuple

from shapely import Polygon, box, contains_xy, covers, linestrings, prepare, union_all

from residential_climate import _face

# La galerie latérale des parcelles obliques est un espace extérieur.
_PUBLIC = {"entry", "living", "family", "stairs", "retail", "terrace"}
_PRIVATE = {"bedroom", "wc", "bathroom", "bath"}
_DAYLIGHT = {"living", "bedroom", "family"}


def _opening(o):
    """Axe longitudinal, centre, demi-épaisseur et passage net, en mm."""
    x, y, r, t = o["box"]
    along = int(t - y > r - x)
    return along, ((x+r)/2, (y+t)/2), min(r-x, t-y)/2, min(o["clear"], max(r-x, t-y))


def _sights(plan, rooms, polygons):
    """Un témoin par pièce visée. Trois positions sur chaque passage libre.

    Les points se trouvent à 300 mm de part et d'autre des tableaux, dans
    leurs pièces respectives. Les segments complets doivent rester dans la
    réunion des cellules et des passages nets (huisseries déjà déduites).
    """
    if not any(c["role"] in _PRIVATE for c in rooms.values()):
        return []
    clear = list(polygons.values())
    sources, targets = [], []
    for o in plan["openings"]:
        if o["kind"] not in ("door", "open"):
            continue
        along, centre, thickness, width = _opening(o)
        normal = 1-along
        coords = list(o["box"])
        if thickness:
            coords[along], coords[along+2] = centre[along]-width/2, centre[along]+width/2
            clear.append(box(*coords))
        for n in (o["a"], o["b"]):
            if not n:
                continue
            role = rooms[n]["role"]
            if role not in _PUBLIC and role not in _PRIVATE:
                continue
            # Les deux côtés du mur sont évalués à partir du dessin, sans
            # présumer le sens de l'ouverture ou du miroir de la variante.
            point = list(centre)
            point[normal] += thickness + 1
            sign = 1 if contains_xy(polygons[n], *point) else -1
            point[normal] = centre[normal] + sign * (thickness + 300)
            for fraction in (-.40, 0, .40):
                point[along] = centre[along] + width * fraction
                if contains_xy(polygons[n], *point):
                    sample = (n, tuple(point), normal, sign)
                    (targets if role in _PRIVATE else sources).append(sample)
    if not sources or not targets:
        return []
    free = union_all(clear)
    prepare(free)
    rays, meta = [], []
    for a, start, _, _ in sources:
        for b, end, normal, sign in targets:
            # La vue pénètre dans la pièce, sans arriver par le dos.
            depth = (end[normal] - start[normal]) * sign
            if depth > 300:
                rays.append((start, end))
                meta.append((a, b, abs(end[1-normal]-start[1-normal]), depth))
    if not rays:
        return []
    best = {}
    for ok, (a, b, lateral, depth), (start, end) in zip(covers(free, linestrings(rays)), meta, rays):
        if not ok:
            continue
        angle = round(degrees(atan2(lateral, depth)), 1)
        if b not in best or angle < best[b]["angle_deg"]:
            best[b] = dict(level=plan["label"], room=rooms[b]["name"],
                           from_room=rooms[a]["name"], angle_deg=angle,
                           start_mm=start, end_mm=end)
    return list(best.values())


def assess(stack):
    views, blind, ratios = [], [], []
    area = circulation = 0
    for plan in stack:
        rooms = {c["number"]: c for c in plan["cells"]}
        polygons = {n: Polygon(c["polygon"]) for n, c in rooms.items()}
        views.extend(_sights(plan, rooms, polygons))
        light = Counter()
        for o in plan["openings"]:
            if o["kind"] != "window" or (o["a"] and o["b"]):
                continue
            face, _, length = _face(o["box"], plan.get("court_mm"), round(plan["width"]*1000))
            if face == "boundary" and o.get("side_street"):
                length = o["box"][3] - o["box"][1]
            if length:
                light[o["a"] or o["b"]] += length
        for n, room in rooms.items():
            surface = polygons[n].area
            if room["role"] != "terrace":
                area += surface
            if room["role"] in ("stairs", "corridor"):
                circulation += surface
            if room["role"] in _DAYLIGHT:
                if light[n] == 0:
                    blind.append(dict(level=plan["label"], room=room["name"]))
                ratios.append((light[n]*100_000/surface, plan["label"]+" · "+room["name"]))
    weakest = min(ratios, default=(None, ""))
    return dict(views=views, blind=blind, rooms_checked=len(ratios),
                night_offsets=[dict(level=p["label"], **p["night_offset"]) for p in stack if p.get("night_offset")],
                conflicts=len(blind)+len(views), light_weakest=weakest[1],
                light_min_cm_m2=round(weakest[0], 2) if ratios else None,
                circulation_pct=round(100*circulation/area, 2) if area else None)


class _Criteria(NamedTuple):
    # Tous les critères sont à minimiser.
    unscreened: bool
    missing_service: bool
    blind: int
    views: int
    negative_light: float
    circulation_pct: float
    circulation_m2: float


def _objectives(facts):
    q = facts["quality"]
    return _Criteria(not facts["screened"], not facts["service"], len(q["blind"]),
                     len(q["views"]), -(q["light_min_cm_m2"] or 0),
                     q["circulation_pct"], facts["circulation_m2"])


def recommend(measures):
    """Garder le premier optimum historique ou l'améliorer sans perte.

    Les mentions par critère sont indépendantes de la recommandation
    globale. Ex æquo conservés, sans privilégier une lettre de variante.
    """
    if not measures:
        return
    rows = [_objectives(m) for m in measures]
    baseline = min(rows, key=lambda r: (r.unscreened, r.missing_service, r.circulation_m2))
    preferred = min(r for r in rows if all(a <= b for a, b in zip(r, baseline)))
    for facts, row in zip(measures, rows):
        facts["preferred"] = row == preferred
        facts["quality"].update(
            best_light=row.negative_light == min(r.negative_light for r in rows) and bool(facts["quality"]["rooms_checked"]),
            best_privacy=row.views == min(r.views for r in rows),
            best_circulation=row.circulation_pct == min(r.circulation_pct for r in rows),
        )
