"""Per-room vertical budget. All values in model mm, no municipal defaults."""
from shapely import Polygon, box

from corner_stair import HEADROOM, SLAB

# These are the spaces to which the optional residential target applies.
HABITABLE = {"bedroom", "living", "kitchen", "family", "salon", "reception",
             "office", "master", "private", "dining", "study", "guest", "lounge", "living_room"}


def calculate(stack, settings):
    first = stack[0]["level"]["stairs"]
    quarter = first.get("kind") == "l"
    slab = settings.get("slab_mm") or (SLAB if quarter else 200)
    finish = settings.get("finish_mm") or 0
    target = settings.get("min_clear_mm")
    rows = []
    for floor, plan in enumerate(stack):
        beams = [(box(b["x"], b["y"], b["right"], b["top"]), b["drop"])
                 for b in plan["level"].get("beams", [])]
        for c in plan["cells"]:
            role = c["role"]
            if role in ("stairs", "terrace", "court", "void", "balcony", "patio"):
                continue
            room = Polygon(c["polygon"])
            depth = max([slab]+[drop for shape, drop in beams if shape.intersection(room).area > 0])
            free = plan["height_mm"] - depth - finish
            required = target if role in HABITABLE else None
            if quarter and c["number"] == plan["level"].get("landing_cell"):
                required = HEADROOM
            rows.append(dict(floor=floor, room=c["name"], number=c["number"], role=role,
                             level=plan["label"], depth_mm=depth, free_mm=free,
                             target_mm=required, short_mm=max(0, (required or 0)-free)))
    rooms = [r for r in rows if r["role"] in HABITABLE]
    worst = min(rooms, key=lambda r:r["free_mm"], default=None)
    stair = stack[0].get("stair_review") if quarter else None
    passage = stair["clearance_mm"] - finish if stair else None
    blocked = [r for r in rows if r["short_mm"]]
    if passage is not None and passage < HEADROOM:
        blocked.append(dict(room="Escalier / Stair", level="L", free_mm=passage,
                            target_mm=HEADROOM, short_mm=HEADROOM-passage))
    return dict(slab_mm=slab, slab_assumed=settings.get("slab_mm") is None,
                finish_mm=settings.get("finish_mm"), min_clear_mm=target,
                rooms=rows, lowest=worst, stair_mm=passage, blocked=blocked,
                beams_supplied=any(p["level"].get("beams") for p in stack),
                status="blocked" if blocked else "review" if not target or not rooms else "within_target")


def explanation(study, lang):
    low = study["lowest"]
    if study["blocked"]:
        r = max(study["blocked"], key=lambda r:r["short_mm"])
        measures = f"{r['level']} · {r['room']} · {r['free_mm']} mm < {r['target_mm']} mm"
        if lang == "fr":
            return (f"{measures}. Il manque {r['short_mm']} mm. Vérifiez la retombée, les finitions "
                    "ou la répartition des hauteurs sous le plafond du dossier.")
        return (f"{measures}. Short by {r['short_mm']} mm. Check soffits, finishes "
                "or storey heights within the overall limit.")
    if not low:
        return "Hauteur habitable à examiner." if lang=="fr" else "Check room heights."
    numbers = f"{low['level']} · {low['room']} · {low['free_mm']} mm"
    if lang == "fr":
        return "Hauteur libre la plus basse des pièces de vie · "+numbers+(
            ". Objectif du projet à renseigner." if not study["min_clear_mm"] else ". Objectif du projet respecté sur le modèle.")
    return "Lowest living space · "+numbers+(
        ". Set the project target." if not study["min_clear_mm"] else ". Model meets the project target.")


def attach(result, stacks, settings, lang):
    """A contradiction suspends the entire selection. Never silently drop options."""
    for index, (choice, stack) in enumerate(zip(result["choices"], stacks, strict=True)):
        if not all(p.get("height_check") and p.get("level",{}).get("stairs") for p in stack):
            continue
        study = calculate(stack, settings)
        choice["clearance"] = study
        message = explanation(study, lang)
        choice["clearance"]["detail"] = message
        for p in stack:
            p["clearance"] = study
        if study["blocked"]:
            result["warnings"].append(f"{chr(65+index)} · "+message)
            result.update(choices=[], floors=[], alternatives=0, token=None, ready=False)
            return False
    return True
