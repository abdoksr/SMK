"""SMK 2.8. Pure, offline feasibility, generation and validation pipeline.

The browser submits a programme, never geometry. The review identifier binds
consent to a canonical input and the exact audited proposals. No user text or
drawings cached between requests. The solver explores bounded discrete families;
running out of candidates is not a proof of general infeasibility.
"""
from copy import deepcopy
from collections import Counter

from plan_comparison import quality, shortlist
from decimal import Decimal
from hashlib import sha256
from itertools import islice
import json
import re
from threading import BoundedSemaphore

import architecture_brief
from plan_geometry import apartment, reflect
from plan_quality import audit
from plan_solver import expand, layouts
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
    for rule in rules:
        ok = _check(rule, plan)
        checks.append(dict(id=rule["id"], source=rule["source"], mandatory=rule["mandatory"],
                           status="applied" if ok else "review",
                           message=tr("Vérifiée sur la géométrie.", "Checked on geometry.") if ok else
                           tr("Préférence à revoir.", "Preference to review.")))
        if rule["kind"] == "style":
            checks[-1]["message"] = tr("Style à valider par l’architecte.", "Style needs architectural review.")
        if rule["kind"] == "site" and ok:
            checks[-1]["message"] = tr("Surface brute uniquement. Limites et reculs à vérifier.",
                                       "Gross area only. Check boundaries and setbacks.")
        if not ok:
            errors.append(dict(id=rule["id"], severity="critical" if rule["mandatory"] else "warning",
                               location=rule["source"], message=checks[-1]["message"] if rule["kind"] == "style" else
                               tr("Contrainte non satisfaite.", "Constraint not met."),
                               suggestion=tr("Revoir les choix esthétiques avec l’architecte.", "Review aesthetics with the architect.")
                               if rule["kind"] == "style" else
                               tr("Revoir la disposition ou l’orientation demandée.", "Review layout or orientation.")))
    return errors, checks


def _check(rule, plan):
    """Check semantics against built openings, not inferred solver intentions."""
    kind = rule["kind"]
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


def _candidates(rows, rooms, env, size, south, lang):
    if studio_plan.eligible(rooms, env):
        for mirror in (False, True):
            yield reflect(studio_plan.generate(rooms, env, lang, detailed=True), mirror, south)
        return
    for sol in layouts(rows, size):
        yield reflect(apartment(rows, env, size, sol), False, south)


def _rank(plan, tr):
    return quality(plan, tr)


def _explore(rows, rooms, env, size, south, lang, balanced):
    """Bound alternatives while preserving the old 2.8 family for API clients."""
    if not balanced:
        yield from _candidates(rows, rooms, env, size, south, lang)
        return
    if studio_plan.eligible(rooms, env):
        yield from _candidates(rows, rooms, env, size, south, lang)
        for mirror in (False, True):
            yield reflect(studio_plan.generate(rooms, env, lang, detailed=True, alternative=True), mirror, south)
    else:
        for j, plan in enumerate(_candidates(rows, rooms, env, size, south, lang)):
            yield plan
            if j in (0, 2):
                yield reflect(deepcopy(plan), True, False)


def evaluate(text, rooms, envelope, lang="fr", *, balanced=False):
    """Return the public, drawing-free assessment and internal verified models."""
    def tr(fr, en):
        return fr if lang == "fr" else en

    program = architecture_brief.interpret(text, lang)["program"]
    rules = program["requirements"]
    issues, plans = [], []
    report = dict(feasible=False, issues=issues, requirements=[], variants=[], token=None,
                  attempts=0, corrections=0, version="2.8")
    here = tr("Programme", "Brief")

    def issue(code, message, suggestion, field=here, warning=False):
        return dict(id=code, severity="warning" if warning else "critical", location=field,
                    message=message, suggestion=suggestion)

    def reject(errors):
        issues.extend(errors)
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
            extra = evaluate_extended(text, rooms, env, size, program, lang)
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
    if 95*total > inner*100:
        return reject([issue("CAPACITY", tr(f"Il reste {inner/1e6:.2f} m² avant cloisons pour un minimum de {total*.95/1e6:.2f} m².",
                                               f"Only {inner/1e6:.2f} m² before partitions for a minimum of {total*.95/1e6:.2f} m²."),
                             tr("Augmenter l’enveloppe ou réduire le programme en réservant les cloisons.",
                                "Enlarge the footprint or reduce areas allowing for partitions."))])
    counts = Counter(r["role"] for r in rows)
    supported = (1 <= counts["bedroom"] <= 4 and counts["wc"] <= 1 and
                 all(counts[r] == 1 for r in ("entry", "living", "corridor", "bath", "kitchen"))
                 and not counts["other"])
    if (not supported and not studio_plan.eligible(rooms, env)) or any(
            re.search(r"\b(?:fermee|closed|separee|enclosed|separate)\b", studio_plan.folded(r["name"]))
            for r in rows if r["role"] != "wc"):
        names = [r["name"] for r in rows if r["role"] == "other"]
        return reject([issue("TYPOLOGY", tr("Distribution non prise en charge.", "Unsupported layout."),
                             tr("Prévoir entrée, séjour, cuisine ouverte, salle d’eau et, pour 1 à 4 chambres, un dégagement.",
                                "Use entry, living, open kitchen and bathroom. Add a corridor for 1–4 bedrooms."),
                             ", ".join(names) or here)])
    unknown = [r for r in rules if r["kind"] == "review" and r["mandatory"]]
    if unknown:
        return reject([issue(r["id"], tr("Consigne non vérifiable.", "Cannot verify this instruction."),
                             tr("Préciser ou reformuler la contrainte.", "Clarify or rephrase the constraint."),
                             r["source"]) for r in unknown])
    orientations = [r for r in rules if r["kind"] == "orientation"
                    and r["subject"] in ("entry", "living", "large_window")]
    required = [r for r in orientations if r["mandatory"]]
    south = any((r["subject"], r["direction"]) in {
        ("entry", "south"), ("living", "north"), ("large_window", "north")} for r in required or orientations)
    failed, seen = [], set()
    default = issue("LAYOUT", tr("Aucune distribution vérifiée dans les familles explorées.",
                                  "No verified layout within the explored families."),
                    tr("Vérifier les dimensions, la forme du dégagement et les surfaces des pièces.",
                       "Review dimensions, corridor shape and room areas."))
    with _WORKERS:
        try:
            for plan in islice(_explore(rows, rooms, env, size, south, lang, balanced), MAX_TRIALS):
                signature = digest([(c["number"], c["polygon"]) for c in plan["cells"]])
                if signature in seen:
                    break
                seen.add(signature)
                report["attempts"] += 1
                plan.update(kind="architecture", version="2.8", engine_version="2.9")
                errors, checks = checked_requirements(plan, rules, lang)
                if any(i["severity"] == "critical" for i in errors):
                    failed.append(errors)
                    continue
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
        return reject(min(failed, key=len) if failed else [default])
    if balanced:
        plans = shortlist(plans)
    else:
        # Maintain the area-based order for 2.8 integrations.
        plans.sort(key=lambda p: (len(p["issues"]), -p["metrics"]["area"]))
    report.update(feasible=True, requirements=plans[0]["requirements"],
                  token=digest([text, lang, rows, env, plans]))
    for p in plans:
        summary = {k: p[k] for k in ("id", "score", "area", "issues", "reasons", "requirements", "metrics")}
        summary["cells"] = [{k: c[k] for k in ("number", "group", "name", "area", "requested")} for c in p["cells"]]
        report["variants"].append(summary)
    return report, plans
