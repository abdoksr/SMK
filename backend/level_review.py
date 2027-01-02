"""Review, select and export an entirely server-built stack. No drawing storage."""
from threading import BoundedSemaphore

from fastapi import HTTPException

from architecture_engine import digest

_GATE = BoundedSemaphore(1)


def review(scope, text, lang, *, token=None, confirmed=False, compact=False, optimize=False, studio=False, moves=(), site=None, hinges=None):
    from levels import generate
    if not _GATE.acquire(timeout=12):
        raise HTTPException(503, "Calcul occupé." if lang == "fr" else "Solver busy.")
    try:
        if hinges and not studio:
            raise ValueError("Hinges require Studio")
        if studio:
            if compact or optimize:
                raise ValueError("Select exactly one layout")
            import studio86
            result = studio86.generate(text, lang, moves=moves, hinges=hinges)
        elif optimize or moves:
            import level_edits
            result = level_edits.generate(text, lang, compact=compact, optimize=optimize, moves=moves)
        else:
            result = generate(text, lang, compact=compact)
    finally:
        _GATE.release()
    floors = result.get("floors", [])
    if result["feasible"]:
        validate_stack(floors)
        from site_review import assess, services
        errors, notes = assess(floors, site or {}, lang)
        result["checks"].extend(notes)
        if errors:
            result.update(feasible=False, floors=[], issues=errors)
        else:
            unserved = services(floors)["unresolved"]
            if unserved:
                result["checks"].append(
                    f"Extraction à résoudre pour {unserved} pièce(s). Étude technique en attente." if lang=="fr"
                    else f"Exhaust path unresolved in {unserved} room(s). Technical study pending.")
    fields = ["levels-2.12", scope, text, lang, compact, floors]
    if studio:
        fields.append("studio-95")
        if hinges:
            fields.append(["hinges-100",sorted(hinges.items())])
    if site:
        fields.extend(["site-47", site])
    if optimize or moves:
        fields.extend(["adjustments-30", optimize, moves])
    key = digest(fields) if result["feasible"] else None
    if token is not None:
        if not confirmed:
            raise HTTPException(422, "Confirmez les niveaux." if lang == "fr" else "Confirm floor layouts.")
        if not key or key != token:
            raise HTTPException(409, "Relancez la vérification." if lang == "fr" else "Review the brief again.")
        return dict(result, token=key)
    # Never leak a partial layout or a second route to drawing before consent.
    summaries = []
    for plan in floors if key else []:
        level = plan["level"]
        summaries.append(dict(label=level["label"], elevation_mm=level["elevation_mm"],
                              area=plan["area"], usable_area=plan["usable_area"],
                              cells=[{k: c[k] for k in ("name", "number", "requested", "area", "automatic") if k in c}
                                     for c in plan["cells"]]))
    return dict(feasible=bool(key), issues=result["issues"], checks=result.get("checks", []), token=key,
                floors=summaries)


def validate_stack(floors):
    from levels import aligned
    from audit_openings import require
    if not aligned(floors):
        raise ValueError("Inconsistent landings or drawing")
    require(floors)
    if any(p["level"].get("studio")==95 for p in floors):
        if not all(p["level"].get("studio")==95 for p in floors):
            raise ValueError("Mixed Studio versions")
        from studio96 import require as check_dimensions
        check_dimensions(floors)

def compare_modes(text, lang):
    """Numbers only, approval and all drawing routes still go through review()."""
    from level_edits import options
    if not _GATE.acquire(timeout=12):
        raise HTTPException(503, "Calcul occupé." if lang == "fr" else "Solver busy.")
    try:
        import studio86
        from level_edits import metrics
        return dict(options(text, lang), studio=metrics(studio86.generate(text, lang)["floors"]))
    finally:
        _GATE.release()
