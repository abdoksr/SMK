"""Bounded orthogonal families using the same review, audit and CAD model.

Profiles describe a single north- or south-facing recess, measured from the outside of
the overall enclosing rectangle. A patio is a separate open-air cell. No
unmeasured recess, existing wall or storey is silently added to the design.
"""
from collections import Counter

from copy import deepcopy
from decimal import Decimal
from itertools import islice
import re

from extended_bands import bands
from extended_geometry import envelope_shapes
from extended_patio import courtyards
from plan_diversity import describe, select
from plan_quality import private_route
from plan_geometry import apartment, reflect
from plan_solver import expand, layouts
import studio_plan

_SHAPE = re.compile(r"\b(?:(?:forme|plan|maison|villa|logement|appartement|emprise|enveloppe) en ([lu])|([lu])[- ]shaped)\b")
_RECESS = r"(?:retrait|decroche|encoche|notch)"
_MEASURE = r"(\d{1,5}(?:[.,]\d{1,5})?)\s*(mm|cm|m)?"
_CUT = re.compile(r"\b" + _RECESS + r"\s*(?:((?:nord|sud)[- ](?:est|ouest)|(?:north|south)[- ](?:east|west)|(?:central|centre)(?: (?:nord|sud|north|south))?|(?:nord|sud|north|south))\s*)?"
                  r"(?:de|of|[:=])?\s*" + _MEASURE + r"\s*[×x*]\s*" + _MEASURE +
                  r"\b(?=[ \t]*(?:[.,;!?\n]|$))")
_LABELS = {
    "reception": r"accueil|reception(?: area)?",
    "meeting": r"salle de reunion|meeting room|conference room",
    "office": r"bureau|office|cabinet de consultation|consultation room",
    "storage": r"rangement|storage|dressing|archives",
    "waiting": r"attente|salle d['’ ]attente|waiting room",
    "patio": r"patio(?: central)?|cour interieure|(?:central )?courtyard",
}


def _profile(source):
    kinds = {(a or b).upper() for a, b in _SHAPE.findall(source)}
    cuts = _CUT.findall(source)
    mentions = re.findall(r"\b"+_RECESS+r"\b", source)
    if not kinds and not mentions:
        return None
    if (len(kinds) != 1 or len(mentions) != 1 or len(cuts) != 1 or
            re.search(r"\ben [lu] (?:ou|et) (?:en )?[lu]\b", source)):
        raise ValueError("Unknown recess")
    shape = kinds.pop()
    corner, x, ux, y, uy = cuts[0]
    if not (ux or uy):
        raise ValueError("Missing unit")
    if shape == "U":
        if corner.endswith(("est", "ouest", "east", "west")):
            raise ValueError("U requires a central notch")
        side = "center"
    else:
        if corner and not corner.endswith(("est", "ouest", "east", "west")):
            raise ValueError("L requires a corner notch")
        side = "west" if corner.endswith(("ouest", "west")) else "east"

    def mm(value, unit):
        length = Decimal(value.replace(",", "."))*{"m": 1000, "cm": 10, "mm": 1}[unit]
        if length % 1:
            raise ValueError("Fractional millimetres")
        return int(length)

    profile = dict(shape=shape, side=side, notch_width_mm=mm(x, ux or uy), notch_depth_mm=mm(y, uy or ux))
    if corner.startswith(("sud", "south")) or corner.endswith((" sud", " south")):
        profile["edge"] = "south"
    return profile


def _rows(rooms):
    rows = expand(rooms)
    for r in rows:
        name = studio_plan.folded(r["name"]).strip()
        for role, pattern in _LABELS.items():
            if re.fullmatch(r"(?:"+pattern+r")(?: \d+)?", name):
                r["role"] = role
                break
    return rows


def _generate(kind, rows, rooms, env, size, profile, lang, seats=4, blind=()):
    if kind == "patio":
        yield from courtyards(rows, env, size, seats=seats, blind=blind)
    elif profile or kind == "office":
        yield from bands(rows, env, size, kind, profile, seats=seats)
    elif studio_plan.eligible(rooms, env):
        for alternate in (False, True, "compact_bath", "wide_kitchen"):
            yield studio_plan.generate(rooms, env, lang, detailed=True, alternative=alternate)
    else:
        counts = Counter(r["role"] for r in rows)
        basic = {"entry", "living", "corridor", "bath", "kitchen"}
        if (1 <= counts["bedroom"] <= 4 and counts["wc"] <= 1 and
                all(counts[r] == 1 for r in basic) and set(counts) <= basic | {"bedroom", "wc"}):
            for solution in layouts(rows, size):
                plan = apartment(rows, env, size, solution)
                if kind == "villa":
                    from furnishing import improve
                    plan["dining_seats"] = seats
                    improve(plan)
                yield plan
        yield from bands(rows, env, size, kind, profile, seats=seats)


def _proposals(kind, rows, rooms, env, size, profile, lang, south, rules):
    from architecture_engine import _check
    side = [r for r in rules if r["kind"] in ("orientation", "no_opening") and r["direction"] in ("east", "west")]
    seats = next((r["seats"] for r in rules if r["kind"] == "dining"), 4)
    blind = {r["direction"] for r in side if r["kind"] == "no_opening" and r["mandatory"]}
    working = profile
    east = False
    if profile:
        # Solve in entrance coordinates. The final model (including its
        # exterior ring, dimensions and labels) must keep the input notch.
        working = dict(profile)
        if south:
            working["edge"] = "north" if profile.get("edge") == "south" else "south"
        if working.get("edge") == "south" and working["side"] == "west":
            east = True
            working["side"] = "east"
    for plan in _generate(kind, rows, rooms, env, size, working, lang, seats, blind):
        plan.update(kind="architecture", version="2.8", engine_version="2.9", extended=kind)
        plan.setdefault("indoor_area", plan["area"])
        plan.setdefault("outdoor", 0)
        if profile:
            reflect(plan, east=east, south=south)
            plan["footprint"] = profile
            yield plan
        else:
            reflect(plan, south=south)
            # A side constraint can require the other hand, but the two
            # hands must never use two slots in the same comparison.
            if side:
                other = reflect(deepcopy(plan), east=True)

                def matches(p):
                    return sum(r["mandatory"] and _check(r, p) for r in side), sum(_check(r, p) for r in side)

                if matches(other) > matches(plan):
                    plan = other
            yield plan


def evaluate_extended(text, rooms, env, size, program, lang, *, balanced=True):
    """Called by architecture_engine after dimension checks, inside its worker."""
    from architecture_engine import MAX_TRIALS, _rank, checked_requirements, digest

    def tr(fr, en):
        return fr if lang == "fr" else en

    source = studio_plan.folded(text)
    rules = program["requirements"]
    rows = _rows(rooms)
    report = dict(feasible=False, issues=[], requirements=[], variants=[], token=None,
                  attempts=0, corrections=0, version="2.8", engine_version="2.9")

    def reject(errors):
        report["issues"] = errors
        ids = {i["id"] for i in errors}
        report["requirements"] = [dict(id=r["id"], source=r["source"], mandatory=r["mandatory"],
                                        status="blocked" if r["id"] in ids else "review",
                                        message=tr("Aucune variante validée.", "No verified option.")) for r in rules]
        return report, []

    def problem(code, message, suggestion, location=None):
        return dict(id=code, severity="critical", location=location or tr("Programme", "Brief"),
                    message=message, suggestion=suggestion)

    try:
        profile = _profile(source)
        _, inside = envelope_shapes(dict(width=env["width"], depth=env["depth"], envelope=env, footprint=profile))
    except ValueError:
        return reject([problem("FOOTPRINT", tr("Retrait absent, ambigu ou incompatible avec l’enveloppe.",
                                               "Missing, ambiguous or incompatible notch."),
                               tr("Préciser une forme en L ou en U et un seul retrait nord ou sud mesuré, par exemple « Retrait de 3 x 2 m ».",
                                  "Specify L-shaped or U-shaped and one north or south notch, for example “Notch of 3 x 2 m”."))])
    patio = bool(re.search(r"\b(?:patio|courtyard|cour interieure)\b", source))
    interior = bool(re.search(r"\b(?:amenagement interieur|interior fit[- ]out)\b", source))
    office = program["building_type"] == "office" or any(r["role"] == "reception" for r in rows)
    if ((patio and (profile or office)) or (profile and office) or
            re.search(r"\b(?:r\s*\+\s*[1-9]|basement|upper floor|second floor|multi[- ]storey|toit couvert"
                      r"|patio couvert|covered courtyard|murs? existants?|cloisons? existantes?|existing walls?"
                      r"|plan existant|existing plan|poteaux|colonnes|columns)\b", source)):
        return reject([problem("SCOPE", tr("Cette combinaison ou cette géométrie existante dépasse les familles vérifiables.",
                                           "This combination or as-built geometry exceeds the supported families."),
                               tr("Étudier séparément un niveau dégagé, sans élément existant à conserver.",
                                  "Study one unobstructed floor separately, with no existing features to preserve."))])
    kind = "patio" if patio else "office" if office else profile["shape"] if profile else "interior" if interior else "villa"
    report["extended"] = kind
    if profile:
        report["footprint"] = profile
    issues = [problem(r["id"], tr("Consigne non vérifiable.", "Cannot verify this instruction."),
                      tr("Préciser ou reformuler la contrainte.", "Clarify or rephrase the constraint."), r["source"])
              for r in rules if r["kind"] == "review" and r["mandatory"]]
    if issues:
        return reject(issues)
    invalid = [r["name"] for r in rows if r["role"] == "other" or r["target"] <= 0 or
               (r["role"] != "wc" and re.search(r"\b(?:fermee|closed|separee|enclosed|separate)\b",
                                                studio_plan.folded(r["name"])))]
    if invalid:
        return reject([problem("TYPOLOGY", tr("Pièce ou distribution non prise en charge.", "Unsupported room or layout."),
                               tr("Vérifier l’intitulé, la surface et les accès.", "Review room name, area and access."),
                               ", ".join(invalid))])
    if patio and sum(r["role"] == "patio" for r in rows) != 1:
        return reject([problem("PATIO", tr("Surface du patio manquante ou ambiguë.", "Missing or ambiguous courtyard area."),
                               tr("Indiquer un seul patio en m² dans le programme.", "Specify one courtyard in m²."))])
    total = sum(r["target"] for r in rows)
    if .95*total > inside.area:
        return reject([problem("CAPACITY", tr(f"{inside.area/1e6:.2f} m² disponibles avant cloisons, pour {total*.95/1e6:.2f} m² minimum.",
                                           f"{inside.area/1e6:.2f} m² before partitions, {total*.95/1e6:.2f} m² minimum."),
                               tr("Agrandir l’enveloppe ou réduire le programme.", "Enlarge the footprint or reduce areas."))])
    orientations = [r for r in rules if r["kind"] == "orientation"]
    south = any((r["subject"], r["direction"]) in {
        ("entry", "south"), ("reception", "south"), ("living", "north"), ("large_window", "north")}
                for r in ([r for r in orientations if r["mandatory"]] or orientations))
    seen, failed, plans = set(), [], []
    try:
        candidates = _proposals(kind, rows, rooms, env, size, profile, lang, south, rules)
        for plan in islice(candidates, MAX_TRIALS):
            signature = digest([(c["number"], c["polygon"]) for c in plan["cells"]])
            if signature in seen:
                continue
            seen.add(signature)
            report["attempts"] += 1
            if patio or profile or (kind == "villa" and plan.get("furnishing")):
                from coordination_checks import inspect_plan
                errors, checks = inspect_plan(plan, rules, lang)
            else:
                errors, checks = checked_requirements(plan, rules, lang)
            if any(i["severity"] == "critical" for i in errors):
                failed.append(errors)
                continue
            if not private_route(plan):
                failed.append([problem("PRIVATE_ROUTE",
                                       tr("Accès direct au dégagement non vérifié.", "Direct hall access not verified."),
                                       tr("Revoir la distribution.", "Review the layout."))])
                continue
            score, reasons = _rank(plan, tr)
            if patio:
                direct = {c["name"] for c in plan["cells"] if any(
                    o["kind"] == "door" and o["b"] == plan["courtyard"] and o["a"] == c["number"]
                    for o in plan["openings"])}
                reasons.append(tr("Accès au patio depuis ", "Courtyard access from ") + ", ".join(sorted(direct)))
                reasons.append(tr(f"Patio à ciel ouvert {plan['outdoor']:.2f} m², hors surface intérieure.",
                                  f"Open courtyard {plan['outdoor']:.2f} m², excluded from indoor area."))
            if interior:
                reasons.append(tr("Plateau libre supposé, relevé de l’existant à confirmer.",
                                  "Assumes a clear shell. Confirm against a measured survey."))
            if profile:
                corner = {"east": tr("nord-est", "north-east"), "west": tr("nord-ouest", "north-west"),
                          "center": tr("au nord, centré", "north, centred")}[profile["side"]]
                if profile.get("edge") == "south":
                    corner = corner.replace("nord", "sud").replace("north", "south")
                reasons.append(tr("Retrait ", "Notch ")+corner+f" · {profile['notch_width_mm']} × {profile['notch_depth_mm']} mm")
            plan.update(issues=errors, requirements=checks, score=score, reasons=reasons, id=signature[:16])
            plans.append(plan)
    except ValueError:
        # A bounded family may have no admissible span.
        if not plans:
            failed.append([problem("SPAN", tr("Aucune portée admissible dans cette famille.", "No admissible span in this family."),
                                   tr("Revoir les largeurs et les accès.", "Review the widths and accesses."))])
    report["corrections"] = min(len(failed), max(0, report["attempts"]-1))
    if not plans:
        hints = {
            "office": tr("Prévoir accueil, dégagement traversant, bureaux et WC. Vérifier leur surface.",
                         "Include a reception, through corridor, offices and WC. Check areas."),
            "patio": tr("Vérifier patio central, galerie, entrée, séjour, cuisine, sanitaires séparés et 2 à 4 chambres.",
                        "Review central courtyard, gallery, entry, living, kitchen, separate WC and 2–4 bedrooms."),
        }
        return reject(min(failed, key=len) if failed else
                      [problem("LAYOUT", tr("Aucune distribution vérifiée dans la famille étudiée.",
                                            "No verified layout in the selected family."),
                               hints.get(kind, tr("Vérifier le dégagement, l’enveloppe et les surfaces.",
                                                  "Review corridor dimensions, footprint and room areas.")))])
    plans = select(plans, balanced, apartment=bool(patio or profile))
    report.update(feasible=True, requirements=plans[0]["requirements"], token=digest([text, lang, rows, env, plans]))
    for p in plans:
        summary = {k: p[k] for k in ("id", "score", "area", "issues", "reasons", "requirements", "metrics", "comfort_study", "extended",
                                      "footprint", "courtyard", "indoor_area", "outdoor", "engine_version") if k in p}
        summary["cells"] = [{k: c[k] for k in ("number", "group", "name", "area", "requested")} for c in p["cells"]]
        report["variants"].append(summary)
    describe(plans, report["variants"], tr)
    return report, plans
