"""Compare occupied storeys of a single house, with traceable physical criteria."""
from collections import deque
from shapely import Polygon, union_all
from plan_circulation import walkable


def _guest_path(plan):
    # Access by room identity. A second door to the same room may be obstructed.
    reachable = walkable(plan, by_opening=True)
    rooms = {c["number"]:c for c in plan["cells"]}
    edges = {n:set() for n in rooms}
    start = set()
    for i,o in enumerate(plan["openings"],1):
        a,b = o["a"],o["b"]
        if not b and o["kind"]=="door" and o["box"][1]==0 and o["clear"]>=800 and rooms[a]["role"]=="entry":
            start.add(a)
        if i in reachable:
            edges[a].add(b)
            edges[b].add(a)
    queue = deque((n,) for n in sorted(start))
    seen = set()
    while queue:
        path = queue.popleft()
        n = path[-1]
        if n in seen:
            continue
        seen.add(n)
        if rooms[n]["role"]=="living":
            return [rooms[k]["name"] for k in path]
        if rooms[n]["role"] in ("entry","corridor"):
            queue.extend(path+(k,) for k in sorted(edges[n]-seen))
    return []


def evaluate(choice, stack):
    profile = choice["residential"]
    climate = choice["climate"]
    diag = climate["diagnostics"]
    air = diag["summary"]
    storeys, wet, signatures = [], [], []
    family = []
    for plan in stack:
        label = plan["label"]
        roles = [(c["role"],Polygon(c["polygon"])) for c in plan["cells"]]
        rooms = [r for r in diag["rooms"] if r["level"]==label and r["main"]]
        # Aggregate mirrored uses. Exclude names and slight changes to sizes.
        signatures.append(tuple(sorted((r["role"],tuple(sorted(b["side"] for b in r["bays"]))) for r in rooms)))
        if any(role=="family" for role,_ in roles):
            family.append(label)
        wet.append(union_all([shape for role,shape in roles if role in ("wc","bath","bathroom","laundry")]))
        storeys.append(dict(label=label, bedrooms=sum(r=="bedroom" for r,_ in roles),
                             family=label in family, direct=sum(bool(r["bays"]) for r in rooms),
                             rooms=len(rooms), via_door=sum((r["path"] or {}).get("kind")=="door" for r in rooms),
                             dual=sum((r["path"] or {}).get("kind") in ("direct","open") for r in rooms),
                             hall_m2=round(sum(s.area for r,s in roles if r=="corridor")/1e6,3)))
    common = wet[0]
    for shape in wet[1:]:
        common = common.intersection(shape)
    ground = stack[0]["cells"]
    living = sum(Polygon(c["polygon"]).area for c in ground if c["role"] in ("kitchen","living"))
    return dict(guest_path=_guest_path(stack[0]), screened=profile["entrance_screened"],
                kitchen=profile["kitchen"], reception=profile["reception"],
                family_levels=family, street_orientation=climate.get("frontage"),
                living_kitchen_m2=round(living/1e6,3), common_wet_m2=round(common.area/1e6,3),
                wet_blind=air["wet_blind"], direct=air["direct_window"], main=air["rooms"],
                dual=air["dual_open"]+air["dual_direct"], via_door=air["dual_door"],
                levels=storeys), tuple(signatures[1:-1])


def attach(choices, stacks):
    # Only assign relative advantages when comparing the same residential brief.
    if not choices or not all(c.get("residential") and c.get("climate") and
                              c.get("coordination",{}).get("kind")=="l" for c in choices):
        return
    rows, patterns = zip(*(evaluate(c,s) for c,s in zip(choices,stacks,strict=True)))
    for c,row,stack in zip(choices,rows,stacks,strict=True):
        row["upper_patterns"] = len(set(patterns))
        row["advantages"] = []
        criteria = dict(living_kitchen_m2=0.1, common_wet_m2=0.1, dual=1, direct=1)
        for criterion,delta in criteria.items():
            values = [r[criterion] for r in rows]
            if row[criterion] == max(values) and max(values)-min(values) >= delta:
                row["advantages"].append(criterion)
        if row["guest_path"] and not all(r["guest_path"] for r in rows):
            row["advantages"].append("guest")
        if row["screened"] and not all(r["screened"] for r in rows):
            row["advantages"].append("screened")
        c["household"]=row
        stack[0]["household"]=row
