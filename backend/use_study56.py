"""Non-contractual alternatives drawn from the generated multilevel ESQ.

Coordinates remain millimetres in the approved frame. These diagrams may not
be fed back into construction geometry or quantities.
"""
from io import BytesIO

from shapely import LineString, Polygon, box, union_all


def divider(plan):
    """Test a freestanding panel against drawn furniture and moving leaves."""
    rooms = {c['number']: c for c in plan['cells']}
    for opening in plan['openings']:
        if opening['kind'] != 'open':
            continue
        pair = {rooms[n]['role']: n for n in (opening['a'], opening['b']) if n in rooms}
        if 'living' not in pair or 'kitchen' not in pair:
            continue
        x, y, r, t = opening['box']
        if x != r:
            continue
        living = Polygon(rooms[pair['living']]['polygon'])
        kitchen = Polygon(rooms[pair['kitchen']]['polygon'])
        common = living.union(kitchen)
        # Match the dining set and accessories on the vector plate. Neither is
        # part of the stored floor, and both can project into the crossing.
        from studio_accessories import meal_area
        from studio_symbols import enrich
        drawn = enrich(meal_area(plan))
        furniture = [(o['kind'], Polygon(o['polygon'])) for o in drawn['objects']]
        top = next((p for k,p in furniture if k == 'counter' and kitchen.covers(p)), None)
        seat = next((p for k,p in furniture if k == 'sofa' and living.covers(p)), None)
        if top is None or seat is None:
            continue
        sight = LineString([seat.centroid, top.centroid])
        blocked = union_all([p for k,p in furniture] +
                            [Polygon(o['swing']) for o in plan['openings'] if o.get('swing')])
        start, side = (y,1) if top.centroid.y < (y+t)/2 else (t,-1)
        inner = x-80 if living.centroid.x < x else x+80
        for length in range(2000, 800, -100):
            end = start + length*side
            panel = box(x, start, inner, end)
            clear = box(x-450, end, x+450, end + side*1100)
            if (living.covers(panel) and common.covers(clear) and panel.crosses(sight)
                    and not blocked.intersection(panel.union(clear)).area):
                return dict(box=list(map(round,panel.bounds)), clear=list(map(round,clear.bounds)),
                            width_mm=1100, length_mm=length, gap_mm=t-y-length)
    return None


def branches(floors, entries, shafts):
    """One direct 200 mm ceiling strip to a shaft in a neighbouring bathroom.

    Only cross one 100 mm partition, within the two wet-room footprints.
    Beam and slab locations still need site verification.
    """
    proposals = []
    for (i,n), row in entries.items():
        p = floors[i]
        rooms = {c['number']: c for c in p['cells']}
        if row['strategy'] != 'unresolved' or rooms[n]['role'] != 'wc':
            continue
        wc = Polygon(rooms[n]['polygon'])
        obstacles = [Polygon(a) for a in p['geometry']['walls']]
        obstacles.extend(Polygon(o['polygon']) for o in p['objects'] if o['kind'] == 'beam')
        obstacles.append(box(*p['level']['stairs']['box']))
        for shaft in shafts:
            other = rooms[shaft['rooms'][i]]
            if other['role'] != 'bath':
                continue
            bath = Polygon(other['polygon'])
            tip = box(*shaft['box']).centroid
            forbidden = union_all(obstacles+[box(*s['box']) for s in shafts if s is not shaft])
            for start in [(round(wc.centroid.x),tip.y), (tip.x,round(wc.centroid.y))]:
                axis = LineString([start,tip])
                if not 0 < axis.length <= 2000 or not wc.covers(box(
                        start[0]-100, start[1]-100, start[0]+100, start[1]+100)):
                    continue
                strip = axis.buffer(100,cap_style='square')
                cuts = [Polygon(a) for a in p['geometry']['partitions'] if Polygon(a).intersects(strip)]
                if (len(cuts) != 1 or cuts[0].intersection(strip).area != 200*100
                        or forbidden.intersects(strip) or not union_all([wc,bath,*cuts]).covers(strip)):
                    continue
                row.update(strategy='branch',shaft=shaft['id'])
                proposals.append(dict(level=i, room=n, shaft=shaft['id'], length_mm=round(axis.length),
                                      path=[list(map(round,pt)) for pt in axis.coords]))
                break
            if row['strategy'] == 'branch':
                break
    return proposals


def pdf(floors, lang="fr", access=None, services=None):
    """A3 use study, separate from the approved drawing and quantities."""
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from architecture_files import _Vector, BOLD, REG, TITLE, _clean
    from architecture_engine import digest
    from studio_sheets import scene, opening_markers, rectangle, _line
    from studio_cartouche import TEAL, INK, SOFT, RULE
    import audit_openings
    import site_review

    tr = lambda a,b: a if lang=="fr" else b
    access = access or audit_openings.require(floors)
    services = services or site_review.services(floors)
    buf = BytesIO()
    out = _Vector(buf)
    out.page.setTitle("SMK / "+tr("Étude des usages","Use study"))
    clay, sand, ivory = "#98462F", "#F5F2EB", "#FFFEFA"
    revision = digest(floors)[:8].upper()

    def tx(x,y,s,size=10,font=REG,ink=INK,align="left",limit=None):
        s=_clean(s)
        if limit and stringWidth(s,font,size)>limit*mm:
            while s and stringWidth(s+"…",font,size)>limit*mm:
                s=s[:-1]
            s+="…"
        out.label(x,y,s,size,font,ink,align,False)

    def rule(y,x=14,r=406):
        out.path([(x,y),(r,y)],RULE,.22)

    for i,p in enumerate(floors):
        links=[row for row in services["branches"] if row["level"]==i]
        study=services["divider"] if i==0 else None
        keep=[box(*s["box"]) for s in services["shafts"]]
        keep.extend(LineString(link["path"]).buffer(45) for link in links)
        if study:
            keep.extend([box(*study["clear"]),box(*study["box"])])
        d = scene(p,lang,"presentation",label_exclusions=keep)
        k = next(v for v in (50,75,100,125,150,200,250,500) if d.w/v<=222 and d.h/v<=190)
        ox,oy = 129-d.w/(2*k),149-d.h/(2*k)
        level = p["level"]
        tx(14,279,"SMK   /   STUDIO MADAJI KHAOULA",9.2,BOLD,TEAL)
        tx(14,265,tr("Usages et ouvertures","Use and openings")+"   /   "+level["label"],23,TITLE)
        tx(406,279,f"U   /   {i+1:02d}    ·    A3    ·    1/{k}    ·    {revision}",10,BOLD,INK,"right")
        tx(406,265,tr("Étude en esquisse   /   Hors exécution","Sketch study   /   Not for construction"),10,BOLD,TEAL,"right")
        rule(255)

        def xy(at):
            return ox+at[0]/k, oy+at[1]/k

        def patch(bounds,ink,dash=False):
            x,y,r,t=bounds
            corners=rectangle(*xy((x,y)),(r-x)/k,(t-y)/k)
            _line(out,corners+corners[:1],ink,.44,None if dash else ink,dash)

        for pts,_,ink,wt,fill,dashed in d.paths:
            _line(out,[xy(pt) for pt in pts],ink,wt,fill,dashed)
        if study:
            patch(study["box"],clay)
            patch(study["clear"],TEAL,True)
        for link in links:
            _line(out,[xy(at) for at in link["path"]],clay,.68,None,True)
        for shaft in services["shafts"]:
            patch(shaft["box"],clay)
        for vertical,items in ((False,d.texts),(True,d.vertical)):
            for at,s,sz,ink,bold in items:
                out.label(*xy(at),s,sz*d.scale/k,BOLD if bold else REG,ink,"center",vertical)
        opening_markers(d,out,ox,oy,k)
        # Both dimensions and tag names come from the same access records as IFC.
        rows=sorted((r for r in access["openings"] if r["level"]==i),key=lambda r:r["kind"])
        names={c["number"]:c["name"] for c in p["cells"]}
        tx(254,245,tr("Carnet des baies","Opening schedule"),16,TITLE)
        tx(406,245,"IFC   /   mm",9,BOLD,TEAL,"right")
        out.path(rectangle(254,228,152,10),None,0,INK)
        for x,s,align in [(257,"ID","left"),(280,tr("PIÈCE","ROOM"),"left"),(348,tr("BAIE","SPAN"),"right"),
                          (366,tr("LIBRE","CLEAR"),"right"),(383,tr("ALL.","SILL"),"right"),(403,tr("SENS","HAND"),"right")]:
            tx(x,233,s,8.5,BOLD,ivory,align)
        step=min(12,132/max(1,len(rows)))
        for j,row in enumerate(rows):
            y=228-step*(j+.5)
            if j%2==0:
                out.path(rectangle(254,y-step/2,152,step),None,0,sand)
            door=row["kind"]=="door"
            x0,y0,x1,y1=row['box']
            tx(257,y,row["tag"],9.3,BOLD,clay if door else TEAL)
            tx(280,y,names.get(row["a"],""),9.2,limit=51)
            hand={"SINGLE_SWING_LEFT":tr("Gauche","Left"),"SINGLE_SWING_RIGHT":tr("Droite","Right"),
                  "DOUBLE_DOOR_FOLDING":tr("Pliante","Folding")}.get(row["operation"],"—")
            for x,s in [(348,max(x1-x0,y1-y0)),(366,row["clear_mm"] if door else "—"),
                        (383,"—" if door else row["z_mm"]-level["elevation_mm"]),(403,hand)]:
                tx(x,y,s,9.3,REG,INK,"right")
        base=228-step*len(rows)
        rule(base,254)
        tx(254,base-7,tr("Baie brute   ·   passage de porte   ·   allège   ·   sens IFC",
                         "Rough opening   ·   door clearance   ·   sill   ·   IFC swing"),9.2,REG,SOFT)
        tx(254,71,tr("Pièces humides","Wet rooms"),15,TITLE)
        rule(65,254)
        wet=[v for v in services["rooms"] if v["level"]==i]
        for j,row in enumerate(wet):
            yy=58-9*j
            link=next((v for v in links if v["room"]==row["room"]),None)
            desc=tr("Sans solution","Unresolved")
            if link:
                desc=tr("Branche vers ","Branch to ")+link["shaft"]+"   ·   "+str(link["length_mm"])+" mm"
            elif row["strategy"]=="extract":
                desc=tr("Gaine proposée ","Proposed shaft ")+row["shaft"]
            elif row["window"]:
                desc=tr("Baie à vérifier","Check window")
            tx(254,yy,f'{row["room"]:02d}   '+row["name"],10,BOLD,limit=74)
            tx(406,yy,desc,10,BOLD,clay,"right")
        if study:
            tx(14,38,tr("Option cuisine semi-ouverte","Semi-open kitchen option"),13,BOLD,clay)
            tx(14,29,tr("Écran côté séjour","Living room screen")+f'   {study["length_mm"]} mm   ·   '+
               tr("Ouverture restante","Remaining span")+f'   {study["gap_mm"]} mm   ·   '+
               tr("Zone dégagée en pointillés","Dashed clear area")+"   900 × 1 100 mm",10)
        else:
            tx(14,38,tr("Lecture du plan","Plan key"),13,BOLD,TEAL)
            tx(14,29,tr("P   Porte     /     F   Fenêtre     /     Carré terre cuite   Gaine proposée     /     Pointillé   Branche en plafond",
                        "P   Door     /     F   Window     /     Clay square   Proposed shaft     /     Dashed line   Ceiling branch"),10)
        rule(21)
        tx(14,13,tr("Écran et ventilation hors IFC et métrés. Contrôler les passages, les poutres, les percements, les débits et le rejet en toiture.",
                    "Screen and ducts excluded from IFC and quantities. Check passages, beams, penetrations, flow and roof outlet."),9.4,REG,SOFT)
        for j in range(2):
            out.path(rectangle(406-(2-j)*1000/k,12,1000/k,2),INK,.24,INK if j==0 else None)
        tx(406-2000/k-4,13,"2 m",9,BOLD,INK,"right")
        out.page.showPage()
    out.page.save()
    return buf.getvalue()
