"""Additional positive revision exercises. Never part of the 90-point score."""
from shapely import Polygon
import guide_service as api

TEXT = ("Maison marocaine R+2, terrain 10 × 12 m, cour de 3 × 4 m au fond à gauche, "
        "3 chambres, salon marocain, cuisine fermée.")
REPLIES = [dict(key=k, value=v) for k,v in (
    ('street','10'), ('use','home'), ('privacy','no'), ('section','yes'))]
# Exercise different starting points, positive / negative deltas, multiple locks,
# two languages and decimal punctuation. Never select a different initial plan.
EDITS = (
    (0,4,"Agrandis le salon marocain de 4 m², déplace l'escalier vers le fond, garde la cour à gauche et conserve les trois chambres."),
    (1,4,"Augmente le salon de 4 m² et garde l’escalier"),
    (2,4,"Agrandis le salon de 4 m² et conserve la cour au fond à gauche"),
    (1,-1,"Réduis le salon de 1 m² et conserve les chambres"),
    (2,2,"Garde les chambres, augmente le salon marocain de 2 m²"),
    (0,-2,"Garde le nombre de chambres et réduis le salon de 2 m²"),
    (0,1.25,"Conserve l'escalier et agrandis le salon de 1,25 m²"),
    (1,.5,"Garde la cour à gauche et agrandis le salon de 0,5 m²"),
    (2,-.7,"Diminue le séjour de 0,7 m² et verrouille les chambres"),
    (0,2.25,"Je veux agrandir le salon de 2,25 m² et garder la cour"),
    (1,3,"Garde la cour, garde l'escalier et augmente le salon de 3 m²"),
    (2,-1.3,"Réduis le salon de 1,3 m² et garde la position de l'escalier"),
    (2,1.5,"Increase the living room by 1.5 m² and keep the stairs"),
    (0,1.2,"Garde les 3 chambres et agrandis le salon de 1,2 m²"),
    (1,1.8,"Augmente le salon de 1,8 m2 et verrouille la cour"),
    (2,-2,"Réduire le salon de 2 m² et conserver trois chambres"),
    (1,2.7,"Garde la cour, conserve les chambres et augmente le salon de 2,7 m²"),
    (0,-1.5,"Verrouille l'escalier et diminue le séjour de 1,5 m²"),
    (1,1,"Garde trois chambres et agrandis le salon de 1 m²"),
    (2,3,"Augmente le salon de 3 m² et garde la cour et conserve l’escalier"),
)


def facts(stack):
    cells = [c for p in stack for c in p["cells"]]
    salon, = [c for c in cells if c["role"]=="living"]
    return (Polygon(salon["polygon"]).area/1e6,
            [p["level"]["stairs"]["box"] for p in stack],
            [p["court_mm"] for p in stack],
            sum(c["role"]=="bedroom" for c in cells))


def trial(balanced, index, delta, instruction, stacks):
    before = facts(stacks[index])
    args = dict(text=TEXT, answers=REPLIES, balanced=balanced, change=instruction)
    if "index" in api.Revision.model_fields:
        args["index"] = index
    revision = api.revise(api.Revision(**args),'synthetic',{})
    q = revision["report"]
    if q["ready"] or q.get("token") or (q["question"] or {}).get("key") != "section":
        raise AssertionError("approval")
    adjustments = revision["adjustments"]
    if not any(k.startswith("lock_") for k in adjustments):
        raise AssertionError("lock")
    review = api.Review(text=TEXT,answers=revision["answers"] + [REPLIES[-1]],
                        balanced=balanced,adjustments=adjustments)
    report,plans = api.evaluate(review,'synthetic',{})
    if not report.get("token") or len(plans)!=3:
        raise AssertionError("variants")
    for stack in plans:
        actual = facts(stack)
        if abs(actual[0]-before[0]-delta) > .01 or before[1:]!=actual[1:]:
            raise AssertionError("measured change")
    return review, report, plans


def edits():
    for b in (False,True):
        _,stacks = api.evaluate(api.Review(text=TEXT, answers=REPLIES, balanced=b),'synthetic',{})
        for i,case in enumerate(EDITS,1):
            row = dict(case=f"E{i:02}",mode="balanced" if b else "standard",passed=0)
            try:
                trial(b,*case,stacks)
                row.update(passed=1)
            except Exception as exc:
                row.update(error=type(exc).__name__)
            yield row


if __name__=="__main__":
    import json
    for row in edits():
        print(json.dumps(row),flush=True)
