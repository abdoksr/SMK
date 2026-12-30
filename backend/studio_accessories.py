"""Optional, collision-checked furniture for guided plan sheets, in millimetres.

Only the decorated copy can acquire objects. Rectangles enclose the complete
drawn footprint, including round tops. Never move or replace existing objects.
"""
from shapely import Polygon, box, union_all

from comfort import _fronts, _reach, review
from dining import Table, dining_valid
from plan_quality import PASSAGE, EPS, audit


def _locations(symbol, kind):
    """Coordinates relative to the headboard or the upholstered back."""
    w, d = symbol.w, symbol.d

    def rect(u, v, a, b):
        return box(*symbol.to_world(u,v), *symbol.to_world(u+a,v+b))

    if kind=="bed":
        for side in (-1, 1):
            yield "nightstand", [rect(-size-45 if side<0 else w+45, 15, size, size)
                                 for size in (420, 350, 300)]
    else:
        # Keep a reach gap in front of the seat. When the dining pullback
        # precludes a central table, try the ends without moving the sofa.
        choices=[]
        for length, depth in ((990,535),(690,440),(490,490)):
            choices.append(rect((w-length)/2, d+360, length, depth))
        for length,depth in ((850,485),(660,425)):
            for u in (w-length-35,35):
                choices.append(rect(u,d+360,length,depth))
        for side in (1,-1):
            for size in (490,455):
                u=w+175 if side==1 else -size-175
                choices.append(rect(u, d-size, size, size))
        yield "coffee_table", choices


def _reserved(plan):
    """Do not install any new object in a door, window or dining clearance."""
    pieces=[]
    for o in plan["openings"]:
        if o.get("swing"):
            pieces.append(Polygon(o["swing"]))
        if o["kind"] in ("window","door"):
            x,y,r,t=o["box"]
            if r-x>t-y:
                pieces.append(box(x,y-PASSAGE,r,t+PASSAGE))
            else:
                pieces.append(box(x-PASSAGE,y,r+PASSAGE,t))
    for o in plan["objects"]:
        if o["kind"]=="dining_table":
            x,y,r,t=Polygon(o["polygon"]).bounds
            pieces.append(Table(plan.get("dining_seats",4),(x+r)/2,(y+t)/2,t-y>r-x).zone())
    return union_all(pieces)


def _clear_access(plan, rooms, solids, extras):
    route=_reach(plan, rooms, solids)
    if route.is_empty:
        return False
    swings=union_all([Polygon(o["swing"]) for o in plan["openings"] if o.get("swing")])
    blocked=swings.union(solids)
    # Even the original bed/sofa must retain an accessible 800 mm approach.
    for item in extras:
        room=rooms[item["cell"]]
        footprint=Polygon(item["polygon"])
        if not any(room.covers(front) and route.distance(front.centroid)<=EPS
                   and blocked.intersection(front).area<=EPS
                   for front in _fronts(item,footprint,room)):
            return False
    return True


def furnish(plan, symbol_for):
    if not plan.get("level") or plan.get("sheet_accessories"):
        return plan
    furniture=plan.get("objects", ())
    anchors=[o for o in furniture if o["kind"] in ("bed","sofa")]
    if not anchors:
        return plan
    rooms={c["number"]:Polygon(c["polygon"]) for c in plan["cells"]}
    clear=_reserved(plan)
    solids=union_all([Polygon(o["polygon"]) for o in furniture])
    extras=[]
    served={o["cell"] for o in furniture if o["kind"] in ("table","coffee_table")}
    for anchor in anchors:
        cell=anchor["cell"]
        kind=anchor["kind"]
        if kind=="sofa" and cell in served:
            continue
        footprint=Polygon(anchor["polygon"])
        if not footprint.equals(footprint.envelope):
            continue
        symbol=symbol_for(kind,footprint,rooms[cell])
        for label,candidates in _locations(symbol,kind):
            for shape in candidates:
                if not rooms[cell].covers(shape) or solids.intersects(shape) or clear.intersects(shape):
                    continue
                item=dict(kind=label, cell=cell, polygon=list(shape.exterior.coords)[:-1])
                occupied=solids.union(shape)
                accessories=extras+[item]
                changed={x["cell"] for x in accessories}
                targets=[obj for obj in anchors if obj["cell"] in changed]
                if not _clear_access(plan,rooms,occupied,accessories+targets):
                    continue
                trial=dict(plan,objects=[*furniture,*extras,item])
                if plan.get("furnishing") and not dining_valid(trial):
                    continue
                if any(i["severity"]=="critical" or i["id"] in ("FITTING_ACCESS","APPROACH_SWING")
                       for i in audit(trial)+review(trial)):
                    continue
                extras.append(item)
                solids=occupied
                if label=="coffee_table":
                    served.add(cell)
                break
    if not extras:
        return plan
    return dict(plan,objects=[*furniture,*extras],sheet_accessories=len(extras))


def meal_area(plan):
    """Optional furniture on a copy of a ground-floor study with an open kitchen."""
    from dining import fit
    if (plan.get("level", {}).get("index") != 0 or plan.get("dining_seats")
            or plan.get("furnishing") or not plan.get("usable_area")):
        return plan
    rooms = {c["number"]: c["role"] for c in plan["cells"]}
    living = next((key for key, role in rooms.items() if role == "living"), None)
    if not living or not any(o["kind"] == "open" and {rooms.get(o["a"]),rooms.get(o["b"])} ==
                             {"living","kitchen"} for o in plan["openings"]):
        return plan
    if any(obj["kind"].startswith("dining_") for obj in plan["objects"]):
        return plan
    for size in (6,4):
        # fit() appends outlines. Neither these marks nor the trial seats are persisted.
        trial = dict(plan, dining_seats=size, objects=list(plan["objects"]),
                     geometry=dict(plan["geometry"],fixtures=list(plan["geometry"]["fixtures"])))
        if (fit(trial, living, move_lounge=False) and dining_valid(trial)
                and not any(i["severity"]=="critical" or i["id"] in ("FITTING_ACCESS","APPROACH_SWING")
                            for i in audit(trial)+review(trial))):
            return dict(plan,objects=trial["objects"],dining_seats=size)
    return plan
