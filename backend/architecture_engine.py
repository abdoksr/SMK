"""SMK 2.8. Pure, offline feasibility, generation and validation pipeline.

The browser submits a programme, never geometry. The review identifier binds
consent to a canonical input and the exact audited proposals. No user text or
drawings cached between requests. The solver explores bounded discrete families;
running out of candidates is not a proof of general infeasibility.
"""
from collections import Counter

from plan_comparison import quality
from decimal import Decimal
from hashlib import sha256
from itertools import islice
import json
import re
from threading import BoundedSemaphore

import architecture_brief
import architectural_coordinator as coordinator
import plan_circulation
import habitat_quality
import plan_diversity
import side_entry
from furnishing import dining_valid
from partition_bounds import trial_changes, two_band_excess
from plan_geometry import apartment, reflect
from plan_quality import audit, private_route
from plan_solver import expand, layouts, living_possible, rejection, spatial_work
import studio_plan

_WORKERS = BoundedSemaphore(1)
_FIELDS = ("width", "depth", "wall", "partition", "min_door")
MAX_TRIALS = 5


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def checked_requirements(plan, rules, lang):
    """Use the same constraint statuses on originals and edited candidates."""
    def tr(fr, en):
        return fr if lang == "fr" else en

    errors = audit(plan, lang)
    checks = []

    def dining_error(count, code, name):
        return dict(id=code, severity="critical", location=name,
                    message=tr(f"Aucune implantation vérifiée pour {count} places dans le séjour.",
                               f"No verified dining layout for {count} in the living room."),
                    suggestion=tr("Revoir la forme du séjour, les passages et le recul des chaises.",
                                  "Review living room shape, walkways and chair clearance."))

    if "dining_seats" in plan and not any(r["kind"] == "dining" for r in rules) and not dining_valid(plan):
        errors.append(dining_error(plan["dining_seats"], "DINING_FIT", tr("Séjour", "Living room")))
    for rule in rules:
        ok = _check(rule, plan)
        checks.append(dict(id=rule["id"], source=rule["source"], mandatory=rule["mandatory"],
                           status="applied" if ok else "review",
                           message=tr("Vérifiée sur la géométrie.", "Checked on geometry.") if ok else
                           tr("Préférence à revoir.", "Preference to review.")))
        if rule["kind"] == "dining":
            count = rule["seats"]
            if not ok:
                error = dining_error(count, rule["id"], rule["source"])
                checks[-1]["message"] = error["message"]
                errors.append(error)
            else:
                checks[-1]["message"] = tr(f"Table et {count} chaises vérifiées dans le séjour.",
                                            f"Table and {count} chairs checked in the living room.")
            continue
        if rule["kind"] == "style":
            checks[-1]["message"] = tr("Style à valider par l’architecte.", "Style needs architectural review.")
        if rule["kind"] == "site" and ok:
            checks[-1]["message"] = tr("Surface brute uniquement. Limites et reculs à vérifier.",
                                       "Gross area only. Check boundaries and setbacks.")
        if not ok:
            errors.append(dict(id=rule["id"], severity="critical" if rule["mandatory"] else "warning",
                               location=rule["source"], message=checks[-1]["message"] if rule["kind"] == "style" else
                               tr("Aucune ouverture vérifiée sur la façade demandée." if rule["kind"]=="orientation" else
                                  "La liaison ou l’ouverture demandée n’est pas vérifiée.",
                                  "No verified opening on the requested façade." if rule["kind"]=="orientation" else
                                  "The requested connection or opening was not verified."),
                               suggestion=tr("Revoir les choix esthétiques avec l’architecte.", "Review aesthetics with the architect.")
                               if rule["kind"] == "style" else
                               tr("Revoir la disposition ou l’orientation demandée.", "Review layout or orientation.")))
    return errors, checks


def _check(rule, plan):
    """Check semantics against built openings, not inferred solver intentions."""
    kind = rule["kind"]
    if kind == "no_opening":
        # This side must remain continuous on the lot line. Openings into a
        # courtyard are interior. For stepped outlines the relevant boundary
        # may differ from the bounding rectangle and needs a site survey.
        if plan.get("footprint"):
            from extended_geometry import blind_side
            return blind_side(plan, rule["direction"])
        index, edge = {"north": (3, round(plan["depth"]*1000)), "south": (1, 0),
                       "east": (2, round(plan["width"]*1000)), "west": (0, 0)}[rule["direction"]]
        return all(op["box"][index] != edge for op in plan["openings"])
    if kind == "dining":
        return plan.get("dining_seats") == rule["seats"] and dining_valid(plan)
    if kind == "review":
        return False
    if kind == "style":
        # A plan's aesthetic style can only be assessed by the architect.
        return False
    if kind == "site":
        return 0 < plan["width"]*plan["depth"] <= float(rule["subject"])
    if kind == "patio":
        from shapely import Polygon, Point
        centre = Point(plan["width"]*500, plan["depth"]*500)
        return any(c["number"] == plan.get("courtyard") and c["role"] == "patio"
                   and Polygon(c["polygon"]).contains(centre) for c in plan["cells"])
    ops = plan["openings"]
    if kind == "min_door":
        return all(o["clear"] >= rule["value_mm"] for o in ops if o["kind"] == "door")
    role, target = rule["subject"], rule["target"]
    subjects = [c["number"] for c in plan["cells"] if c["role"] == role or
                (role == "master" and c.get("master")) or (role == "large_window" and c["role"] == "living")]
    targets = [c["number"] for c in plan["cells"] if c["role"] == target]
    if not subjects or (target and not targets):
        return False
    for i in subjects:
        openings = [o for o in ops if i in (o["a"], o["b"])]
        external = [o for o in openings if not o["b"]]
        if kind == "orientation":
            index, expected = {"north": (3, round(plan["depth"]*1000)), "south": (1, 0),
                               "west": (0, 0), "east": (2, round(plan["width"]*1000))}[rule["direction"]]
            if not any(o["box"][index] == expected and o["kind"] in (("door", "window") if role == "reception" else
                                          (("door",) if role == "entry" else ("window",)))
                       and (role != "large_window" or o["clear"] >= 1800) for o in external):
                return False
        elif kind == "window":
            if not any(o["kind"] == "window" and (role != "large_window" or o["clear"] >= 1800) for o in external):
                return False
        elif kind == "separate":
            if any(o["kind"] == "open" for o in openings) or not any(o["kind"] == "door" for o in openings):
                return False
        elif kind in ("access", "open_to", "no_access"):
            links = [o for o in openings if o["a"]+o["b"]-i in targets and o["kind"] in ("door", "open")]
            if kind == "no_access":
                if links:
                    return False
            elif not any(o["clear"] >= 800 and (kind != "open_to" or o["kind"] == "open") for o in links):
                return False
        else:
            return False
    return True


def _candidates(rows, rooms, env, size, south, lang, allow_living=False, lateral=False):
    if studio_plan.eligible(rooms, env):
        for option in (False, True):
            yield reflect(studio_plan.generate(rooms, env, lang, detailed=True, alternative=option), south=south)
        return
    def drawings(program):
        solutions = layouts(program, size, allow_living=allow_living, lateral=lateral)
        options = plan_diversity.distributions(solutions, program, size, MAX_TRIALS)
        if not allow_living:
            options = plan_circulation.routes(options, program, size)
        for sol in options:
            try:
                drawing = apartment(program, env, size, sol)
            except ValueError:
                # A disconnected residual or a missing return excludes only this placement.
                continue
            yield reflect(drawing, False, south)

    # Try a separately solved enclosed kitchen only if the brief leaves it
    # open to interpretation and the default routes lack a diverse trio.
    alternate = None
    kitchen = next(r for r in rows if r["role"] == "kitchen")
    if not (allow_living or lateral or kitchen.get("open_kitchen") or kitchen.get("closed")
            or re.search(r"\b(?:ouverte|open)\b", studio_plan.folded(kitchen["name"]))):
        alternate = drawings([dict(r, closed=True) if r is kitchen else r for r in rows])
    yield from plan_diversity.spread(drawings(rows), MAX_TRIALS, apartment=True, alternate=alternate)


def _rank(plan, tr):
    score, reasons = quality(plan, tr)
    plan["comfort_study"] = habitat_quality.analyse(plan)
    if plan.get("distribution") == "service_gallery":
        taken = plan["internal_area"] - sum(c["area_mm2"] for c in plan["cells"])/1e6
        reasons.append(tr(
            "Dégagement transversal, cuisine fermée et écrans de rangement. "
            + f"Cloisons et seuils intérieurs · {taken:.3f} m².".replace(".", ",", 1),
            f"Transverse hall, enclosed kitchen and screened storage. Partitions and thresholds · {taken:.3f} m²."))
    if seats := plan.get("dining_seats"):
        reasons.append(tr(f"Table de {seats} places · recul des chaises de 45 cm minimum",
                          f"Table for {seats} · at least 45 cm of chair pull-back"))
    return score, reasons


def _explore(rows, rooms, env, size, south, lang, balanced, allow_living):
    """Bound alternatives while preserving the old 2.8 family for API clients."""
    base = _candidates(rows, rooms, env, size, south, lang, allow_living)
    if balanced and studio_plan.eligible(rooms, env):
        def studios():
            yield from base
            for objective in ("compact_bath", "wide_kitchen"):
                drawing = studio_plan.generate(rooms, env, lang, detailed=True, alternative=objective)
                yield reflect(drawing, south=south)
        yield from plan_diversity.spread(studios(), MAX_TRIALS)
    else:
        yield from base


def _oriented(rows, rooms, env, size, south, lang, balanced, lateral, allow_living):
    if not lateral or studio_plan.eligible(rooms, env):
        yield from _explore(rows, rooms, env, size, south, lang, balanced, allow_living)
        return
    east = lateral == "east"
    # First preserve the daylight exposures, then examine a perpendicular layout.
    base = _candidates(rows, rooms, env, size, False, lang, allow_living, lateral=True)
    yield from side_entry.transverse(islice(base, MAX_TRIALS), east, south)
    rotated = dict(env, width=env["depth"], depth=env["width"])
    dims = [size[1], size[0], *size[2:]]
    for drawing in _explore(rows, rooms, rotated, dims, not east, lang, balanced, allow_living):
        yield side_entry.transpose(drawing)


def _resize_options(size, net):
    """Nearest alternative shapes given actual partition take-up, never silently applied."""
    w, h, a, t, _ = size
    inner_w, inner_h = w-2*a, h-2*a
    # Exploratory sizes only. Every suggestion is regenerated and audited.
    budget = net*1.035
    seen = {(w,h)}
    def grid(v):
        return 50*round(v/50)
    choices = [(w, grid(budget/inner_w)+2*a), (grid(budget/inner_h)+2*a,h),
               (grid((budget*1.35)**.5)+2*a,grid((budget/1.35)**.5)+2*a)]
    for x,y in choices:
        if (x,y) not in seen and min(x,y)>=3000 and max(x,y)<=30000:
            seen.add((x,y))
            yield x/1000,y/1000


def evaluate(text, rooms, envelope, lang="fr", *, balanced=False, _suggest=True, allow_living=False,
             repair_budget=None, observer=None):
    """Return the public, drawing-free assessment and internal verified models."""
    def tr(fr, en):
        return fr if lang == "fr" else en

    program = architecture_brief.interpret(text, lang)["program"]
    rules = program["requirements"]
    issues, plans, rejected = [], [], []
    report = dict(feasible=False, issues=issues, requirements=[], variants=[], token=None,
                  attempts=0, corrections=0, version="2.8")
    here = tr("Programme", "Brief")

    def issue(code, message, suggestion, field=here, warning=False):
        return dict(id=code, severity="warning" if warning else "critical", location=field,
                    message=message, suggestion=suggestion)

    def reject(errors):
        issues.extend(errors)
        details = coordinator.diagnosis(errors, lang, report["attempts"])
        if rejected:
            exhausted = next((r for r in rejected if r["budget_exhausted"]), None)
            if exhausted:
                details = exhausted
            elif details["outcome"] != "REVIEW_REQUIRED" or errors[0]["id"] not in ("LIVING_CONSENT", "MISSING"):
                details = min(rejected, key=lambda r: len(r["tickets"]))
        report["coordination"] = details
        report["requirements"] = [dict(id=r["id"], source=r["source"],
                                        status="blocked" if r["id"] in {i["id"] for i in errors} else "review",
                                        message=tr("Aucune variante validée.", "No verified option.")) for r in rules]
        return report, []

    env = {k: envelope.get(k, .8 if k == "min_door" else None) for k in _FIELDS}
    missing = [k for k, v in env.items() if not v]
    if missing or not rooms or any(not r.get("area") for r in rooms):
        fields = {"width": "largeur", "depth": "profondeur", "wall": "mur", "partition": "cloison",
                  "min_door": "passage"}
        desc = ", ".join(tr(fields[k], k) for k in missing) or tr("pièces ou surfaces", "rooms or areas")
        return reject([issue("MISSING", tr("Programme incomplet.", "Incomplete brief."),
                             tr("Renseigner ", "Complete ")+desc)])
    if any(Decimal(str(v))*1000 % 1 for v in env.values()):
        return reject([issue("UNITS", tr("Cote non entière en mm.", "Fractional millimetres."),
                             tr("Préciser les cotes au mm.", "Use whole millimetres."))])
    env = {k: float(v) for k, v in env.items()}
    size = [round(v*1000) for v in env.values()]
    W, H, a, t, door = size
    if not (3000 <= min(W, H) and max(W, H) <= 30000 and 120 <= a <= 450 and 60 <= t <= 250
            and 800 <= door <= 1200):
        return reject([issue("DIMENSIONS", tr("Cotes hors plage du moteur.", "Outside solver bounds."),
                             tr("Enveloppe 3 à 30 m, murs 120 à 450 mm, cloisons 60 à 250 mm, passage 800 à 1 200 mm.",
                                "Envelope 3–30 m, walls 120–450 mm, partitions 60–250 mm, clearance 800–1200 mm."))])
    source = studio_plan.folded(text)
    if re.search(r"\b(?:r\s*\+\s*[1-9]\d*|[2-9] (?:niveaux?|storeys?|levels?|stories)|basement|upper floor"
                 r"|second floor|multi[- ]storey|murs? existants?|cloisons? existantes?|existing walls?"
                 r"|plan existant|existing plan|poteaux|colonnes|columns)\b", source):
        return reject([issue("SCOPE", tr("Plusieurs niveaux ou éléments existants à conserver.",
                                         "Multiple levels or existing features to preserve."),
                             tr("Vérifier le relevé et étudier séparément un plateau libre de plain-pied.",
                                "Check the survey and study a single unobstructed level separately."))])
    extended = program["building_type"] in ("office", "villa") or re.search(
        r"\b(?:patio|courtyard|cour interieure|retrait|decroche|encoche|notch|forme en [lu]|(?:plan|maison|villa|logement|appartement|emprise|enveloppe) en [lu]|[lu][- ]shaped|amenagement interieur|interior fit[- ]out)\b",
        studio_plan.folded(text))
    if extended and program["levels"] in (None, 1) and not re.search(
            r"\b(?:mezzanine|duplex|etages?|stairs?|escalier|sous-sol)\b", source):
        from extended_layout import evaluate_extended
        with _WORKERS:
            extra = evaluate_extended(text, rooms, env, size, program, lang, balanced=balanced)
        if extra is not None:
            return extra
    if program["levels"] not in (None, 1) or program["building_type"] in ("office", "villa") or re.search(
            r"\b(?:patio|courtyard|mezzanine|duplex|etages?|stairs?|escalier|sous-sol|cour interieure)\b", studio_plan.folded(text)):
        return reject([issue("SCOPE", tr("Cette typologie dépasse la recherche sur un seul niveau.",
                                        "This brief exceeds the one-floor search."),
                             tr("Étudier séparément une enveloppe rectangulaire de logement.",
                                "Study a single rectangular dwelling floor separately."))])
    rows = expand(rooms)
    total = sum(r["target"] for r in rows)
    inner = (W-2*a)*(H-2*a)
    def layout_refusal(details):
        # Called outside the solver semaphore. A verified alternative only
        # returns dimensions, never a drawing, approval token or variant.
        if _suggest and 1 <= len(rows) <= 11 and total > 0:
            for width, depth in _resize_options(size, total):
                alt = dict(env, width=width, depth=depth)
                result, drawings = evaluate(text, rooms, alt, lang, balanced=balanced, _suggest=False)
                if result["feasible"] and drawings:
                    dims = f"{width:g} × {depth:g} m"
                    details[0]["adjustment"] = dict(width=width, depth=depth)
                    details[0]["suggestion"] = tr(
                        f"Une esquisse a passé les contrôles avec une enveloppe de {dims.replace('.', ',')}. "
                        "Si le terrain le permet, changer les deux dimensions dans le formulaire et relancer le contrôle.",
                        f"A {dims} footprint passed sketch checks. If the site allows, enter these dimensions and check again.")
                    break
        return reject(details)

    if 95*total > inner*100:
        return layout_refusal([issue("CAPACITY", tr(f"Il reste {inner/1e6:.2f} m² avant cloisons pour un minimum de {total*.95/1e6:.2f} m².",
                                               f"Only {inner/1e6:.2f} m² before partitions for a minimum of {total*.95/1e6:.2f} m²."),
                             tr("Augmenter l’enveloppe ou réduire le programme en réservant les cloisons.",
                                "Enlarge the footprint or reduce areas allowing for partitions."))])
    counts = Counter(r["role"] for r in rows)
    kitchen = next((r for r in rows if r["role"] == "kitchen"), None)
    if kitchen and any(r["subject"] == "kitchen" and r["kind"] == "separate" for r in rules):
        kitchen["closed"] = True
    if kitchen and kitchen.get("closed") and any(r["subject"] == "kitchen" and r["kind"] == "open_to"
                                                and r["mandatory"] for r in rules):
        return reject([issue("KITCHEN_CONFLICT",
                             tr("La cuisine est demandée ouverte et fermée.", "Both an open and a closed kitchen are required."),
                             tr("Choisir une seule liaison au séjour.", "Choose a single kitchen connection."))])
    supported = (1 <= counts["bedroom"] <= 4 and counts["wc"] <= 1
                 and 1 <= counts["bath"] <= 2 and counts["office"] <= 1 and
                 all(counts[r] == 1 for r in ("entry", "living", "corridor", "kitchen"))
                 and not counts["other"])
    if (not supported and not studio_plan.eligible(rooms, env)) or any(
            re.search(r"\b(?:fermee|closed|separee|enclosed|separate)\b", studio_plan.folded(r["name"]))
            for r in rows if r["role"] not in (("wc", "kitchen") if supported else ("wc",))):
        names = [r["name"] for r in rows if r["role"] == "other"]
        expected = {"entry":("entrée",1,1), "living":("séjour",1,1), "kitchen":("cuisine",1,1),
                    "corridor":("dégagement",1,1), "bath":("salle d’eau",1,2), "bedroom":("chambre",1,4),
                    "office":("bureau",0,1), "wc":("WC",0,1)}
        details = [f"{tr(fr, k)} ({counts[k]})" for k,(fr,low,high) in expected.items()
                   if not low <= counts[k] <= high]
        reason = ", ".join(names+details) or tr("séparation non gérée", "unsupported separation")
        return reject([issue("TYPOLOGY", tr(f"Composition à revoir pour {reason}.", f"Check the programme for {reason}."),
                             tr("Prévoir une entrée, un séjour, une cuisine, un dégagement, 1 à 4 chambres, "
                                "1 ou 2 salles d’eau, au plus un bureau et un WC séparé.",
                                "Use one entrance, living room, kitchen and corridor, one to four bedrooms, "
                                "one or two bathrooms and at most one office and one WC."), reason)])
    unknown = [r for r in rules if r["kind"] == "review" and r["mandatory"]]
    if unknown:
        return reject([issue(r["id"], tr("Consigne non reconnue dans cette formulation.", "Unrecognised instruction."),
                             tr("Séparer les exigences et indiquer une pièce et une relation par ligne, par exemple « Séjour au sud ».",
                                "Separate the requirements, one room and one relation per line, for example ‘Living room facing south’."),
                             r["source"]) for r in unknown])
    orientations = [r for r in rules if r["kind"] == "orientation"
                    and r["subject"] in ("entry", "living", "large_window")]
    required = [r for r in orientations if r["mandatory"]]
    south = any((r["subject"], r["direction"]) in {
        ("entry", "south"), ("living", "north"), ("large_window", "north")} for r in required or orientations)
    lateral = next((r["direction"] for r in required or orientations if r["subject"] == "entry"
                    and r["direction"] in ("east","west")), None)
    if kitchen and any(r["kind"] == "open_to" and "kitchen" in (r["subject"], r["target"]) for r in rules):
        kitchen["open_kitchen"] = True
    # Only the rectangular apartment solver uses this accounting identity.
    # A route through the living room cannot repair a proven area surplus.
    proof = two_band_excess(rows, size, lateral=bool(lateral)) if supported else None
    if proof:
        enclosed = None
        if not kitchen.get("closed") and not kitchen.get("open_kitchen") and not (
                re.search(r"\b(?:ouverte|open)\b", studio_plan.folded(kitchen["name"]))
                or any(r["kind"] == "open_to" and "kitchen" in (r["subject"], r["target"]) for r in rules)):
            enclosed = two_band_excess(
                [dict(r, closed=True) if r is kitchen else r for r in rows], size, lateral=bool(lateral))
        reason, advice = proof.explain(lang, closed_bound=enclosed)
        error = issue("PARTITION_EXCESS", reason, advice)
        error["balance_mm2"] = dict(
            inside=proof.inside, requested=proof.requested, usable_max=proof.usable_max,
            required=proof.required, partition_max=proof.partition_max,
            closed_max=enclosed.partition_max if enclosed else None,
            unassigned_min=min(proof.excess, enclosed.excess) if enclosed else proof.excess)
        if _suggest:
            error["trials"] = list(trial_changes(rows, size, proof, lateral=bool(lateral)))

    def proposals():
        # The proof is specific to the two-band model. The transverse hall
        # has an independent area equation and direct access in every case.
        if proof:
            if not lateral:
                from service_gallery import candidates
                for alternative in candidates(rows, env, size, MAX_TRIALS):
                    yield reflect(alternative, south=south)
            return
        yield from _oriented(rows, rooms, env, size, south, lang, balanced, lateral, allow_living)

    capacity = next((r["seats"] for r in rules if r["kind"] == "dining"), None)
    failed, seen = [], set()
    default = issue("LAYOUT", tr("Aucune distribution vérifiée dans les familles explorées.",
                                  "No verified layout within the explored families."),
                    tr("Vérifier les dimensions, la forme du dégagement et les surfaces des pièces.",
                       "Review dimensions, corridor shape and room areas."))
    with _WORKERS, spatial_work() as work:
        try:
            for plan in islice(proposals(), MAX_TRIALS):
                signature = digest([(c["number"], c["polygon"]) for c in plan["cells"]])
                if signature in seen:
                    break
                seen.add(signature)
                report["attempts"] += 1
                plan.update(kind="architecture", version="2.8", engine_version="2.9")
                result = coordinator.assemble(plan, rules, lang, capacity, apartment=supported,
                                              via_living=allow_living and not proof, budget=repair_budget, observer=observer)
                if result.plan is None:
                    failed.append(result.issues)
                    rejected.append(result.analysis)
                    continue
                plan, checks = result.plan, result.checks
                # Keep comfort advice out of the legacy score and report it in
                # the coordinated analysis, separately from brief preferences.
                errors = [e for e in result.issues if e["id"] in {r["id"] for r in rules}
                          or e["id"] == "SHOWER_WINDOW"]
                if allow_living and not proof:
                    if not supported or private_route(plan):
                        continue
                    plan["via_living"] = True
                    errors.append(issue("VIA_LIVING",
                                        tr("Exception acceptée. Accès au dégagement par le séjour.",
                                           "Accepted exception. Hall accessed through the living room."),
                                        tr("À conserver uniquement avec votre accord.", "Retain only with your consent."),
                                        warning=True))
                score, reasons = _rank(plan, tr)
                plan.update(issues=errors, requirements=checks, score=score, reasons=reasons, id=signature[:16])
                plans.append(plan)
                if not balanced and len(plans) == 3:
                    break
        except ValueError as exc:
            if not supported:
                default["message"] = str(exc)
    report["corrections"] = min(len(failed), max(0, report["attempts"]-1))
    if not plans:
        if any(r["budget_exhausted"] for r in rejected):
            return reject([issue("BUDGET", tr("Limite de calcul atteinte.", "Work budget exhausted."),
                                 tr("Relancer la recherche.", "Run the search again."))])
        if proof and not failed:
            error["suggestion"] += tr(" Aucune variante à dégagement transversal vérifiée.",
                                      " No verified transverse-hall option.")
            return reject([error])
        if supported and not failed and work["interrupted"] and not work["solved"]:
            refusal = reject([issue("BUDGET",
                tr("Recherche spatiale interrompue. Faisabilité indéterminée.",
                   "Spatial search interrupted. Feasibility unknown."),
                tr("Revoir le budget de recherche.", "Review the search budget."))])
            report["coordination"].update(solver=work, budget_exhausted=True)
            return refusal
        if not failed and supported:
            default["message"],default["suggestion"] = rejection(rows,size,lang)
            if lateral:
                default["message"] += tr(" Aucun accès latéral vérifié.", " No verified side entrance.")
        if (supported and not proof and not allow_living and _suggest
                and (not failed or any(any(i["id"] == "PRIVATE_ROUTE" for i in e) for e in failed))
                and living_possible(rows, size)):
            # A dimensional lead is not a drawing. Never materialise an indirect
            # layout, even for a resize hint, until the caller explicitly agrees.
            report["requires_living_consent"] = True
            return reject([issue("LIVING_CONSENT",
                tr("Aucune liaison directe entrée–dégagement vérifiée dans les dispositions explorées.",
                   "No direct entrance-to-hall route verified within the explored layouts."),
                tr("Modifier l’enveloppe ou autoriser un essai par le séjour. La cuisine reste exclue.",
                   "Change the footprint or allow a trial through the living room. The kitchen remains excluded."))])
        if failed:
            return reject(min(failed, key=len))
        return layout_refusal([default])
    plans, report["coordination"] = coordinator.selection(plans, balanced, supported, rejected, lang)
    if proof:
        report["coordination"].update(distribution="service_gallery", two_band_bound=error["balance_mm2"])
    report["coordination"]["solver"] = work
    report["auto_corrections"] = report["coordination"]["auto_corrections"]
    report.update(feasible=True, requirements=plans[0]["requirements"],
                  via_living=allow_living and not proof, token=digest([text, lang, rows, env, balanced, allow_living, plans]))
    for p in plans:
        summary = {k: p[k] for k in ("id", "score", "area", "issues", "reasons", "requirements", "metrics", "coordination", "comfort_study")}
        summary["cells"] = [{k: c[k] for k in ("number", "group", "name", "area", "requested")} for c in p["cells"]]
        report["variants"].append(summary)
    if supported:
        plan_circulation.describe(plans, report["variants"], tr)
    plan_diversity.describe(plans, report["variants"], tr)
    return report, plans
