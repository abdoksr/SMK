"""Per-generation geometry objectives. Scoped even in ASGI worker threads."""
from contextvars import ContextVar
from shapely import Polygon, box

measurement_log = ContextVar("preproduction_measurements", default=None)
target_m2 = ContextVar("living_target", default=0.0)
second_front = ContextVar("lateral_street", default="")


def edited_width(width, minimum, maximum, depth, span=None):
    goal = target_m2.get()
    if not goal:
        return width
    # Keep both dimensions exact to 1 mm. Never clip a requested salon
    # when the remaining kitchen or a minimum circulation would not fit.
    value = span - round(goal * 1_000_000 / depth)
    if not minimum <= value <= maximum:
        raise ValueError("day")
    return value


def side_window(plate):
    """Add one real opening to a bedroom on a declared public side, before validation."""
    where=second_front.get()
    if not where or plate.roof or not plate.index:
        return
    at_left = (where=='left') != plate.site.left
    wall=plate.a
    x=0 if at_left else plate.w-wall
    for n,c in plate.cells.items():
        if c['role']!='bedroom':
            continue
        room=Polygon(c['polygon'])
        inside=x+wall if at_left else x-1
        obstacles=[box(*o['box']) for o in plate.ops]
        obstacles.extend(Polygon(o['polygon']) for o in plate.objects)
        for y in range(wall+450,plate.low-1100,150):
            test=box(inside,y,inside+1,y+900)
            if room.covers(test) and all(test.distance(s)>=80 for s in obstacles):
                plate.window(n,[x,y,x+wall,y+900])
                plate.ops[-1]['side_street']=True
                return


def snapshot(stack):
    """Read dimensions from the selected drawing, never from the browser."""
    cells = [c for p in stack for c in p['cells']]
    living = [c for c in cells if c['role'] == 'living']
    stairs = stack[0]['level']['stairs']['box']
    court = next((p['court_mm'] for p in stack if p.get('court_mm')), None)
    side = ''
    if court:
        if stack[0].get("parcel",{}).get("shoulder"):
            side = 'left' if stack[0]['parcel']['left'] else 'right'
        else:
            side = 'left' if court[0] == 0 else 'right' if court[2] == round(stack[0]['width']*1000) else 'center'
    return dict(salon_m2=round(Polygon(living[0]['polygon']).area / 1e6, 4) if len(living)==1 else None,
                rooms=sum(c['role']=='bedroom' for c in cells), side=side,
                court=','.join(str(round(v)) for v in (court or [])),
                stair=','.join(str(round(v)) for v in stairs),
                rear=stairs[3] == round(stack[0]['depth']*1000)-200,
                circulation_m2=round(sum(Polygon(c['polygon']).area for c in cells
                                         if c['role'] in ('stairs','corridor')) / 1e6, 2))


def mismatch(stack, changes, t):
    facts = snapshot(stack)
    if 'salon_m2' in changes and (facts['salon_m2'] is None or
            abs(facts['salon_m2']-float(changes['salon_m2'])) > .01):
        return t("Surface du salon non obtenue, cible unique requise.",
                 "Living room area not achieved, a single target room is required.")
    if changes.get('rear') and not facts['rear']:
        return t("L’escalier ne rejoint pas le fond dans ce modèle.", "The stair cannot reach the rear in this model.")
    if any('lock_'+k in changes and changes['lock_'+k] != str(facts[k]) for k in ('rooms','side','stair','court')):
        return t("Modification incompatible avec un verrou. Annulez ou reformulez.",
                 "The edit conflicts with a lock. Undo or rephrase.")
    return ''


def compare(choices, stacks):
    """A transparent preference order, never a compliance rating."""
    import residential_quality17 as quality
    measures = []
    for item, stack in zip(choices, stacks):
        facts = snapshot(stack)
        profile = item['residential']
        facts.update(screened=profile['entrance_screened'], service=profile['service_door'])
        facts["quality"] = quality.assess(stack)
        item['measures'] = facts
        measures.append(facts)
    quality.recommend(measures)
    capture = measurement_log.get()
    if capture is not None:
        capture.append((measures, stacks))
