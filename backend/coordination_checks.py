"""Independent checks shared by initial layout, repair trials and revisions.

Coordinates are in millimetres. A reservation is a volume only if both
vertical limits are known. There is deliberately no implicit storey height.
"""
from collections import Counter
from dataclasses import dataclass
import re

from shapely import Polygon, box
from shapely.errors import GEOSException

import comfort
from plan_circulation import walkable
from plan_quality import EPS, PASSAGE, private_route
from wc_clearance import MARGIN, USE, front_square
from symbol_coverage import verify_symbols


@dataclass(frozen=True)
class Reservation:
    owner: str
    key: str
    cell: int
    footprint: Polygon
    level: int = 0
    z_min: int | None = None
    z_max: int | None = None


def reservations(plan):
    """Build fresh reservations on each revision, never reuse stale clearances."""
    level = (plan.get("level") or {}).get("index", 0)
    rooms = {c["number"]: c for c in plan["cells"]}
    for i, op in enumerate(plan["openings"], 1):
        if op["kind"] == "window":
            yield Reservation("openings_agent", f"window:{i}", op["a"] or op["b"], box(*op["box"]), level)
        elif op.get("swing"):
            yield Reservation("openings_agent", f"swing:{i}", op["a"], Polygon(op["swing"]), level)
    for i, obj in enumerate(plan["objects"], 1):
        n = obj["cell"]
        if obj.get("approach"):
            yield Reservation("furniture_agent", f"approach:{i}", n, Polygon(obj["approach"]), level)
        if obj["kind"] == "toilet" and rooms[n]["role"] == "wc" and "wc_clearance_mm" in plan:
            zone = front_square(Polygon(rooms[n]["polygon"]), Polygon(obj["polygon"]))
            if zone is not None:
                yield Reservation("sanitary_agent", f"wc:{n}", n, zone, level)


def _problem(code, location, message, suggestion, **extra):
    return dict(id=code, severity="critical", location=location, message=message,
                suggestion=suggestion, **extra)


def _reserved(plan, findings, tr):
    names = {c["number"]: c["name"] for c in plan["cells"]}
    zones = list(reservations(plan))
    for zone in zones:
        kind, ref = zone.key.split(":")
        if kind == "wc":
            # plan_quality also checks reachability, overlap, the pan and the
            # post-fold margin. Reserve the same margin for an incoming leaf.
            for door in zones:
                if (not door.key.startswith("swing:") or door.cell != zone.cell
                        or door.footprint.distance(zone.footprint) >= MARGIN):
                    continue
                issue = next((e for e in findings if e["id"] == "WC_CLEARANCE"
                              and e["location"] == names[zone.cell]), None)
                if issue is None:
                    issue = _problem("WC_CLEARANCE", names[zone.cell],
                                     tr("Débattement trop proche du carré d’usage.", "Swing too close to the use zone."),
                                     tr("Revoir le mécanisme de la porte.", "Change the door mechanism."))
                    findings.append(issue)
                issue.update(cell_number=zone.cell, opening_index=int(door.key.split(":")[1]),
                             conflict_with="WC_USAGE_ZONE", clearance_mm=USE,
                             overlap_mm2=round(door.footprint.intersection(zone.footprint).area, 2))
        elif kind == "window":
            # Low counters can run under a window. Full-height elements can't
            # occupy its edge. A point contact at a jamb is not an overlap.
            for i, obj in enumerate(plan["objects"], 1):
                if (obj["cell"] == zone.cell and obj["kind"] in {"fridge", "wardrobe", "storage"}
                        and zone.footprint.intersection(Polygon(obj["polygon"])).length > EPS):
                    findings.append(_problem(
                        "WINDOW_BLOCKED", names[zone.cell],
                        tr("Meuble haut devant la baie.", "Tall furniture covers the window."),
                        tr("Décaler le meuble hors de la baie.", "Move the furniture clear of the window."),
                        cell_number=zone.cell, opening_index=int(ref), object_index=i, conflict_with=zone.key))
    if any(z.key.startswith("approach:") for z in zones):
        from revision_geometry import storage_access
        if not storage_access(plan):
            findings.append(_problem("STORAGE_ACCESS", tr("Rangement", "Storage"),
                                     tr("Façade de rangement obstruée.", "Storage frontage obstructed."),
                                     tr("Libérer la zone d’usage.", "Clear the use zone.")))


def inspect_plan(plan, rules, lang, *, apartment=True, via_living=False):
    """Rerun the same mandatory programme tests as P7, then coordinate uses."""
    from architecture_engine import checked_requirements

    def tr(fr, en):
        return fr if lang == "fr" else en

    findings, checks = checked_requirements(plan, rules, lang)
    if not apartment or any(e["id"] in {"INVALID_MODEL", "INVALID_POLYGON"} for e in findings):
        return findings, checks
    try:
        findings.extend(verify_symbols(plan, lang))
        _reserved(plan, findings, tr)
        if not private_route(plan, via_living=via_living):
            findings.append(_problem("PRIVATE_ROUTE", tr("Dégagement", "Hall"),
                                     tr("Accès privé aux chambres interrompu.", "Private route to bedrooms blocked."),
                                     tr("Dégager la liaison avec l’entrée.", "Clear the route from the entrance.")))
        # A path via a third room cannot make up for an obstructed direct door.
        rooms = {c["number"]: c for c in plan["cells"]}
        direct = walkable(plan, by_opening=True)
        for i, op in enumerate(plan["openings"], 1):
            a, b = op["a"], op["b"]
            if (not a or not b or op["kind"] not in ("door", "open") or op["clear"] < PASSAGE):
                continue
            if i not in direct:
                findings.append(_problem(
                    "PASSAGE_BLOCKED", rooms[a]["name"]+" / "+rooms[b]["name"],
                    tr("Passage direct de 80 cm obstrué.", "Direct 800 mm passage blocked."),
                    tr("Libérer le seuil et ses abords.", "Clear the threshold and its approaches."),
                    opening_index=i, cell_number=a, conflict_with="PASSAGE_800"))
        if plan.get("furnishing") and not any(o["kind"] == "fridge" for o in plan["objects"]):
            findings.append(_problem("FRIDGE_MISSING", tr("Cuisine", "Kitchen"),
                                     tr("Pas de réfrigérateur implanté.", "Fridge missing."),
                                     tr("Réserver un module dégagé.", "Reserve a clear module.")))
    except (KeyError, TypeError, IndexError, ValueError, ArithmeticError, GEOSException):
        findings.append(_problem("INVALID_MODEL", "Plan", tr("Contrôle incomplet.", "Incomplete check."),
                                 tr("Revoir les contours.", "Check the geometry.")))
    return findings, checks


def advice(plan, lang):
    """Comfort is advisory except for a geometric error in the independent review."""
    return comfort.review(plan, lang)


def owner(code):
    if code in {"WC_CLEARANCE", "SHOWER_WINDOW", "AIR_LIGHT"}:
        return "sanitary_agent"
    if code in {"PASSAGE_BLOCKED", "UNREACHABLE", "PRIVATE_ROUTE", "NIGHT_ROUTE", "LIVING_CONSENT"}:
        return "circulation_agent"
    if code.startswith(("DOOR_", "OPENING_", "WINDOW_", "SWING_", "FOLDING_")) or code == "NIGHT_WINDOW":
        return "openings_agent" if code != "WINDOW_BLOCKED" else "furniture_agent"
    if code in {"COLLISION", "OBJECT_OUTSIDE", "BED_WINDOW", "FITTING_ACCESS", "APPROACH_SWING",
                "DINING_FIT", "DINING_MISSING", "FRIDGE_MISSING", "STORAGE_ACCESS"}:
        return "furniture_agent"
    if code in {"LAYOUT", "CAPACITY", "PARTITION_EXCESS", "AREA_TOLERANCE", "SCOPE", "TYPOLOGY",
                "MISSING", "DIMENSIONS", "UNITS", "KITCHEN_CONFLICT"}:
        return "spatial_agent"
    if code.startswith(("DXF", "PDF", "EXPORT")):
        return "export_validator"
    if code in {"DIVERSITY", "REPEATED_ROUTES"}:
        return "diversity_agent"
    if code in {"ENTRANCE_VIEW", "DAYLIGHT", "COMFORT_UNAVAILABLE"} or re.match(r"^R\d", code):
        return "architectural_quality_agent"
    return "geometry_validator"


def contract(plan, locked_rooms=(), fixed_openings=()):
    """Immutable footprint, requested programme, protected rooms and fixtures.

    Repairs may change the way a door operates or slide furniture. They cannot
    get a pass by deleting a fixture, shaving a door or changing a target.
    """
    from architecture_engine import digest
    from plan_revision import _locked
    floor = [(c["number"], c["name"], c["role"], c["requested"], c["polygon"]) for c in plan["cells"]]
    links = [(o["kind"], o["a"], o["b"], o["clear"]) for o in plan["openings"]]
    fixed = [plan["openings"][i-1] for i in fixed_openings]
    furniture = Counter((o["cell"], o["kind"], round(Polygon(o["polygon"]).area, 3))
                        for o in plan["objects"] if o["kind"] not in ("counter", "fridge"))
    # Replacing part of a base unit with a fridge is allowed. The run
    # must occupy the same area in the same room, even after splitting.
    kitchen = Counter()
    for obj in plan["objects"]:
        if obj["kind"] in ("fridge", "counter"):
            kitchen[obj["cell"]] += round(Polygon(obj["polygon"]).area, 3)
    return digest([sorted(kitchen.items()), plan.get("furnishing"), _locked(plan, locked_rooms, True), floor, links, fixed,
                   sorted(furniture.items()), plan["width"], plan["depth"], plan.get("wc_clearance_mm"),
                   plan.get("dining_seats"), plan.get("door"), plan.get("entrance"), plan.get("revision")])
