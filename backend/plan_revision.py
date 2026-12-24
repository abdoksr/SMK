"""Versioned, atomic local edits for SMK. No API calls and no browser geometry."""
from copy import deepcopy
from decimal import Decimal
from itertools import islice, zip_longest
from math import isfinite
import re

from shapely.errors import GEOSException

import direct_edit
import furnishing
import revision_dialogue as dialogue
from architecture_brief import interpret, parse_edit
from architecture_engine import MAX_TRIALS, checked_requirements, _rank, digest
from plan_changes import resize, shorten_routes, windows
from plan_quality import audit, private_route
from revision_geometry import partitions, storage_access, wardrobes
from studio_plan import folded
from redistribution import at_destination, office, relocate


def clean(value):
    return " ".join(folded(value).replace("’", "'").strip(" .!?").split())


def command(instruction):
    """Parse one complete edit, never a valid prefix of an unrelated command."""
    s = clean(instruction)
    if s.startswith(("ajoute-y ", "add there ")):
        # The command must refer to one storage item only, with no
        # conflicting named destination.
        plain = re.sub(r"^ajoute-y |^add there ", "ajoute ", s)
        item = command(plain)
        if item and item["action"] == "wardrobe" and not item["name"]:
            return item
        return None
    if s.startswith(("transforme-", "convert it ", "lock it", "keep it")):
        return dialogue.conversational(s)
    if re.fullmatch(r"(?:garde|conserve|verrouille|fige|keep|lock) (?:les |l'|the )?"
                    r"(?:murs exterieurs|facades?|enveloppe|external walls|envelope)", s):
        return dict(action="shell")
    if match := re.fullmatch(r"(?:ajoute|ajouter|installe|place|cree|add|install) (?:une? |a )?"
                             r"(?:dressing(?: integre)?|placard|rangement|armoire|wardrobe|closet)"
                             r"(?: (?:de )?(\d{1,4}(?:[.,]\d{1,3})?)\s*(mm|cm|m))?"
                             r"(?: (?:dans |a |au |in |to )(?:(?:le |la |the |l'))?(.{1,64}))?", s):
        width = None
        if match[1]:
            mm = Decimal(match[1].replace(",", "."))*{"mm": 1, "cm": 10, "m": 1000}[match[2]]
            if not 600 <= mm <= 3000 or mm % 1:
                return None
            width = int(mm)
        return dict(action="wardrobe", name=match[3], width=width)
    if m := re.fullmatch(r"(?:transforme[r]?|convertis|convertir|amenage|convert|turn|change) "
                          r"(?:la |le |the )?(.{1,64}?) (?:en|into|to) (?:un |a |an )?"
                          r"(?:bureau|office|home office|study)", s):
        return dict(action="convert", name=m[1])
    if m := re.fullmatch(r"(?:deplace[r]?|rapproche|place|move|relocate) (?:la |the )?(?:cuisine|kitchen) "
                          r"(?:(pres du jardin|cote jardin|vers le jardin|a cote du jardin|near the garden|"
                          r"by the garden|near garden|garden side) ?)?"
                          r"(?:(?:au |a l'|vers le |vers l'|cote |sur la facade |en facade |to the |on the |"
                          r"towards the |to |facing )?(nord|sud|est|ouest|north|south|east|west))?", s):
        side = {"nord": "north", "sud": "south", "ouest": "west", "est": "east"}.get(m[2], m[2])
        if m[1] or m[2]:
            return dict(action="kitchen", side=side, garden=bool(m[1]))
    value = parse_edit(s)
    if value:
        return value
    if re.fullmatch(r"(?:garde|conserve|keep) (?:les |l'|the )?(?:murs exterieurs|enveloppe|external walls|envelope)"
                    r"(?: et |, | and )(?:modifie|change|revise|redistribue) (?:uniquement |only )?"
                    r"(?:la |l'|the )?(?:distribution interieure|interieur|interior(?: layout)?)", s):
        return dict(action="interior")
    if match := re.fullmatch(r"(?:conserve|garde|fige|preserve|keep) (?:le |la |les |the |l')?(.{1,64})", s):
        return dict(action="lock", name=match[1])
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
        name = None if match[2] in ("cette piece", "this room", "it") else match[2]
        return dict(action="delta", name=name, delta=sign*int(Decimal(match[3].replace(",", "."))*1000000))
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
    return dialogue.conversational(s)


_ALIASES = {"sejour": "living", "salon": "living", "living room": "living", "living": "living",
            "entree": "entry", "entry": "entry", "entrance": "entry", "cuisine": "kitchen", "kitchen": "kitchen",
            "salle de bains": "bath", "salle de bain": "bath", "salle d'eau": "bath", "bathroom": "bath",
            "couloir": "corridor", "degagement": "corridor", "corridor": "corridor", "chambre": "bedroom",
            "bedroom": "bedroom", "wc": "wc"}


def _matches(cells, phrase):
    name = clean(phrase)
    matches = [i for i, c in cells.items() if clean(c["name"]) == name]
    if not matches:
        if name in ("chambre parentale", "suite parentale", "master bedroom"):
            matches = [i for i, c in cells.items() if c.get("master")]
        elif match := re.fullmatch(r"(?:chambre|bedroom) (?:n°\s*)?(\d{1,2})", name):
            matches = [i for i, c in cells.items() if c["role"] == "bedroom"
                       and re.fullmatch(r"(?:chambre|bedroom) "+match[1], clean(c["name"]))]
        elif name in _ALIASES:
            matches = [i for i, c in cells.items() if _ALIASES[name] == c["role"]]
    return matches


def _locked(plan, locks, shell):
    # Compare footprints, furniture and physical openings. Open-use boundary
    # segmentation can change without moving the locked footprint.
    parts = [plan["envelope"]]
    if shell:
        # Locks protect the physical shell. A fixed window may serve a different
        # *unlocked* open use after redistribution without moving its aperture.
        windows = [dict(o, a=0) if o["kind"] == "window" else o for o in plan["openings"] if o["b"] == 0]
        parts += [plan["geometry"]["walls"], plan["geometry"]["windows"], windows]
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
    lounge = next((c for c in plan["cells"] if c["role"] == "living"), None)
    if not lounge or lounge["number"] in locks:
        return
    for amount in (160000, -160000, 90000, -90000):
        options = resize(plan, lounge["number"], amount, locks, update_targets=False)
        for proposal, _ in options:
            yield proposal, ("alternative",)
            break


def _describe(source, plan, event, tr):
    lines = list(event[1]) if event[0] == "direct" else []
    if event[0] == "window":
        _, n, side, width = event
        direction = tr({"north": "nord", "south": "sud", "west": "ouest", "east": "est"}[side], side)
        room = next(c["name"] for c in plan["cells"] if c["number"] == n)
        lines.append(tr(f"{room} · nouvelle fenêtre de {width} mm côté {direction}.",
                        f"{room} · new {width} mm window facing {direction}."))
    if event[0] == "routes":
        lines.append(tr(f"Portes rapprochées de l’entrée de {event[1]} mm cumulés le long du dégagement.",
                        f"Doors moved a combined {event[1]} mm towards the entrance along the corridor."))
    if event[0] == "wardrobe":
        _, n, width, depth = event
        name = next(c["name"] for c in plan["cells"] if c["number"] == n)
        lines.append(tr(f"{name} · placard coulissant de {width} × {depth} mm, passage frontal de 800 mm.",
                        f"{name} · sliding wardrobe {width} × {depth} mm, 800 mm front clearance."))
    if event[0] == "partition":
        _, n, j, delta, openings = event
        rooms = {c["number"]: c["name"] for c in plan["cells"]}
        lines.append(tr(f"Cloison entre {rooms[n]} et {rooms[j]} déplacée de {delta} mm. Mobilier recalé.",
                        f"Partition between {rooms[n]} and {rooms[j]} shifted by {delta} mm. Furniture realigned."))
        for kind, step in openings:
            element = "Porte" if kind == "door" else "Fenêtre"
            lines.append(tr(f"{element} déplacée de {step} mm.", f"{kind.title()} moved by {step} mm."))
    if event[0] == "office":
        _, old_name, name = event
        lines.append(tr(f"{old_name} → {name}. Lit remplacé par un bureau et un siège. Fenêtre et accès conservés.",
                        f"{old_name} → {name}. Desk and chair replace the bed. Window and access retained."))
    if event[0] == "relocate":
        _, direction, lit, bay = event
        point = tr({"west": "ouest", "east": "est", "south": "sud", "north": "nord",
                    "entry": "entrée"}[direction], direction)
        lines.append(tr(f"Cuisine déplacée côté {point}. Plan de travail et salon réimplantés. Réseaux à vérifier.",
                        f"Kitchen moved towards {point}. Counter and lounge rearranged. Check services."))
        if bay:
            lines.extend(_describe(plan, plan, bay, tr))
        if not lit:
            lines.append(tr("Cuisine ouverte sans fenêtre propre. Vérifier éclairage et ventilation.",
                            "Open kitchen without a dedicated window. Check daylight and ventilation."))
    if event[0] == "kitchen":
        lines.append(tr("Cuisine et entrée déjà contiguës, position conservée.",
                        "Kitchen and entrance are already adjacent. Location retained."))
    old = _areas(source)
    for c in plan["cells"]:
        before = old[c["number"]]
        if abs(before-c["area_mm2"]) >= 5000:
            lines.append(f"{c['name']} · {before/1e6:.2f} → {c['area_mm2']/1e6:.2f} m²")
    if any(abs(old[k]-v) >= 5000 for k, v in _areas(plan).items()):
        lines.append(tr("Surface utile totale conservée. Les pièces adjacentes compensent l’écart.",
                        "Total net area preserved. Adjacent rooms compensate for the difference."))
    return lines


def validated(plan, text, lang, *, refresh=False):
    """Audit a stored or regenerated version, including all mandatory constraints."""
    if plan.get("kind") != "architecture" or plan.get("version") not in ("2.8", "2.9"):
        raise ValueError("Version")
    rules = interpret(text, lang)["program"]["requirements"]
    issues, checks = checked_requirements(plan, rules, lang)
    if any(i["severity"] == "critical" for i in issues) or not storage_access(plan):
        raise ValueError("Geometry or requirements")
    if refresh:
        plan["requirements"] = checks
    return issues


_OPERATIONS = (
    r"agrandis|agrandir|augmente|reduis|reduire|diminue|enlarge|increase|reduce|shrink|"
    r"ajoute|ajouter|cree|installe|place|add|install|create|passe[r]?|modifie[r]?|fixe[r]?|set|change|"
    r"verrouille[r]?|deverrouille[r]?|unlock|lock|keep|preserve|conserve|garde|fige|"
    r"optimise[r]?|optimize|improve|ameliore|propose|genere|generate|show|suggest|"
    r"transfere[r]?|transfer|deplace[r]?|rapproche|move|relocate|transforme[r]?|convertis|convertir|amenage|convert|turn"
)
_SEPARATOR = re.compile(r"(?:\s*[,.;]\s*(?:(?:puis|et|and|then) )?| (?:et|puis|and|then|and then) )"
                        r"(?=(?:" + _OPERATIONS + r")\b)")
_LOCKS = ("lock", "unlock", "shell")


def instructions(value):
    """Split before a known operation, never on decimal commas or within a room name."""
    sentence = clean(value.replace("\n", "; "))
    handles = direct_edit.parse(sentence)
    if handles:
        return [handles]
    single = command(sentence)
    if single and single["action"] == "interior":
        return [single]
    edits = []
    for clause in _SEPARATOR.split(sentence):
        edit = command(clause)
        if not edit:
            return []
        # A single locking clause may also lock the façade. No implicit
        # unlocking of rooms or façade is accepted through these suffixes.
        if edit["action"] == "lock" and edit["name"]:
            name = re.sub(r" (?:et|ainsi que|and|as well as) (?:les |l'|the )?"
                          r"(?:murs exterieurs|enveloppe|external walls|envelope)$", "", edit["name"])
            if name != edit["name"]:
                edits.append(dict(action="shell"))
                edit["name"] = name
        edits.append(edit)
    return edits


def _next_plan(source, edit, locks, shell):
    """Propose actual geometry or fail the entire request."""
    action = edit["action"]
    target = edit.get("target")
    if action == "window":
        yield from windows(source, target, edit["width"], edit["direction"])
    elif action == "wardrobe":
        yield from wardrobes(source, target, edit["width"])
    elif action in ("set_area", "delta"):
        cell = next(c for c in source["cells"] if c["number"] == target)
        delta = edit["delta"] if action == "delta" else round(edit["area"]*1e6)-cell["area_mm2"]
        if abs(delta) < 5000:
            return
        absolute = action == "set_area"
        if cell["role"] in ("entry", "living", "kitchen", "corridor"):
            yield from resize(source, target, delta, locks, absolute=absolute)
        else:
            yield from partitions(source, target, delta, locks, absolute=absolute, shell=shell)
    elif action == "convert":
        yield from office(source, target, edit["lang"])
    elif action == "kitchen":
        side = edit.get("side", "entry")
        if at_destination(source, side):
            yield deepcopy(source), ("kitchen",)
        else:
            yield from relocate(source, side, locks, shell)
    elif action in _LOCKS:
        yield deepcopy(source), ("lock",)
    elif action in ("interior", "variants", "routes"):
        yield from _alternative(source, locks, action == "routes")


def _round_robin(paths, edit, locks, shell):
    # Each saved intermediate gets a chance even when the first produces
    # many options. Never expose an intermediate or keep a partial result.
    streams = [_next_plan(p, edit, locks, shell) for p, _ in paths]
    for options in zip_longest(*streams):
        for (parent, changes), proposal in zip(paths, options):
            if proposal is not None:
                q, event = proposal
                yield parent, changes, q, event


def _area_limits(candidate, initial, minima, tr):
    below, tradeoffs = [], []
    for row in candidate["cells"]:
        n, measured = row["number"], row["area_mm2"]
        original = initial[n]
        if measured + .001 < minima.get(n, 0)*1e6:
            below.append(f"{row['name']} · {measured/1e6:.4f} m² < {minima[n]:g} m²")
        if abs(measured-original*1e6) > original*50000 + .001:
            difference = 100*(measured/(original*1e6)-1)
            tradeoffs.append(f"{row['name']} · " + tr("cible initiale ", "initial target ") +
                             f"{original:.2f} m² → {measured/1e6:.2f} m² ({difference:+.2f} %)")
    return below, tradeoffs


def revise(source, source_id, text, request):
    """Process one atomic request. Locks apply to every step, irrespective of word order."""
    lang = request["lang"]

    def tr(fr, en):
        return fr if lang == "fr" else en

    instruction = request["instruction"]
    edits = instructions(instruction)
    action = edits[0]["action"] if len(edits) == 1 else "sequence" if edits else "unknown"
    report = dict(feasible=False, action=action, issues=[], variants=[], token=None, attempts=0)

    def reject(code, fr, en, suggestion=None):
        report["issues"] = [dict(id=code, severity="critical", location=tr("Révision", "Revision"),
                                message=tr(fr, en), suggestion=suggestion or
                                tr("Revoir les contraintes ou choisir une autre consigne.",
                                   "Review constraints or try a different instruction."))]
        return report, []

    if not edits:
        return reject("INSTRUCTION", "Une des consignes est inconnue. Aucune modification appliquée.",
                      "An instruction was not recognised. No changes applied.",
                      tr("Exemple · Agrandis le séjour de 1 m².", "Example · Increase the living room by 1 m²."))
    if len(edits) > 8 or sum(e["action"] not in _LOCKS for e in edits) > 4:
        return reject("LIMIT", "Quatre opérations au maximum par révision, hors verrous.",
                      "Up to four edits per revision, excluding locks.")
    try:
        validated(source, text, lang)
    except (ValueError, GEOSException):
        return reject("SOURCE", "Étude d’origine non vérifiable.", "Cannot verify the original study.")

    # P2 furnished apartments carried a four-seat group but no capacity field.
    # Preserve it on the working copy only. Reprinting an archive never upgrades it.
    if source.get("furnishing") and "dining_seats" not in source:
        kinds = [o["kind"] for o in source["objects"]]
        if kinds.count("dining_table") == 1 and kinds.count("dining_chair") == 4:
            source = dict(source, dining_seats=4)
    cells = {c["number"]: c for c in source["cells"]}
    lounge = next((n for n, cell in cells.items() if cell["role"] == "living"), None)
    previous = source.get("revision", {})
    original = previous.get("original_targets") or [
        dict(number=n, requested=c["requested"]) for n, c in cells.items()]
    initial = {c["number"]: c["requested"] for c in original}
    minima = {int(n): value for n, value in request.get("protected_minima", {}).items()}
    protect = request.get("protect_initial", False)
    locks = set(request["locked_rooms"])
    shell = request["lock_envelope"] or any(e["action"] in ("shell", "interior") for e in edits)
    inherited = set(previous.get("locked_rooms", []))
    if not inherited <= cells.keys():
        return reject("SOURCE", "Verrous d’origine incohérents.", "Invalid original room locks.")
    old_minima = {int(n): v for n, v in previous.get("protected_minima", {}).items()}
    weakened = bool(inherited - locks or (previous.get("lock_envelope") and not shell)
                    or (previous.get("protect_initial") and not protect)
                    or any(minima.get(n, 0) < v for n, v in old_minima.items()))
    released = weakened and request.get("release_protections", False)
    if weakened and not released:
        # Missing checkboxes in an old client must never discard restrictions.
        locks.update(inherited)
        shell |= previous.get("lock_envelope", False)
        protect |= previous.get("protect_initial", False)
        for number, amount in old_minima.items():
            minima[number] = max(minima.get(number, 0), amount)
    if set(initial) != set(cells) or not all(isfinite(v) and v > 0 for v in initial.values()):
        return reject("SOURCE", "Cibles initiales incohérentes.", "Invalid original targets.")
    if not minima.keys() <= cells.keys() or not all(isfinite(v) and v > 0 for v in minima.values()):
        return reject("MINIMUM", "Vérifier les pièces et les surfaces minimales.", "Check rooms and minimum areas.")

    try:
        focus, notes = dialogue.resolve(edits, cells, previous, request.get("answers", {}), _matches, tr)
    except dialogue.Question as question:
        report["clarification"] = question.data
        return reject(question.code, question.data["question"], question.data["question"],
                      tr("Précisez la demande avant de vérifier la modification.",
                         "Clarify this request before checking the change."))
    except dialogue.InvalidAnswer:
        return reject("ANSWER", "Réponse périmée ou incompatible. Relancez la demande.",
                      "Outdated or incompatible answer. Start the request again.")
    if focus is None:
        return reject("AMBIGUOUS", "Pièce inconnue. Indiquer son nom exact avec son numéro.",
                      "Unknown room. Use its exact name including its number.")
    if released:
        notes.append(tr("Levée des protections décochées confirmée.", "Release of unticked protections confirmed."))
    elif weakened:
        notes.append(tr("Protections antérieures conservées.", "Previous protections retained."))
    locked = {e["target"] for e in edits if e["action"] == "lock"}
    unlocked = {e["target"] for e in edits if e["action"] == "unlock"}
    changes = [e for e in edits if e["action"] not in _LOCKS]
    if not locks.issubset(cells):
        return reject("AMBIGUOUS", "Verrou sur une pièce inconnue.", "Lock on an unknown room.")
    if locked & unlocked or (changes and locks & unlocked):
        return reject("CONFLICT", "Verrous contradictoires. Décocher d’abord la pièce à modifier.",
                      "Conflicting locks. Uncheck the room you want to change first.")
    locks = (locks | locked) - unlocked
    if any(e.get("target") in locks or e.get("donor") in locks for e in changes):
        return reject("LOCKED", "La pièce demandée est verrouillée.", "The requested room is locked.",
                      tr("Décocher cette pièce pour autoriser la modification.", "Uncheck this room to allow the change."))
    if any(e["action"] == "window" for e in changes) and shell:
        return reject("SHELL", "Les ouvertures de façade sont verrouillées.", "Façade openings are locked.",
                      tr("Déverrouiller l’enveloppe avant d’ajouter une fenêtre.",
                         "Unlock the envelope before adding a window."))
    kitchen_edits = [e for e in changes if e["action"] == "kitchen"]
    if len(kitchen_edits) > 1:
        return reject("CONFLICT", "Indiquer une seule destination pour la cuisine.",
                      "Choose only one kitchen destination.")
    for e in changes:
        if e["action"] == "convert":
            e["lang"] = lang
    if source.get("extended") and any(e["action"] not in ("wardrobe", "convert", "kitchen") for e in changes):
        return reject("TYPOLOGY", "La retouche locale de cette typologie nécessite une nouvelle distribution.",
                      "This building type requires a new layout for a local change.",
                      tr("Modifier le programme et relancer le calcul.", "Edit the brief and generate a new layout."))
    if kitchen_edits:
        destination = kitchen_edits[0].get("side", "entry")
        if at_destination(source, destination):
            if destination != "entry":
                return reject("ALREADY_ON_SIDE", "La cuisine touche déjà la façade demandée.",
                              "The kitchen already touches this façade.")
            if action == "kitchen":
                return reject("ALREADY_ADJACENT", "La cuisine et l’entrée ont déjà un côté commun.",
                              "The kitchen and entrance already share a side.")
        elif any(cells[n]["role"] in ("living", "kitchen") for n in locks):
            return reject("LOCKED", "La cuisine ou le séjour est verrouillé.",
                          "The kitchen or living room is locked.")

    fingerprint = _locked(source, locks, shell)
    fixed_mm2 = sum(_areas(source).values())
    approved = [(source, notes)]
    # Reserve both ends of a named transfer throughout a chain. Do not take
    # surface from another room when the intended neighbour is unavailable.
    targets = [e["target"] for e in changes if e["action"] in ("delta", "set_area")]
    targets += [e["donor"] for e in changes if "donor" in e]
    if len(targets) != len(set(targets)):
        return reject("CONFLICT", "Deux consignes de surface visent la même pièce.",
                      "Two area instructions affect the same room.")
    kitchen = False
    for step in changes or [dict(action="lock")]:
        choice = step["action"]
        active_locks = locks.copy()
        if choice in ("delta", "set_area", "variants", "interior"):
            # Deltas refer to the verified source. An earlier resize must never
            # borrow from a later target before its own delta is evaluated.
            if "donor" in step:
                active_locks.update(cells.keys() - {step["donor"], step["target"]})
            else:
                active_locks.update(n for n in targets if n != step.get("target"))
        kitchen = kitchen or choice == "kitchen"
        seen, valid = set(), []
        lost_route = False
        lost_dining = False
        violations, warnings = [], []
        if choice == "direct":
            try:
                result, event = direct_edit.apply(source, step["moves"], locks, shell, tr)
            except direct_edit.Blocked as exc:
                return reject(*exc.reason)
            options = [(source, approved[0][1], result, event)]
        else:
            options = _round_robin(approved, step, active_locks, shell)
        for before, notes, candidate, event in islice(options, MAX_TRIALS):
            report["attempts"] += 1
            if "donor" in step:
                donor, target = step["donor"], step["target"]
                amounts, new_amounts = _areas(before), _areas(candidate)
                transfer = new_amounts[target] - amounts[target]
                if (abs(transfer-step["delta"]) > 5000 or transfer <= 0
                        or amounts[donor]-new_amounts[donor] != transfer):
                    continue
                actual = f"{transfer/1e6:.4f}".replace(".", "," if lang == "fr" else ".")
                notes = notes + [f"{cells[donor]['name']} → {cells[target]['name']} · {actual} m²"]
            # An open boundary can cut through the pullback zone without touching
            # the table itself. Keep locks and run the full audit after re-fitting.
            if "dining_seats" in before and event[0] in ("resize", "alternative", "wardrobe"):
                if not furnishing.dining_valid(candidate):
                    if lounge in active_locks or not furnishing.rearrange_dining(candidate):
                        lost_dining = True
                        continue
                    notes = notes + [tr("Coin repas réimplanté dans le séjour, nombre de places conservé.",
                                        "Dining area repositioned in the living room, seat count preserved.")]
            shape_id = digest([candidate["cells"], candidate["openings"], candidate["objects"]])
            if shape_id in seen:
                continue
            seen.add(shape_id)
            if (sum(_areas(candidate).values()) != fixed_mm2 or fingerprint != _locked(candidate, locks, shell)
                    or abs(sum(c["requested"] for c in candidate["cells"])-candidate["requested_area"]) > .001
                    or kitchen and not at_destination(candidate, destination)):
                continue
            try:
                candidate["issues"] = validated(candidate, text, lang, refresh=True)
            except (ValueError, GEOSException):
                if choice == "direct":
                    reason = [i for i in audit(candidate, lang) if i["severity"] == "critical"]
                    if reason:
                        report["issues"] = reason
                        return report, []
                continue
            # Consent never transfers to a different plan. Existing studies
            # remain available for viewing and exact reprints.
            if not private_route(candidate):
                lost_route = True
                continue
            candidate.pop("via_living", None)
            below, outside = _area_limits(candidate, initial, minima, tr)
            if below:
                violations.extend(below)
                continue
            if outside and protect:
                warnings.extend(outside)
                continue
            valid.append((candidate, notes + _describe(before, candidate, event, tr)))
            if len(valid) == 3:
                break
        if not valid:
            if lost_route:
                return reject("PRIVATE_ROUTE", "La modification ne conserve pas l’accès direct au dégagement.",
                              "The edit does not preserve direct hall access.",
                              tr("Revoir la modification ou refaire une étude des accès.",
                                 "Revise the edit or run a new access study."))
            if violations:
                return reject("MINIMUM", "Minimum non respecté. "+violations[0],
                              "Minimum not met. "+violations[0], tr("Réduire le transfert demandé.",
                                                                     "Request a smaller transfer."))
            if warnings:
                return reject("PROTECTED", "Écart supérieur à 5 % du programme initial. "+warnings[0],
                              "More than 5% away from the original programme. "+warnings[0],
                              tr("Réduire la demande ou désactiver la protection pour examiner les écarts.",
                                 "Reduce the change or turn off protection to review the differences."))
            if lost_dining:
                return reject("DINING_FIT", "Aucun emplacement vérifié pour la table et le recul des chaises.",
                              "No verified space for the table and chair pullback.",
                              tr("Préserver davantage d’espace libre dans le séjour.",
                                 "Keep more free space in the living room."))
            if choice == "window":
                return reject("NO_BAY", "Aucun pan de façade libre compatible avec cette fenêtre.",
                              "No free façade segment fits this window.")
            if choice == "wardrobe":
                return reject("NO_STORAGE", "Aucun mur libre avec 800 mm de recul pour le placard.",
                              "No free wall with 800 mm front clearance for this wardrobe.")
            if choice == "routes":
                return reject("NO_ROUTE", "Aucun rapprochement de porte possible avec ces verrous et passages.",
                              "No door can be moved closer with the current locks and clearances.")
            if choice == "convert":
                return reject("OFFICE", "Impossible d’aménager cette chambre en bureau avec les contraintes en vigueur.",
                              "This bedroom cannot become an office with the current constraints.",
                              tr("Choisir une chambre avec fenêtre et vérifier les orientations imposées.",
                                 "Use a bedroom with a window and check required orientations."))
            if choice == "kitchen":
                return reject("ADJACENCY", "Aucun déplacement local sûr pour ces pièces.",
                              "No safe local move for these rooms.")
            if "donor" in step:
                return reject("TRANSFER", "Aucun transfert direct vérifié entre ces pièces. Aucune autre pièce débitée.",
                              "No verified direct transfer between these rooms. No area taken elsewhere.",
                              tr("Choisir deux pièces contiguës ou demander une surface plus petite.",
                                 "Choose adjoining rooms or request a smaller area."))
            if choice in ("set_area", "delta"):
                target = step["target"]
                if cells[target]["role"] not in ("entry", "living", "kitchen", "corridor"):
                    return reject("ENCLOSED", "Aucun déplacement sûr d’une cloison commune avec ces verrous et baies.",
                                  "No safe shared partition move with these locks and openings.",
                                  tr("Essayer une surface plus proche ou reprendre le programme.",
                                     "Try a closer area or edit the brief."))
            return reject("NO_FIT", "Aucune modification vérifiée sans compromettre une pièce ou un passage.",
                          "No verified change keeps every room and passage usable.",
                          tr("Essayer un écart plus petit ou libérer une pièce voisine.",
                             "Try a smaller change or unlock an adjacent room."))
        approved = valid

    plans = []
    for p, lines in approved:
        score, reasons = _rank(p, tr)
        if locks:
            names = ", ".join(cells[i]["name"] for i in sorted(locks))
            lines.append(tr("Pièces verrouillées · ", "Locked rooms · ")+names)
        if unlocked:
            names = ", ".join(cells[i]["name"] for i in sorted(unlocked))
            lines.append(tr("Déverrouillage · ", "Unlocked · ")+names)
        lines.append(tr("Façade et baies verrouillées.", "Façade and openings locked.") if shell else
                     tr("Façade modifiable. Emprise conservée.", "Façade unlocked. Footprint preserved."))
        _, tradeoffs = _area_limits(p, initial, minima, tr)
        revision = dict(number=previous.get("number", 0)+1, parent_id=source_id,
                        instruction=instruction, locked_rooms=sorted(locks), lock_envelope=shell,
                        action=action, changes=lines, original_targets=original, tradeoffs=tradeoffs,
                        protected_minima={str(n): v for n, v in minima.items()}, protect_initial=protect)
        if focus:
            revision["focus_room"] = focus
        if request.get("answers"):
            revision["answers"] = dict(request["answers"])
        if released:
            revision["release_protections"] = True
        shape_id = digest([p["cells"], p["openings"], p["objects"]])
        p.update(revision=revision, id=digest([shape_id, revision])[:16], score=score,
                 engine_version="2.11" if action == "direct" else "2.10", reasons=reasons)
        # A direct edit is an explicit design choice. Recheck it without
        # silently overriding it or copying the parent repair history.
        p.pop("coordination", None)
        if source.get("coordination"):
            from architectural_coordinator import coordinate
            rules = interpret(text, lang)["program"]["requirements"]
            result = coordinate(p, rules, lang, apartment=bool(p.get("furnishing")),
                                locked_rooms=locks, check_only=True)
            if result.plan is None:
                report["coordination"] = result.analysis
                report["issues"] = result.issues
                continue
            p = result.plan
            p["coordination"]["parent_revision"] = source["coordination"]["model_revision"]
        plans.append(p)
    if not plans:
        return report, []
    report.pop("coordination", None)
    report["issues"] = []
    report.update(feasible=True, token=digest([source_id, request, plans]))
    for p in plans:
        summary = {k: p[k] for k in ("id", "score", "area", "issues", "reasons", "metrics", "comfort_study",
                                        "courtyard", "indoor_area", "coordination") if k in p}
        summary.update({k: p["revision"][k] for k in ("changes", "tradeoffs", "original_targets")})
        summary["cells"] = [{k: c[k] for k in ("number", "group", "name", "area", "requested")} for c in p["cells"]]
        for row in summary["cells"]:
            prior_name = cells[row["number"]]["name"]
            if row["name"] != prior_name:
                row["previous_name"] = prior_name
        report["variants"].append(summary)
    return report, plans
