"""Bounded vertical sketches, generated entirely on the SMK server.

All storeys use a single rectangular envelope and a shared dog-leg core.
Reject the *whole* study when one level, route, opening or wet stack fails.
This is an early spatial study, not a structural or statutory calculation.
"""
from shapely import Polygon, box, union_all
from shapely.errors import GEOSException

from architecture_engine import checked_requirements, digest
from levels_brief import Invalid, label, read
from levels_layout import BAY, FLIGHT, LANDING, WET, candidates, draw
from plan_geometry import reflect
from plan_quality import audit


def _vertical(plans):
    """Measure every level independently, including after a mirror operation."""
    if len(plans) not in (2, 3):
        return False
    first = plans[0]
    stair = first["level"]["stairs"]
    height = stair["floor_height_mm"]
    axis = stair["box"]
    common_wet = reference_hall = None
    for index, p in enumerate(plans):
        level = p["level"]
        s = level["stairs"]
        if (level["index"] != index or level["elevation_mm"] != index*height
                or p["envelope"] != first["envelope"] or s["floor_height_mm"] != height
                or any(s[k] != stair[k] for k in ("box", "going_mm", "risers", "landing_mm", "rail_mm"))
                or s["down"] != (index > 0) or s["opening"] != (index > 0)
                or s["up"] != (index < len(plans)-1) or s["flight_width_mm"] != FLIGHT
                or 2*FLIGHT+s["rail_mm"] != BAY or s["risers"] % 2 or s["risers"] < 2 or not 2600 <= height <= 3600
                or abs(s["rise_mm"]*s["risers"]-height) > .02
                or not 270 <= s["going_mm"] <= 300
                or s["run_mm"] != (s["risers"]//2-1)*s["going_mm"] or s["landing_mm"] not in (LANDING, LANDING+100)):
            return False
        a, t = [round(p["envelope"][key]*1000) for key in ("wall", "partition")]
        x, y, r, top = axis
        if r-x != BAY or top-y != s["run_mm"]+s["landing_mm"]+t:
            return False
        cells = {c["number"]: c for c in p["cells"]}
        chamber, landing = cells[s["cell"]], cells[level["landing_cell"]]
        usable = round(sum(c["area_mm2"] for c in cells.values() if c["role"] != "stairs")/1e6, 2)
        if usable != p["usable_area"]:
            return False
        if (chamber["role"] != "stairs" or not Polygon(chamber["polygon"]).equals(box(*axis))
                or landing["role"] != "corridor" or level["landing_depth_mm"] < FLIGHT):
            return False
        hall = Polygon(landing["polygon"])
        if (level["landing_depth_mm"] != hall.bounds[3]-hall.bounds[1] or
                level["landing_depth_mm"] > 1800 or index and not hall.equals(reference_hall)):
            return False
        reference_hall = hall
        lip = top if y == a else y
        north = lip == y
        pad = box(x, lip-FLIGHT, r, lip) if north else box(x, lip, r, lip+FLIGHT)
        if (not hall.covers(pad) or
                not any(o["kind"] == "open" and {o["a"], o["b"]} == {s["cell"], level["landing_cell"]}
                        and list(o["box"]) == [x, lip, r, lip] for o in p["openings"])):
            return False
        # Both active landing paths must clear the lip and its upper rail.
        obstacles = union_all([Polygon(o["polygon"]) for o in p["objects"]] +
                              [Polygon(o["swing"]) for o in p["openings"] if o["swing"]])
        for active, l in ((s["up"], x), (s["down"], r-FLIGHT)):
            if active and obstacles.intersection(box(l, lip-FLIGHT, l+FLIGHT, lip+FLIGHT)).area:
                return False
        # The stair side wall is solid over the full run on every level.
        side = box(r, y, r+t, top)
        partitions = union_all([Polygon(v) for v in p["geometry"]["partitions"]])
        if not partitions.covers(side):
            return False
        wet = union_all([Polygon(c["polygon"]) for c in p["cells"] if c["role"] in WET])
        common_wet = wet if common_wet is None else common_wet.intersection(wet)
        if common_wet.is_empty:
            return False
        if not any(o["kind"] in ("toilet", "shower") for o in p["objects"]):
            return False
    # Check each wet room, not just the sum. A service stack may not fall into
    # a neighbouring bedroom as the floor programme changes.
    return all(common_wet.intersection(Polygon(c["polygon"])).area >= .65*c["area_mm2"]
               for p in plans for c in p["cells"] if c["role"] in WET)


def aligned(plans):
    """Public, fail-closed check for reused/imported level geometry."""
    try:
        return _vertical(plans) and all(not any(q["severity"] == "critical" for q in audit(p)) for p in plans)
    except (KeyError, ValueError, IndexError, TypeError, ArithmeticError, GEOSException):
        return False


def _scoped(floors, rules):
    groups = [[] for _ in floors]
    for rule in rules:
        subject = rule["subject"]
        applies = []
        for i, rows in enumerate(floors):
            if (rule["kind"] in ("min_door", "site") or subject in ("stairs", "corridor")
                    or any(c["role"] == subject or subject == "master" and c["master"]
                           or subject == "large_window" and c["role"] == "living" for c in rows)):
                applies.append(i)
        # A missing subject (e.g. mandatory garden) may not escape review.
        for i in applies or [0]:
            groups[i].append(rule)
    return groups


def _capacity(size, height, floors, lang):
    """Conservative upper bound before subtracting partitions and door thresholds."""
    w, h, a, t, _ = size
    width = w-2*a
    stair = BAY*(LANDING+t+(round(height/340)-1)*270)
    maximum = width*(h-2*a-FLIGHT)-stair
    for index, rows in enumerate(floors):
        needs = sum(r["target"] for r in rows if r["role"] not in ("stairs", "corridor"))
        if .95*needs > maximum:
            limit = max(0, maximum/1e6)
            target = .95*needs/1e6
            return Invalid("LEVEL_CAPACITY", label(index, lang),
                           f"Pièces hors cage et dégagement, minimum {target:.2f} m² pour "
                           f"au plus {limit:.2f} m² avant cloisons.",
                           f"Rooms excluding stair and corridor need at least {target:.2f} m². "
                           f"At most {limit:.2f} m² are available before partitions.",
                           "Augmenter l’enveloppe ou réduire le programme de cet étage.",
                           "Enlarge the envelope or reduce this floor’s programme.").issue(lang)


def _solve(env, size, height, floors, rules, lang, compact=False, prefer_hall=False):
    capacity = _capacity(size, height, floors, lang)
    if capacity:
        return [], [capacity], 0
    scoped = _scoped(floors, rules)
    mirror = any(r["kind"] == "orientation" and (r["subject"], r["direction"]) in
                 (("entry", "south"), ("living", "north")) for r in rules)
    details = []
    attempts = 0
    for spec in candidates(floors, size, height, compact=compact, prefer_hall=prefer_hall):
        plans = []
        for index, choices in enumerate(spec[-1]):
            for choice in choices:
                attempts += 1
                try:
                    plan = draw(floors[index], env, size, spec, choice, index, len(floors), height, lang)
                    if mirror:
                        reflect(plan, south=True)
                        x, y, r, u = plan["level"]["stairs"]["box"]
                        plan["level"]["stairs"]["box"] = [x, size[1]-u, r, size[1]-y]
                    errors, checks = checked_requirements(plan, scoped[index], lang)
                except (ValueError, ArithmeticError, GEOSException):
                    continue
                critical = [dict(item, location=label(index, lang)+" · "+item["location"])
                            for item in errors if item["severity"] == "critical"]
                if critical:
                    if not details:
                        details = critical
                    continue
                plan.update(requirements=checks, issues=errors)
                plan["id"] = digest(plan)[:16]
                plans.append(plan)
                break
            else:
                break
        if len(plans) == len(floors):
            if _vertical(plans):
                return plans, [], attempts
            details = [Invalid("LEVEL_ALIGNMENT", "Programme", "Superposition du noyau ou des pièces d’eau insuffisante.",
                               "Insufficient common core or wet-room overlap.",
                               "Rapprocher les surfaces et usages des pièces d’eau à chaque niveau.",
                               "Use similar wet-room areas and functions on every floor.").issue(lang)]
    if not details:
        details = [Invalid("LEVEL_FIT", "Programme",
                           "Aucune distribution vérifiée dans les bandes de cette enveloppe.",
                           "No verified layout in this envelope's two bands.",
                           "Revoir les surfaces. Réserver une cage de 2,10 m de large et un dégagement "
                           "traversant de 1 à 1,80 m en plus des pièces.",
                           "Review areas. Allow for a 2.10 m wide stair bay and a 1–1.80 m through corridor "
                           "in addition to rooms.").issue(lang)]
    return [], details, attempts


def generate(text, lang="fr", *, compact=False, prefer_hall=False):
    """No side effects. Return no partial drawing, even if just the top floor fails."""
    result = dict(feasible=False, issues=[], floors=[], checks=[], attempts=0)
    try:
        env, size, height, floors, rules = read(text, lang)
        plans, issues, attempts = _solve(env, size, height, floors, rules, lang, compact, prefer_hall)
    except Invalid as error:
        result["issues"] = [error.issue(lang)]
        return result
    except (ValueError, ArithmeticError, GEOSException):
        result["issues"] = [Invalid("LEVEL_INVALID", "Programme", "Géométrie impossible à vérifier.",
                                    "Cannot verify geometry.", "Reprendre un exemple complet.",
                                    "Start from a complete example.").issue(lang)]
        return result
    result.update(attempts=attempts, issues=issues)
    if not plans:
        return result
    stair = plans[0]["level"]["stairs"]
    checks = [
        ("Façades, cage et dégagement superposés. Recouvrement commun d’au moins 65 % de chaque pièce d’eau.",
         "Stacked façades, stair core and hallway. Common overlap of at least 65% for each wet room."),
        (f"Escalier en U, deux volées de {stair['risers']//2} hauteurs sur {height} mm. "
         f"Giron {stair['going_mm']} mm, largeur de volée {FLIGHT} mm, palier intermédiaire {stair['landing_mm']} mm.",
         f"U-stair, two flights of {stair['risers']//2} rises over {height} mm. "
         f"Going {stair['going_mm']} mm, flight width {FLIGHT} mm, half-landing {stair['landing_mm']} mm."),
        ("Cheminement horizontal libre de 800 mm par niveau, sans garantie d’accessibilité entre étages.",
         "800 mm clear horizontal route on each floor. Accessibility between floors is not established."),
        ("Dégagement et cage dimensionnés si absents. Surfaces utiles hors cage et trémies.",
         "Hall and stair bay sized where omitted. Usable areas exclude the stair bay and voids."),
        ("Échappée, garde-corps, structure, réseaux et conformité à vérifier par l’architecte.",
         "Headroom, guards, structure, services and compliance require architectural review."),
    ]
    hall = sum(c["area_mm2"] for f in plans for c in f["cells"] if c["role"]=="corridor")/1e6
    width = plans[0]["level"]["landing_depth_mm"]
    share = 100*hall/sum(f["usable_area"] for f in plans)
    mode = ("Priorité au dégagement compact" if compact else "Priorité aux surfaces demandées")
    enmode = ("Compact hallway preferred" if compact else "Target areas preferred")
    checks.insert(0,(
        f"{mode}. Le palier de {width} mm relie les volées et dessert les deux rangées de pièces. "
        f"Dégagements hors escalier sur {len(plans)} niveaux, {hall:.2f} m² ({share:.1f} % de la surface utile).",
        f"{enmode}. The {width} mm shared landing connects the flights and serves both room rows. "
        f"Hallways excluding stairs across {len(plans)} levels, {hall:.2f} m² ({share:.1f}% of usable area)."))
    result.update(feasible=True, floors=plans, issues=[v for plan in plans for v in plan["issues"]],
                  checks=[pair[int(lang == "en")] for pair in checks],
                  usable_area=round(sum(c["area_mm2"] for p in plans for c in p["cells"]
                                        if c["role"] != "stairs")/1e6, 2))
    return result
