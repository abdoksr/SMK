"""Opt-in agency profile for rectangular R+1 / R+2 studies.

Start with the unmodified programme. Try common wall moves, then a different
stair run only if necessary. A graphical preference never waives geometry,
whole-stack checks or the original area budget. All units in the model are mm.
"""
from copy import deepcopy
from shapely import Polygon
from shapely.errors import GEOSException

import audit_openings
import level_edits as e
import levels
import site_review
from levels_brief import Invalid

TARGET = 1200
REJECT = (ValueError, ArithmeticError, GEOSException)


def _check(fs, rules, lang, changed):
    e._validate(fs, rules, lang, changed)
    if not levels.aligned(fs) or site_review.furniture(fs)["swing_conflicts"]:
        raise ValueError("Invalid coordinated layout")
    audit_openings.require(fs)


def _hall(base, text, rules, lang):
    """Keep surplus clearance. Approach the target from below if constrained."""
    actual = base[0]["level"]["landing_depth_mm"]
    if actual >= TARGET:
        return base
    best, width = base, actual
    lo, hi = e._hall_limits(base)
    spare = -lo if e._hall_edge(base[0])[1] == 1 else hi
    amount = min(TARGET-actual, (spare//10)*10)
    if amount > 0:
        trial = deepcopy(base)
        try:
            for p in trial:
                e._shift_hall(p, -e._hall_edge(p)[1]*amount)
            _check(trial, rules, lang, range(len(trial)))
            best, width = trial, actual+amount
        except REJECT:
            pass
    if width < TARGET:
        alternate = levels.generate(text, lang, prefer_hall=True)["floors"]
        if alternate and alternate[0]["level"]["landing_depth_mm"] > width:
            try:
                for p in alternate:
                    e._guide_doors(p)
                _check(alternate, rules, lang, range(len(alternate)))
                best = alternate
            except REJECT:
                pass
    return best


def _privacy(fs, rules, lang):
    """Try reducing face-to-face clear widths, preserving the approved openings."""
    current = list(fs)
    for i, original in enumerate(fs):
        p = deepcopy(original)
        cells = e._rooms(p)
        doors = e._doors(p)
        for op in doors:
            oc = cells[op["a"]]
            if oc["role"] in ("entry","wc","bath"):
                continue
            before = [e._opposed(op, other) for other in doors]
            if not any(before):
                continue
            lo,hi = e._opening_limits(p, op, Polygon(oc["polygon"]))
            choices = []
            for shift in range(-600,601,10):
                if not lo<=shift<=hi:
                    continue
                after = [e._opposed(op,o,shift) for o in doors]
                if sum(after)<sum(before) and all(a<=b for a,b in zip(after,before)):
                    choices.append((sum(after),abs(shift),shift))
            if choices:
                e._reframe(p,op,0,min(choices)[2])
        if p==original:
            continue
        attempt = list(current)
        attempt[i] = p
        try:
            _check(attempt,rules,lang,[i])
        except REJECT:
            continue
        current = attempt
    return current


def _fit(fs, rules, lang):
    import wet88
    import fittings90
    # Prefer the combined change, then isolate a rejected room family. Keep
    # the last verified storey if neither replacement survives validation.
    plans = list(fs)
    for i, original in enumerate(fs):
        for modules in ((wet88, fittings90), (wet88,), (fittings90,)):
            trial = list(plans)
            trial[i] = deepcopy(original)
            try:
                for module in modules:
                    module.apply(trial[i])
                _check(trial, rules, lang, [i])
            except REJECT:
                continue
            plans = trial
            break
    return plans


def generate(text, lang="fr", *, moves=(), hinges=None):
    result = e.generate(text, lang, optimize=True)
    if not result["feasible"]:
        return result
    initial = result["floors"]
    prior = e.metrics(initial)
    rules = e._scope(text, lang)
    reserve = site_review.services(initial)["unresolved"]
    wider = _hall(initial, text, rules, lang)
    try:
        private = _privacy(wider, rules, lang)
    except REJECT:
        private = wider
    fs = _fit(private, rules, lang)
    if site_review.services(fs)["unresolved"] > reserve:
        # A proposed shaft is not a construction drawing. Still avoid losing
        # a previously identified route for the sake of a furniture preference.
        fs = _fit(initial, rules, lang)
        if site_review.services(fs)["unresolved"] > reserve:
            fs = deepcopy(initial)
    if moves or hinges:
        try:
            if moves:
                fs = e._direct(fs, moves, rules, lang)
            if hinges:
                import fittings90
                fs = deepcopy(fs)
                fittings90.choose_hinges(fs, hinges, lang)
                _check(fs, rules, lang, [i for i in range(len(fs)) if any(
                    tag.startswith(f"N{i}-") for tag in hinges)])
            audit_openings.require(fs)
        except e._EXCEPTIONS as exc:
            if not isinstance(exc, Invalid):
                exc = Invalid("STUDIO_MOVE","Plan","Déplacement incompatible.","Incompatible shift.",
                              "Réduire le déplacement.","Reduce the shift.")
            return dict(feasible=False, floors=[], checks=[], issues=[exc.issue(lang)], attempts=result["attempts"])
    # The marker follows saved plans through reprint and round-trip checks.
    for p in fs:
        p["level"]["studio"] = 95
        p.pop("id",None)
        p["id"] = e.digest(p)[:16]
    m = e.metrics(fs)
    w, delta = m["landing_mm"], m["rooms_m2"]-prior["rooms_m2"]
    report = assess(fs, lang)
    tr=lambda f,b: f if lang=="fr" else b
    checks = [
        tr(f"Studio SMK · dégagement de {w} mm. Surface des pièces hors dégagements {m['rooms_m2']:.2f} m² "
           f"({delta:+.2f} m² par rapport au mode équilibré).",
           f"SMK Studio · {w} mm hall. Rooms excluding halls {m['rooms_m2']:.2f} m² "
           f"({delta:+.2f} m² versus balanced mode)."),
        tr("Chambres · la cible de 90 cm désigne la baie brute. Le passage libre est indiqué séparément.",
           "Bedrooms · the 90 cm target refers to the rough opening. Clear widths are listed separately."),
        tr(f"Écart maximal de surface {m['max_error_pct']:.2f} %. {report['attention']} contrôle(s) à reprendre. "
           "Les points de revue restent à valider par l’agence.",
           f"Largest area deviation {m['max_error_pct']:.2f}%. {report['attention']} checks to revisit. "
           "Review items require studio approval."),
    ]
    checks.extend(row["title"]+" · "+row["detail"] for row in report["checks"] if row["status"]=="attention")
    if w < TARGET:
        checks.append(tr("Le couloir reste sous 1,20 m. Revoir les surfaces ou l’enveloppe avant de valider.",
                         "Hall below 1.20 m. Revisit room areas or footprint before approval."))
    if hinges:
        for tag, hand in sorted(hinges.items()):
            checks.append(tr(f"{tag} · gonds à {'gauche' if hand=='left' else 'droite'} côté poussant. Vérifier le confort.",
                             f"{tag} · {hand} hinge from push side. Check ease of use."))
    if moves:
        checks.append(tr(f"{len(moves)} déplacement(s) appliqué(s) après les préférences.",
                         f"{len(moves)} manual shift(s) applied after preferences."))
    # Drop the old optimiser summary, including its initial stair dimensions.
    st=fs[0]["level"]["stairs"]
    checks.append(tr(f"Escalier en U · {st['risers']} hauteurs, giron de {st['going_mm']} mm.",
                     f"U-stair · {st['risers']} rises, {st['going_mm']} mm going."))
    checks.extend(result["checks"][3:6])
    result.update(floors=fs,checks=checks,issues=[item for p in fs for item in p["issues"]],
                  usable_area=m["useful_m2"],studio=report)
    return result


def assess(fs, lang="fr"):
    """Read the actual geometry again, also on saved and manually shifted plans."""
    import fittings90
    import wet88
    tr=lambda f,b: f if lang=="fr" else b
    m=e.metrics(fs)
    links=audit_openings.review(fs)
    from studio96 import inspect
    rows=[]
    for p in fs:
        windows={o["a"] for o in p["openings"] if o["kind"]=="window"}
        kitchens=[c for c in p["cells"] if c["role"]=="kitchen"]
        missing=[c["number"] for c in p["cells"] if c["role"] in
                 ("living","bedroom","office") and c["number"] not in windows]
        rows.append(dict(measurements=inspect(p),label=p["level"]["label"],hall_mm=p["level"]["landing_depth_mm"],
                         wet=wet88.assess(p),no_window=missing,
                         kitchen=[dict(name=c["name"],open=any(o["kind"]=="open" and
                                  c["number"] in (o["a"],o["b"]) for o in p["openings"])) for c in kitchens],
                         **fittings90.assess(p)))
    def allitems(k):
        return [v for r in rows for v in r[k]]
    wet,doors,beds,storage=[allitems(k) for k in ("wet","doors","beds","wardrobes")]
    bedrooms=[d for d in doors if d["role"]=="bedroom"]
    warnings=sum(not d["preferred"] for d in doors)
    water=sum(not v["ok"] for v in wet)
    head=sum(not b["solid"] for b in beds)
    depth=sum(not v["preferred"] for v in storage)
    jamb=sum(d["width_mm"]!=900 for d in bedrooms)
    dims=sum(len(p["dimensions"]) for p in fs)
    errors=sum(len(row["measurements"]["faults"]) for row in rows)
    conflicts=m["swing_conflicts"]
    unresolved=site_review.services(fs)["unresolved"]
    w=m["landing_mm"]
    missing=len(allitems("no_window"))
    checks=[]
    def record(code,fr,en,value,issue=False,review=False):
        checks.append(dict(code=code,title=tr(fr,en),detail=value,
                           status="attention" if issue else "review" if review else "checked"))
    record("swing","Portes","Doors",
           tr(f"{len(doors)} portes · {conflicts} conflit(s) · {warnings} pivot(s) à revoir · {jamb} baie(s) hors cible",
              f"{len(doors)} doors · {conflicts} clashes · {warnings} hinges to review · {jamb} bedroom openings off target"),
           conflicts or jamb or warnings or len(doors)!=sum(links["doors"]))
    record("bath","Sanitaires","Fixtures",
           tr(f"{len(wet)-water}/{len(wet)} pièces dans les cibles · {unresolved} extraction(s) à résoudre",
              f"{len(wet)-water}/{len(wet)} rooms on target · {unresolved} unresolved extract paths"),water or unresolved)
    record("fit","Mobilier","Furniture",
           tr(f"{len(beds)-head}/{len(beds)} têtes de lit sur mur plein · {len(storage)-depth}/{len(storage)} rangements à 55 ou 60 cm",
              f"{len(beds)-head}/{len(beds)} beds against a solid wall · {len(storage)-depth}/{len(storage)} wardrobes at 55 or 60 cm"),head or depth)
    record("areas","Espaces perdus","Space efficiency",
           tr(f"Dégagements {m['corridor_pct']} % · arbitrer avec les surfaces des pièces",
              f"Halls {m['corridor_pct']}% · review against room areas"),review=True)
    record("hall","Circulation","Circulation",
           tr(f"{w} mm · accès reliés {links['reachable']}/{links['spaces']}",
              f"{w} mm · connected spaces {links['reachable']}/{links['spaces']}"),w<TARGET or not links["ok"])
    record("privacy","Intimité","Privacy",
           tr(f"Vis-à-vis cumulé des portes {m['opposed_mm']} mm · vérifier les vues",
              f"Opposing door overlap {m['opposed_mm']} mm · review sight lines"),m["opposed_mm"]>0,True)
    record("light","Lumière","Daylight",
           tr(f"{missing} séjour(s), chambre(s) ou bureau(x) sans fenêtre · vérifier la lumière sur site",
              f"{missing} living, sleeping or office rooms without a window · check on site"),missing>0,True)
    record("style","Dessin","Presentation",tr("Relire les plans cotés et meublés à l’échelle",
           "Check dimensions and furnished sheets at scale"),review=True)
    record("dims","Cotations","Dimensions",
           tr(f"{dims} cotes · {errors} écart(s) · enveloppe, baies, pièces et escalier",
              f"{dims} dimensions · {errors} discrepancies · shell, openings, rooms and stair"),errors)
    return dict(version=95,floors=rows,checks=checks,attention=sum(v["status"]=="attention" for v in checks))
