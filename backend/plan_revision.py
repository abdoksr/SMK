"""Versioned local edits for SMK 2.8. No API calls and no browser geometry."""
from copy import deepcopy
from decimal import Decimal
from itertools import islice
import re

from shapely.errors import GEOSException

from architecture_brief import interpret, parse_edit
from architecture_engine import MAX_TRIALS, checked_requirements, _rank, digest
from plan_changes import resize, shorten_routes, windows
from studio_plan import folded


def clean(value):
    return " ".join(folded(value).replace("’", "'").strip(" .!?").split())


def command(instruction):
    """Only complete matches. Unrecognised or multiple changes require clarification."""
    s = clean(instruction)
    if re.fullmatch(r"(?:garde|conserve|verrouille|fige|keep|lock) (?:les |l'|the )?"
                    r"(?:murs exterieurs|facades?|enveloppe|external walls|envelope)", s):
        return dict(action="shell")
    value = parse_edit(s)
    if value:
        return value
    if re.fullmatch(r"(?:garde|conserve|keep) (?:les |l'|the )?(?:murs exterieurs|enveloppe|external walls|envelope)"
                    r"(?: et |, | and )(?:modifie|change|revise|redistribue) (?:uniquement |only )?"
                    r"(?:la |l'|the )?(?:distribution interieure|interieur|interior(?: layout)?)", s):
        return dict(action="interior")
    if re.fullmatch(r"(?:optimise|optimiser|optimize|improve|ameliore) (?:les |la |the )?circulations?"
                    r"(?: sans supprimer de piece| without removing (?:any )?rooms?)?", s):
        return dict(action="routes")
    if re.fullmatch(r"(?:propose|genere|generate|show|suggest)(?: (?:trois|3|three))? (?:variantes|variants|options|alternatives)"
                    r"(?: avec les memes contraintes| with the same constraints)?", s):
        return dict(action="variants")
    if re.fullmatch(r"(?:deplace|rapproche|place|move) (?:la |the )?(?:cuisine|kitchen) "
                    r"(?:pres de |a cote de |de |near |next to )(?:l'|the )?(?:entree|entry|entrance)", s):
        return dict(action="kitchen")
    match = re.fullmatch(r"(agrandis|agrandir|augmente|reduis|reduire|diminue|enlarge|increase|reduce|shrink) "
                         r"(?:(?:le |la |l'|the ))?(.{1,64}?) (?:de|by) (\d{1,3}(?:[.,]\d{1,2})?)\s*(?:m2|m²|sqm)"
                         r"(?:,? (?:sans (?:modifier|changer) la surface totale|a surface totale constante|"
                         r"without changing (?:the )?total area))?", s)
    if match:
        sign = -1 if match[1].startswith(("redu", "dimi", "shrink")) else 1
        return dict(action="delta", name=match[2], delta=sign*int(Decimal(match[3].replace(",", "."))*1000000))
    match = re.fullmatch(r"(?:ajoute|ajouter|cree|add|create) (?:une |a )?(?:fenetre|window)"
                         r"(?: (?:de )?(\d{1,4}(?:[.,]\d{1,3})?)\s*(mm|cm|m))?"
                         r" (?:dans |dans l'|au |a |in |to |sur )(?:(?:le |la |l'|the ))?(.{1,64}?)"
                         r"(?: (?:au |a l'|vers |facing |on the )?(nord|sud|est|ouest|south|north|west|east))?", s)
    if match:
        width = None
        if match[1]:
            mm = Decimal(match[1].replace(",", "."))*{"mm": 1, "cm": 10, "m": 1000}[match[2]]
            if not 600 <= mm <= 3000 or mm % 1:
                return None
            width = int(mm)
        side = {"nord": "north", "sud": "south", "ouest": "west", "est": "east"}.get(match[4], match[4])
        return dict(action="window", name=match[3], width=width, direction=side)
    return None


_ALIASES = {"sejour": "living", "salon": "living", "living room": "living", "living": "living",
            "entree": "entry", "entry": "entry", "entrance": "entry", "cuisine": "kitchen", "kitchen": "kitchen",
            "salle de bains": "bath", "salle de bain": "bath", "salle d'eau": "bath", "bathroom": "bath",
            "couloir": "corridor", "degagement": "corridor", "corridor": "corridor", "chambre": "bedroom",
            "bedroom": "bedroom", "wc": "wc"}


def _find(cells, phrase):
    name = clean(phrase)
    matches = [i for i, c in cells.items() if clean(c["name"]) == name]
    if not matches:
        matches = [i for i, c in cells.items() if _ALIASES.get(name) == c["role"]]
    return matches[0] if len(matches) == 1 else None


def _locked(plan, locks, shell):
    # Compare footprints, furniture and physical openings. Open-use boundary
    # segmentation can change without moving the locked footprint.
    parts = [plan["envelope"]]
    if shell:
        parts += [plan["geometry"]["walls"], [o for o in plan["openings"] if o["b"] == 0]]
    for i in sorted(locks):
        parts.append(next(c for c in plan["cells"] if c["number"] == i))
        parts.append([obj for obj in plan["objects"] if obj["cell"] == i])
        parts.append([o for o in plan["openings"] if i in (o["a"], o["b"]) and o["kind"] != "open"])
    return digest(parts)


def _areas(plan):
    return {c["number"]: c["area_mm2"] for c in plan["cells"]}


def _alternative(plan, locks, routes_only):
    yield from shorten_routes(plan, locks)
    if routes_only:
        return
    # Explore distinct allocations of the open zone. Respect the original
    # target areas, including previous revisions, without moving a façade.
    lounge = next(c for c in plan["cells"] if c["role"] == "living")
    if lounge["number"] in locks:
        return
    for amount in (160000, -160000, 90000, -90000):
        options = resize(plan, lounge["number"], amount, locks, update_targets=False)
        for proposal, _ in options:
            yield proposal, ("alternative",)
            break


def _describe(source, plan, event, tr):
    lines = []
    if event[0] == "window":
        _, n, side, width = event
        direction = tr({"north": "nord", "south": "sud", "west": "ouest", "east": "est"}[side], side)
        room = next(c["name"] for c in plan["cells"] if c["number"] == n)
        lines.append(tr(f"{room} · nouvelle fenêtre de {width} mm côté {direction}.",
                        f"{room} · new {width} mm window facing {direction}."))
    if event[0] == "routes":
        lines.append(tr(f"Portes rapprochées de l’entrée de {event[1]} mm cumulés le long du dégagement.",
                        f"Doors moved a combined {event[1]} mm towards the entrance along the corridor."))
    old = _areas(source)
    for c in plan["cells"]:
        before = old[c["number"]]
        if before != c["area_mm2"]:
            lines.append(f"{c['name']} · {before/1e6:.2f} → {c['area_mm2']/1e6:.2f} m²")
    if any(old[k] != v for k, v in _areas(plan).items()):
        lines.append(tr("Surface utile totale conservée. Les zones ouvertes adjacentes compensent l’écart.",
                        "Total net area preserved. Adjacent open zones compensate for the difference."))
    return lines


def validated(plan, text, lang, *, refresh=False):
    """Audit a stored or regenerated version, including all mandatory constraints."""
    if plan.get("kind") != "architecture" or plan.get("version") != "2.8":
        raise ValueError("Version")
    rules = interpret(text, lang)["program"]["requirements"]
    issues, checks = checked_requirements(plan, rules, lang)
    if any(i["severity"] == "critical" for i in issues):
        raise ValueError("Geometry or requirements")
    if refresh:
        plan["requirements"] = checks
    return issues


def revise(source, source_id, text, request):
    """Return drawing-free summaries and independently checked, immutable children."""
    lang = request["lang"]

    def tr(fr, en):
        return fr if lang == "fr" else en

    instruction = request["instruction"]
    edit = command(instruction)
    action = edit["action"] if edit else "unknown"
    report = dict(feasible=False, action=action, issues=[], variants=[], token=None, attempts=0)

    def reject(code, fr, en, suggestion=None):
        report["issues"] = [dict(id=code, severity="critical", location=tr("Révision", "Revision"),
                                message=tr(fr, en), suggestion=suggestion or
                                tr("Revoir les contraintes ou choisir une autre consigne.",
                                   "Review constraints or try a different instruction."))]
        return report, []

    if not edit:
        return reject("INSTRUCTION", "Modification non reconnue. Utiliser une seule consigne.",
                      "Unknown change. Use a single instruction.",
                      tr("Exemple · Agrandis le séjour de 1 m².", "Example · Increase the living room by 1 m²."))
    try:
        validated(source, text, lang)
    except ValueError:
        return reject("SOURCE", "Étude d’origine non vérifiable.", "Cannot verify the original study.")
    cells = {c["number"]: c for c in source["cells"]}
    locks = set(request["locked_rooms"])
    shell = request["lock_envelope"] or action in ("shell", "interior")
    target = _find(cells, edit["name"]) if "name" in edit else None
    if not locks.issubset(cells) or ("name" in edit and target is None):
        return reject("AMBIGUOUS", "Pièce inconnue ou ambiguë. Indiquer son nom exact avec son numéro.",
                      "Unknown or ambiguous room. Use its exact name including its number.")
    if action in ("lock", "unlock", "shell"):
        if action == "lock":
            locks.add(target)
        if action == "unlock":
            locks.discard(target)
        options = [(deepcopy(source), ("lock",))]
    elif target in locks:
        return reject("LOCKED", "La pièce demandée est verrouillée.", "The requested room is locked.",
                      tr("Décocher cette pièce pour autoriser la modification.", "Uncheck this room to allow the change."))
    elif action == "window":
        if shell:
            return reject("SHELL", "Les ouvertures de façade sont verrouillées.", "Façade openings are locked.",
                          tr("Déverrouiller l’enveloppe avant d’ajouter une fenêtre.",
                             "Unlock the envelope before adding a window."))
        options = windows(source, target, edit["width"], edit["direction"])
    elif action in ("set_area", "delta"):
        if cells[target]["role"] not in ("entry", "living", "kitchen", "corridor"):
            return reject("ENCLOSED", "Ce déplacement nécessite de reprendre des cloisons.",
                          "This change requires a partition redesign.",
                          tr("Modifier le programme puis recalculer une nouvelle distribution.",
                             "Edit the brief and generate a new layout."))
        delta = edit["delta"] if action == "delta" else round(edit["area"]*1e6)-cells[target]["area_mm2"]
        if abs(delta) < 5000:
            return reject("NO_CHANGE", "Cette surface est déjà atteinte.", "This area is already achieved.")
        options = resize(source, target, delta, locks, absolute=action == "set_area")
    elif action == "kitchen":
        ids = {c["number"] for c in cells.values() if c["role"] in ("kitchen", "entry")}
        if any(o["kind"] == "open" and {o["a"], o["b"]} == ids for o in source["openings"]):
            return reject("ALREADY_ADJACENT", "La cuisine et l’entrée ont déjà un côté commun.",
                          "The kitchen and entrance already share a side.")
        return reject("ADJACENCY", "Aucun déplacement local sûr pour ces pièces.", "No safe local move for these rooms.")
    else:
        options = _alternative(source, locks, action == "routes")

    approved = []
    locked = _locked(source, locks, shell)
    seen = set()
    old_area = sum(_areas(source).values())
    number = source.get("revision", {}).get("number", 0)+1
    for candidate, event in islice(options, MAX_TRIALS):
        report["attempts"] += 1
        shape_id = digest([candidate["cells"], candidate["openings"], candidate["objects"]])
        if shape_id in seen:
            break
        seen.add(shape_id)
        if (sum(_areas(candidate).values()) != old_area or locked != _locked(candidate, locks, shell)
                or abs(sum(c["requested"] for c in candidate["cells"])-candidate["requested_area"]) > .001):
            continue
        try:
            notices = validated(candidate, text, lang, refresh=True)
        except (ValueError, GEOSException):
            continue
        score, reasons = _rank(candidate, tr)
        changes = _describe(source, candidate, event, tr)
        if locks:
            names = ", ".join(cells[i]["name"] for i in sorted(locks))
            changes.append(tr("Pièces verrouillées · ", "Locked rooms · ")+names)
        if action == "unlock":
            changes.append(tr("Déverrouillage · ", "Unlocked · ")+cells[target]["name"])
        changes.append(tr("Façade et baies verrouillées.", "Façade and openings locked.") if shell else
                       tr("Façade modifiable. Emprise conservée.", "Façade unlocked. Footprint preserved."))
        revision = dict(number=number, parent_id=source_id, instruction=instruction, locked_rooms=sorted(locks),
                        lock_envelope=shell, action=action, changes=changes)
        candidate.update(revision=revision, id=digest([shape_id, revision])[:16], score=score,
                         reasons=reasons, issues=notices)
        approved.append(candidate)
        if len(approved) == 3:
            break
    if not approved:
        if action == "window":
            return reject("NO_BAY", "Aucun pan de façade libre compatible avec cette fenêtre.",
                          "No free façade segment fits this window.")
        if action == "routes":
            return reject("NO_ROUTE", "Aucun rapprochement de porte possible avec ces verrous et passages.",
                          "No door can be moved closer with the current locks and clearances.")
        return reject("NO_FIT", "Aucune modification vérifiée sans compromettre une pièce ou un passage.",
                      "No verified change keeps every room and passage usable.",
                      tr("Essayer un écart plus petit ou libérer une pièce voisine.",
                         "Try a smaller change or unlock an adjacent room."))
    report.update(feasible=True, token=digest([source_id, request, approved]))
    for p in approved:
        summary = {k: p[k] for k in ("id", "score", "area", "issues", "reasons")}
        summary["changes"] = p["revision"]["changes"]
        summary["cells"] = [{k: c[k] for k in ("number", "group", "name", "area", "requested")} for c in p["cells"]]
        report["variants"].append(summary)
    return report, approved
