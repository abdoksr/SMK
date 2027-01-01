"""Two A3 views of a verified SMK model. Coordinates in the scene are mm, Y up.

The same scene feeds PDF, SVG and the supplementary graphic layers in DXF.
Style changes never feed back into the design, measurement or choice token.
"""
from collections import defaultdict
from io import BytesIO
from math import ceil, cos, pi, sin
from xml.etree import ElementTree as ET

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely import Polygon, LineString, box, get_parts, union_all

import architecture_cad as cad
from architecture_files import _Vector, BOLD, REG, _area, _clean
import guide_files
import sheet_finish
from sheet_annotations import _fit

INK, SOFT, WINE = "#272320", "#6B635C", "#861831"
IVORY, RULE, WHITE = "#FAF7F2", "#D8CCBC", "#FFFFFF"
WALL, PART = "#253438", "#596362"
OLIVE = "#486041"
STYLES = ("presentation", "technique")


def rectangle(x,y,w,h):
    return [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]


def metres(distance,fr):
    places = 2 if abs(distance-round(distance/10)*10)<.0001 else 3
    value=f"{distance/1000:.{places}f}"
    return value.replace(".",",") if fr else value


def _chains(items,span,preferred):
    """Minimise the deepest stack, then witness distance, on opposing facades.

    Sweep starts of padded intervals. Equal active end points can share the
    cheapest history. Each span stays on one side for its entire length.
    The overall dimension gets a dedicated outer row on the less crowded side.
    """
    items.sort()
    concurrent=max((sum(lo<=x<hi for lo,hi,*_ in items) for x,*_ in items),default=0)
    bound=(concurrent+2)//2
    choices=[]
    for outer in (preferred,1-preferred):
        cap=[bound,bound]
        cap[outer]-=1
        states={((),()):(0,())}
        for a,b,i,ref in items:
            next_states={}
            for active,(cost,sides) in states.items():
                free=[tuple(t for t in row if t>a) for row in active]
                for side in (0,1):
                    if len(free[side])>=cap[side]:
                        continue
                    ends=list(free)
                    ends[side]=tuple(sorted((*free[side],b)))
                    key=tuple(ends)
                    path=(cost+abs(side*span-ref),sides+(side,))
                    if key not in next_states or path<next_states[key]:
                        next_states[key]=path
            # Bound memory for unusually dense studies. Any partial result
            # still fits because the total capacity covers peak overlap.
            states=dict(sorted(next_states.items(),key=lambda pair:pair[1])[:128])
        cost,sides=min(states.values())
        choices.append((cost,outer!=preferred,outer,sides))
    _,_,outer,sides=min(choices)
    groups=[[],[]]
    for (a,b,i,ref),side in zip(items,sides,strict=True):
        row=next((g for g in groups[side] if g[-1][0]<=a),None)
        if row is None:
            row=[]
            groups[side].append(row)
        row.append((b,i,abs(side*span-ref)))
    for rows in groups:
        # Place openings on the facade itself closest to the plan.
        rows.sort(key=lambda g:sum(it[2] for it in g)/len(g))
    return groups,outer


def rails(plan,k):
    """Keep every original measurement and move only its dimension line."""
    dims=plan["dimensions"]
    out=[None]*len(dims)
    for vertical in (0,1):
        span=round(plan["width" if vertical else "depth"]*1000)
        items=[]
        overall=[]
        for i,(v,a,b,_,ref) in enumerate(dims):
            if v!=vertical:
                continue
            if b<=a:
                raise ValueError("Unordered measurement")
            if i<2:
                overall.append(i)
            else:
                pad=max(0, (10*k-(b-a))/2)
                items.append((a-pad,b+pad,i,ref))
        groups,outer=_chains(items,span,1-vertical)
        for i in overall:
            groups[outer].append([(0,i,0)])
        for side,rows in enumerate(groups):
            for rank,row in enumerate(rows):
                for _,i,_ in row:
                    _,a,b,_,ref=dims[i]
                    # Leave the street entrance its own clear band.
                    inset=12 if not vertical and not side else 6
                    margin=(inset+rank*6.4+(1 if i<2 else 0))*k
                    out[i]=(vertical,a,b,span+margin if side else -margin,ref)
    return out,[0]*len(dims)


class Drawing:
    def __init__(self,plan,lang,style):
        if style not in STYLES:
            raise ValueError("Unknown sheet style")
        self.plan=plan
        self.lang=lang
        self.fr=lang=="fr"
        # Court, roof and height studies retain their specialised notes.
        self.regular = not any(plan.get(k) for k in ("parcel","court_mm","height_check","household","outdoor")) and not (
            plan.get("level") or {}).get("section")
        self.style=style
        self.colour=style=="presentation"
        self.paths=[]
        self.texts=[]
        self.labels=[]
        self.inks=set()
        self.w,self.h=[round(plan[q]*1000) for q in ("width","depth")]
        self.scale=cad.denominator(self.w,self.h)
        self.dims,self.offsets=rails(plan,self.scale)
        self.rooms=[]
        self.reserved=[]
        self.vertical=[]
        self.callouts=[]
        self.street=None

    def tr(self,fr,en):
        return fr if self.fr else en

    def path(self,points,layer,color="#514740",weight=.16,fill=None,dashed=False):
        ps=list(points)
        if len(ps)<2:
            return
        self.inks.add(layer)
        self.paths.append((ps,layer,color,weight,fill,dashed))

    def text(self,at,value,size=7,color="#514740",bold=False):
        self.texts.append((at,str(value),size,color,bold))


def floor_tone(d,role,poly):
    """Clip delicate floor joints to the actual room polygon."""
    wood=role in {"living","family","bedroom","master","salon","reception","study","office","private"}
    bath=role in {"wc","bath","laundry","shower","toilet"}
    garden=role=="court"
    tiled=bath or garden or role in {"kitchen","entry","terrace","garage"}
    if not d.colour or role=="stairs":
        return
    if wood:
        bg,line="#F4EADA","#DED1BB"
    elif bath:
        bg,line="#E8F0F1","#B4CCD1"
    elif garden:
        bg,line="#EDF1E7","#CAD6BC"
    elif role=="terrace":
        bg,line="#F2EDE5","#DCCFBB"
    else:
        bg,line="#F4F0E9","#DBD1C3"
    d.path(list(poly.exterior.coords),"SOLS",None,.1,bg)
    if not (wood or tiled):
        return
    x,y,r,t=poly.bounds
    pitch=max(4*d.scale,215 if wood else 300 if bath else 525 if garden else 600)
    if d.regular and wood:
        sheet_finish.planks(d,poly,pitch)
    def joint(a,b):
        for part in get_parts(poly.intersection(LineString([a,b]))):
            if part.geom_type=="LineString" and part.length>1:
                d.path(part.coords,"JOINTS",line,.09 if wood else .11)
    for i in range(1,ceil((t-y)/pitch)):
        joint((x,y+pitch*i),(r,y+pitch*i))
    if wood:
        for j in range(ceil((t-y)/pitch)):
            u=x+((j*3)%7+1)*pitch
            while u<r-1:
                joint((u,y+j*pitch),(u,min(t,y+(j+1)*pitch)))
                u+=pitch*8
    else:
        for i in range(1,ceil((r-x)/pitch)):
            joint((x+pitch*i,y),(x+pitch*i,t))


def foliage(d,poly):
    """Light courtyard planting symbol. No object, furniture or usable area is created."""
    x,y,r,t=poly.bounds
    if min(r-x,t-y)<1700:
        return
    approaches = []
    for o in d.plan["openings"]:
        if o.get("court_access"):
            a,b,c,e = o["box"]
            span = max(900,o["clear"])
            approaches.append(box(a-span,b,c+span,e) if c-a<e-b else box(a,b-span,c,e+span))
    for x0,y0,rad in [(x+475,t-475,310),(r-500,t-540,368),(r-440,t-1220,222)]:
        mark = box(x0-rad,y0-rad,x0+rad,y0+rad)
        if not poly.covers(mark) or any(mark.intersects(p) for p in approaches):
            continue
        d.reserved.append(mark)
        for j in range(7):
            a=2*pi*j/7
            ring=[(x0+rad*(.45*cos(a)+.55*cos(b*pi/10)),
                   y0+rad*(.45*sin(a)+.55*sin(b*pi/10))) for b in range(21)]
            d.path(ring,"VEGETATION","#80916A",.13,"#DCE7CF")


def _floors(d):
    p=d.plan
    for c in p["cells"]:
        poly=Polygon(c["polygon"])
        d.rooms.append((c,poly))
        floor_tone(d,c["role"],poly)
    court=p["_guide"].get("court")
    if court:
        outline=court["outline"]
        poly=Polygon(outline)
        access=any(o.get("court_access") for o in p["openings"])
        if access:
            floor_tone(d,"court",poly)
            if d.colour:
                foliage(d,poly)
        else:
            if d.colour:
                d.path(outline,"SOLS",None,.12,"#F7F9F4")
            # A void is not a walkable floor. Its centre label overlays the cross.
            for j in (0,1):
                d.path([outline[j],outline[j+2]],"COUR","#93998B",.15)
        d.path(outline+[outline[0]],"COUR","#849173",.2)
        d.rooms.append((dict(name=court["lines"][0][2],role="court",area=poly.area/1e6),poly))
    for o in p["openings"]:
        if o.get("swing"):
            d.reserved.append(Polygon(o["swing"]))
        if o["kind"]=="door" and o["box"][1]==0 and 0 in (o["a"],o["b"]) and not o.get("vehicle_access"):
            d.street=(o["box"][0]+o["box"][2])/2
    if d.street is not None:
        x,k=d.street,d.scale
        d.path([(x,-.85*k),(x+2*k,-4*k),(x-2*k,-4*k)],"PORTES",None,.1,WINE)
        d.text((x,-6.4*k),d.tr("ENTRÉE","ENTRY"),7.3,WINE,True)
    if d.colour:
        obstructions=union_all([Polygon(s) for k in ("walls","partitions") for s in p["geometry"][k]])
        # A narrow cast shadow on the inside only. Preserve shafts and holes.
        for c,poly in d.rooms:
            if c["role"]=="stairs":
                continue
            from shapely.affinity import translate
            for part in get_parts(poly.intersection(translate(obstructions,32,-42))):
                if part.geom_type=="Polygon" and not part.interiors:
                    d.path(part.exterior.coords,"OMBRES",None,.1,"#DDD5C9")


def _rugs(d):
    # Only a flat textile pattern beneath an existing footprint. Do not add
    # new objects or extend the motif beyond a threshold or a door swing.
    rooms={c.get("number"):poly for c,poly in d.rooms}
    for obj in d.plan["objects"]:
        if obj["kind"] not in ("sofa","bed"):
            continue
        x,y,r,t=Polygon(obj["polygon"]).bounds
        if min(r-x,t-y)<480:
            continue
        room=rooms.get(obj.get("cell"))
        if room is None:
            continue
        for pad in (720,425):
            rug=box(x-pad,y-pad,r+pad,t+pad).intersection(room.buffer(-100,join_style=2))
            if rug.is_empty or rug.geom_type!="Polygon" or rug.interiors or not rug.equals(rug.envelope):
                continue
            if any(o.intersects(rug) for o in d.reserved):
                continue
            if any(other is not obj and Polygon(other["polygon"]).intersects(rug) for other in d.plan["objects"]):
                continue
            d.path(rug.exterior.coords,"SOLS","#D6C3A6",.11,"#EFE1CA")
            d.path(rug.buffer(-54,join_style=2).exterior.coords,"JOINTS","#D8C6AA",.12)
            break


def _openings(d):
    g=d.plan["geometry"]
    for key,layer,ink in (("partitions","CLOISONS",PART),("walls","MURS",WALL)):
        for points in g.get(key,()):
            d.path(points,layer,INK,.25 if key=="walls" else .17,ink)
    for points in g.get("limits",()):
        d.path(points,"LIMITES",SOFT,.14,None,True)
    for o in d.plan["openings"]:
        if o["kind"]=="window":
            x,y,r,t=o["box"]
            d.path(rectangle(x,y,r-x,t-y),"FENETRES",INK,.17,"#EFF7F7" if d.colour else WHITE)
            if o["clear"]>=850:
                if r-x>t-y:
                    a,b=((x+r)/2,y),((x+r)/2,t)
                else:
                    a,b=(x,(y+t)/2),(r,(y+t)/2)
                d.path([a,b],"FENETRES",INK,.16)
    for points in g.get("windows",()):
        d.path(points,"FENETRES","#454D4A",.13)
    for points in g.get("doors",()):
        closed=points[0]==points[-1]
        arc=len(points)>8 and not closed
        ink = "#80452E" if arc else INK
        d.path(points,"PORTES",ink,.24 if arc else .28 if closed else .4,WHITE if closed else None,arc)


def _both_directions(d,s,route,cut):
    """Intermediate landing. Show each flight from its own point of access."""
    (x,y),(_,corner),_=route
    direction=1 if s["turn"]=="right" else -1
    going=s["going_mm"]
    top=(s["steps"][cut]["nose"][0][1] if cut is not None else corner)
    # End the two arrows on their respective sides of the break mark.
    rise_end=(x,top-.87*going)
    end_x=s["box"][2 if direction==1 else 0]
    down_x=end_x-direction*going/2
    def arrow(start,end,dx,dy):
        r=going*.28
        dot=[(start[0]+r*cos(i*pi/8),start[1]+r*sin(i*pi/8)) for i in range(16)]
        d.path(dot,"ESCALIER",INK,.15,INK)
        a,b=end[0]-2*r*dx,end[1]-2*r*dy
        d.path([start,(a,b)],"ESCALIER",INK,.24)
        d.path([end,(a-dy*r,b+dx*r),(a+dy*r,b-dx*r)],"ESCALIER",INK,.15,INK)
    arrow((x,y),rise_end,0,1)
    arrow((down_x,corner),(x,corner),-direction,0)
    # Tread numbers are on the outside of the L. Label the inside of the turn.
    label=d.tr("DESCENTE","DOWN")
    mid=(down_x+x)/2
    k=min(d.scale,55)
    w=(stringWidth(label,BOLD,6.7)/mm+1.4)*k
    d.path(rectangle(mid-w/2,corner-220-1.65*k,w,3.3*k),"ETIQUETTES",None,.1,WHITE)
    d.text((mid,corner-220),label,6.7*k/d.scale,WINE,True)


def _stairs(d):
    p=d.plan
    s=(p.get("level") or {}).get("stairs")
    if not s:
        return
    g=p["geometry"]
    quarter=s.get("kind")=="l"
    cut=None
    if quarter and s["up"]:
        # Slice at the first tread reaching the conventional 1.20 m drawing plane.
        cut=next((i for i,t in enumerate(s["steps"]) if t["z"]>=1200),None)
        if cut is not None and cut>0 and not s["steps"][cut]["landing"]:
            a,b=s["steps"][cut]["nose"]
            mid=(a[0]+b[0])/2
            y=a[1]
            zig=[(mid+u*s["flight_width_mm"],y+v*s["going_mm"])
                 for u,v in ((-.5,-.24),(-.085,-.06),(-.026,-.43),(.045,.45),(.10,.07),(.5,.24))]
        else:
            cut=None
    for i,pts in enumerate(g["stair_treads"]):
        if i!=cut:
            d.path(pts,"ESCALIER",INK,.165,None,cut is not None and i>cut)
    for pts in g["stair_rails"]:
        d.path(pts,"ESCALIER",INK,.3)
    if quarter and s["up"] and s["down"]:
        _both_directions(d,s,g["stair_route"][0],cut)
    else:
        for pts in g["stair_route"]:
            closed=pts[0]==pts[-1]
            d.path(pts,"ESCALIER",INK,.23,INK if closed else None)
    if cut is not None:
        d.path(zig,"COUPE-ESCALIER",INK,.34)
    for (x,y),n in cad.step_labels(p):
        d.text((x,y),n,5.5 if d.scale<=50 else 4.3,INK)
    route=g["stair_route"][0]
    if len(route)>1 and route[0][0]==route[1][0]:
        x0,y0=route[0]
        x1,y1=route[1]
        if not s["up"] and quarter:
            x0,y0=route[-1]
        shift=1 if s.get("turn","right")=="right" else -1
        x=x0+shift*220
        y=y0+(y1-y0)*.28
        if s["up"] and quarter:
            y=s["box"][1]+.30*s["run_mm"]
        _arrow_note(d,s,x,y)
    elif quarter:
        x0,y0=route[-1]
        x=x0+(220 if s["turn"]=="right" else -220)
        _arrow_note(d,s,x,s["box"][1]+.45*s["run_mm"])


def _table_details(d):
    """Small plan symbols confined to already drawn desk and table surfaces."""
    from studio_symbols import _Symbol, _back
    rooms = {c["number"]: poly for c,poly in d.rooms}
    for obj in d.plan["objects"]:
        kind = obj["kind"]
        if kind not in ("desk","dining_table"):
            continue
        shape = Polygon(obj["polygon"])
        if not shape.equals(shape.envelope):
            continue
        back = _back(kind, shape, rooms[obj["cell"]], ())
        pen = _Symbol(shape.bounds, back, "MOBILIER-DETAIL", d.path, d.text)
        w,h = pen.w,pen.d
        if kind=="desk" and w>=920 and h>=500:
            x,y=w/2,h/2
            pen.box(x-210,y-110,x+210,y+80,10,"#E6EAE7")
            pen.box(x-194,y-95,x+194,y+65,6,"#D3DEDB")
            pen.box(x-145,y+110,x+145,y+188,7)
            pen.oval(w-130,y,63,fill="#D5D7CA")
        elif kind=="dining_table" and w>=1100 and h>=670:
            for chair in d.plan["objects"]:
                if chair["kind"]!="dining_chair" or chair["cell"]!=obj["cell"]:
                    continue
                x,y = pen.local(*Polygon(chair["polygon"]).centroid.coords[0])
                if 140<x<w-140 and (y<0 or y>h):
                    for radius in (112,86):
                        pen.oval(x,180 if y<0 else h-180,radius,color="#9F907E")
            pen.oval(w/2,h/2,78,fill="#B1BDA7")


def _number_return_stair(d):
    """Use the actual nosings, including mirrored U-shaped stairs and top landings."""
    stair=(d.plan.get("level") or {}).get("stairs")
    if not stair or stair.get("kind")=="l" or d.scale>75:
        return
    g=d.plan["geometry"]
    rows=g["stair_treads"]
    if len(rows)!=stair["risers"] or not rows or any(a[1]!=b[1] for a,b in rows):
        return
    route=g["stair_route"][0]
    if len(route)!=4:
        return
    start,corner,_,end=route if stair["up"] else route[::-1]
    sign=1 if start[1]<corner[1] else -1
    def key(tread):
        x=sum(pt[0] for pt in tread)/2
        returning=abs(x-start[0])>abs(x-end[0])
        return returning, tread[0][1]*sign*(-1 if returning else 1)
    for i,(a,b) in enumerate(sorted(rows,key=key)):
        mid=(a[0]+b[0])/2
        # Place numbers opposite the route direction annotation.
        x=mid+(-.34 if mid<(stair["box"][0]+stair["box"][2])/2 or not stair["up"] else .34)*stair["flight_width_mm"]
        d.text((x,a[1]+sign*stair["going_mm"]*.45),str(i+1),6 if d.scale==50 else 5,SOFT)
    x,y,r,t=stair["box"]
    label=d.tr("TRÉMIE","OPENING") if stair["opening"] else d.tr("ESCALIER","STAIR")
    d.text(((x+r)/2,(t if sign==1 else y)-sign*stair["landing_mm"]*.26),label,7.5,INK,True)


def _arrow_note(d,s,x,y):
    label=d.tr("MONTÉE","UP") if s["up"] else d.tr("DESCENTE","DOWN")
    # Vertical labels are kept apart from the route, its arrow and the riser numbers.
    k=min(d.scale,55)
    h=(stringWidth(label,BOLD,6.7)/mm+1.4)*k
    mark=rectangle(x-1.65*k,y-h/2,3.3*k,h)
    poly=next(poly for c,poly in d.rooms if c["role"]=="stairs")
    if poly.covers(Polygon(mark)):
        d.path(mark,"ETIQUETTES",None,.1,WHITE)
        d.vertical.append(((x,y),label,6.7*k/d.scale,"#4D6972" if d.regular else WINE,True))


def _labels(d):
    # Fit to exact unobstructed rectangles rather than a nominal room centre.
    solids=d.reserved+[Polygon(o["polygon"]) for o in d.plan["objects"]]
    forbidden=union_all(solids)
    for c,poly in d.rooms:
        if c["role"]=="stairs":
            continue   # Numbers and direction on the run, area in the floor schedule.
        title=_clean(c["name"]).upper()
        area=_area(poly.area/1e6,d.lang)+" m²"
        short={"storage":d.tr("RANGT","STORE"),"kitchen":d.tr("CUISINE","KITCHEN"),
               "wc":d.tr("SDE + WC","BATH + WC") if "+" in title else title,
               "corridor":d.tr("PALIER","LANDING") if d.plan.get("level") else title}
        if c["role"]=="bath" and ("WC" in title or "TOILET" in title):
            short["bath"]=d.tr("SDB + WC" if "BAIN" in title else "SDE + WC","BATH + WC")
        target=tuple(poly.centroid.coords[0])
        if c["role"]=="corridor":
            target=c.get("label",target)
        space=poly.difference(forbidden)
        locate=_fit(space,target,d.scale)
        if d.regular and c["role"]=="bath":
            title=short.get("bath",title)
        options=[(title,8.7),(title,7.8),(short.get(c["role"],title),7.6),
                 (short.get(c["role"],title),6.6),(short.get(c["role"],title),5.6)]
        for name,size in options:
            k=d.scale
            pts=size-.65
            w=(max(stringWidth(name,BOLD,size),stringWidth(area,REG,pts))*1.08/mm+2.5)*k
            h=(size*.8+2.25)*k
            tag=5.8*k if d.regular and c.get("number") and size>=7 else 0
            seat=locate(w+tag+1.3*k,h+1.3*k)
            if not seat:
                tag=0
                seat=locate(w+1.3*k,h+1.3*k) or locate(w,h)
            w+=tag
            if not seat:
                continue
            x,y=seat
            d.labels.append((x,y,name,area,w,h,size))
            rad=.77*k
            shape=[]
            for dx,dy,start in ((1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)):
                for i in range(4):
                    a=(start+i*30)*pi/180
                    shape.append((x+dx*(w/2-rad)+rad*cos(a),y+dy*(h/2-rad)+rad*sin(a)))
            d.path(shape,"ETIQUETTES",None,.1,WHITE)
            if tag:
                x=sheet_finish.references(d,c["number"],x,y,w,h,tag)
            d.text((x,y+h*.187),name,size,INK,True)
            d.text((x,y-h*.179),area,pts,SOFT)
            break
        else:
            # Never overprint a fixture with a number or move a name to another space.
            d.callouts.append(title)


def view_box(d):
    return view_bounds(d,d.visible_dims)


def view_bounds(d,indices):
    xs=[0,d.w/d.scale]
    ys=[0,d.h/d.scale]
    if d.street is not None:
        ys.append(-9)
    for i,(vertical,_,_,axis,_) in enumerate(d.dims):
        if i in indices:
            (xs if vertical else ys).append(axis/d.scale)
    return min(xs),min(ys),max(xs),max(ys)


def _framing(d):
    p=d.plan
    d.visible_dims=set(range(len(d.dims)))
    if d.colour:
        d.visible_dims={0,1}
        if p.get("court_mm"):
            x,y,r,t=p["court_mm"]
            for i,(v,a,b,line,ref) in enumerate(d.dims):
                if i>1 and (a,b)==((y,t) if v else (x,r)):
                    d.visible_dims.add(i)
    for k in (25,50,75,100,150,200,250,500,1000):
        if k<d.scale:
            continue
        d.scale=k
        d.dims,d.offsets=rails(p,k)
        # Keep presentation and technical PDFs directly superimposable.
        x,y,r,t=view_bounds(d,range(len(d.dims)))
        if d.colour:
            for i in d.visible_dims:
                v,a,b,_,ref=d.dims[i]
                extent=d.w if v else d.h
                high=(not v) if i<2 else ref>extent/2
                margin=(16 if i<2 else 12 if not v and not high else 8)*k
                d.dims[i]=(v,a,b,extent+margin if high else -margin,ref)
        if d.regular:
            # Reserve the full outline of both views at a common print scale.
            x,y = min(x,-16),min(y,-9)
            t = max(t, d.h/k+16)
            if r-x<=260 and t-y<=235:
                d.ox=142-(x+r)/2
                d.oy=147-(y+t)/2
                return
        elif r-x<=226 and t-y<=260:
            d.ox=126-(x+r)/2
            d.oy=153-(y+t)/2
            return
    raise ValueError("Dimensions exceed A3")


def supports(plan):
    # Surveyed irregular plots rely on their own boundary and setback sheets.
    return (not plan.get("parcel") and plan.get("kind") in ("architecture","studio")
            and bool(plan.get("dimensions")) and len(plan.get("cells",[]))<=14
            and all(isinstance(o.get("box"),(tuple,list)) for o in plan.get("openings",[])))


def scene(plan,lang="fr",style="presentation",*,label_exclusions=()):
    import studio_symbols
    d=Drawing(guide_files._model(plan,lang),lang,style)
    _framing(d)
    if d.regular:
        from studio_accessories import meal_area
        d.plan = meal_area(d.plan)
    _floors(d)
    if d.colour:
        _rugs(d)
    if d.regular and d.colour:
        sheet_finish.contact(d)
        sheet_finish.entry(d)
    _openings(d)
    def draw_symbol(points,layer,color="#514740",weight=.16,fill=None,dashed=False):
        if not d.colour:
            color="#908985" if color else None
            weight=min(weight,.13)
            fill=WHITE if fill else None
        d.path(points,layer,color,weight,fill,dashed)
    d.plan = studio_symbols.enrich(d.plan)
    studio_symbols.draw(d.plan,draw_symbol,d.text)
    if d.colour and d.regular:
        _table_details(d)
    _stairs(d)
    if d.regular:
        _number_return_stair(d)
    d.reserved.extend(label_exclusions)
    _labels(d)
    return d


def _line(out,pts,ink,wt,fill=None,dashed=False):
    if dashed and isinstance(out,_Vector):
        out.page.saveState()
        out.page.setDash(1.1*mm,.68*mm)
    out.path(pts,ink,wt,fill)
    if dashed:
        if isinstance(out,_Vector):
            out.page.restoreState()
        else:
            out.root[-1].set("stroke-dasharray","1.1 .68")


def _dimensions(d,out):
    k=d.scale
    data=[]
    # Witness lines begin just outside the building edge in the printed view.
    # The DXF keeps the exact original endpoints of every associative span.
    printed = set()
    for i in sorted(d.visible_dims):
        v,a,b,axis,_=d.dims[i]
        # The same ordinate may measure three aligned rooms. Print it once.
        # Native CAD keeps each original dimension and each witness point.
        if d.regular and (v,a,b) in printed:
            continue
        printed.add((v,a,b))
        side=1 if axis>0 else -1
        span=(d.w if v else d.h) if side>0 else 0
        def pt(x,y):
            x,y=(y,x) if v else (x,y)
            return d.ox+x/k,d.oy+y/k
        start,end=pt(a,axis),pt(b,axis)
        for x in [a,b]:
            # At small paper scales a witness could run through the entry label.
            entry=(not v and side<0 and d.street is not None and abs(x-d.street)<7*k)
            gap=8.5 if entry else 1.2
            _line(out,[pt(x,span+side*gap*k),pt(x,axis+side*1.65*k)],"#A59D91",.115)
        value = metres(b-a,d.fr)
        if d.regular and not d.colour:
            value = f"{(b-a)/1000:.3f}".replace(".","," if d.fr else ".")
        data.append((start,end,v,value,i))
    for a,b,v,value,i in data:
        color=INK if i<2 else "#564F48"
        _line(out,[a,b],color,.18 if i<2 else .135)
        for x,y in (a,b):
            _line(out,[(x-1.15,y-1.15),(x+1.15,y+1.15)],color,.23)
    for a,b,v,value,i in data:
        size=8.6 if i<2 else 7.3
        if d.regular and i>=2 and (abs(b[0]-a[0])+abs(b[1]-a[1]))>13:
            size=8.3
        face=BOLD if i<2 else REG
        length=stringWidth(value,face,size)/mm+1.15
        x,y=(a[0]+b[0])/2,(a[1]+b[1])/2
        x,y=(x-2,y) if v else (x,y+2)
        w,h=(3.3,length) if v else (length,3.3)
        _line(out,rectangle(x-w/2,y-h/2,w,h),None,0,WHITE)
        out.label(x,y,value,size,face,INK,"center",v)


def _opening_rows(d):
    names={c["number"]:c["name"] for c in d.plan["cells"]}
    rows=defaultdict(list)
    tr=d.tr
    for o in sorted(d.plan["openings"],key=lambda o:o["kind"]):
        if o["kind"] not in ("window","door"):
            continue
        first=names.get(o["a"]) or names.get(o["b"]) or ""
        if o["kind"]=="window":
            name=tr("Fenêtre","Window")+" · "+first
        elif o.get("court_access"):
            name=tr("Porte de la cour","Courtyard door")
        elif o["box"][1]==0 and 0 in (o["a"],o["b"]):
            name=tr("Porte sur rue","Street door")
        else:
            name=(tr("Porte coulissante","Sliding door") if o.get("sliding") else tr("Porte","Door"))+" · "+first
        rows[name].append(metres(o["clear"],d.fr))
    return [(name,"  /  ".join(widths)) for name,widths in rows.items()]


def _panel(d,out):
    p,tr=d.plan,d.tr
    k=d.scale
    x,r=262,400
    def tx(a,b,value,size=9.3,font=REG,color=INK,align="left",limit=134):
        value=_clean(value)
        size=min(size,limit*mm*size/max(.01,stringWidth(value,font,size)))
        out.label(a,b,value,size,font,color,align,False)
    def line(y,ink=RULE,weight=.15):
        out.path([(x,y),(r,y)],ink,weight)
    def heading(y,title,unit=""):
        tx(x,y,title,8.3,BOLD,WINE,limit=106)
        if unit:
            tx(r,y,unit,8.4,REG,SOFT,"right",30)
    out.path(rectangle(252,10,158,277),None,fill=IVORY)
    level=p.get("label") or tr("Plan de niveau","Floor plan")
    title={"RDC":tr("Rez-de-chaussée","Ground floor"),
           "Terrasse":tr("Toiture-terrasse","Roof terrace"),
           "R+1":tr("Premier étage","First floor"),
           "R+2":tr("Deuxième étage","Second floor"),
           "R+3":tr("Troisième étage","Third floor")}.get(level,level)
    idx=(p.get("level") or {}).get("index",0)
    tx(x,275,"SMK  /  STUDIO MADAJI KHAOULA",9.1,BOLD,WINE)
    from section_height import heading as sheet_heading
    plate_code=tr("Meublé","Furnished") if d.colour else tr("Coté","Dimensioned")
    if p.get("height_check"):
        plate_code=sheet_heading(p,d.lang)+"  /  "+plate_code
    tx(r,275,plate_code+f"  ·  {idx+1:02d}",8.7,BOLD,WINE,"right",75)
    tx(x,261,title,25.3)
    subtitle=tr("Plan meublé","Furnished plan") if d.colour else tr("Plan coté","Dimensioned plan")
    tx(x,250,subtitle+f"   ·   A3   /   1:{k}   ·   "+tr("Cotes en mètres","Dimensions in metres"),9.5,REG,SOFT)
    if "elevation_mm" in p:
        z=metres(p["elevation_mm"],d.fr)
        tx(r,250,("+" if not z.startswith("-") else "")+z+" m",9.5,BOLD,INK,"right")
    line(242,INK,.34)
    heading(232,tr("SURFACES UTILES","NET AREAS"),"m²")
    excluded={"stairs","terrace","court"}
    inside=[(c["name"],poly.area/1e6) for c,poly in d.rooms if c["role"] not in excluded]
    outside=[(c["name"],poly.area/1e6) for c,poly in d.rooms if c["role"] in excluded]
    total=sum(a for _,a in inside)
    y=223
    pitch=min(9.2,52/max(1,len(inside)))
    for name,area in inside:
        tx(x,y,name,min(pitch*1.69,10),limit=110)
        tx(r,y,_area(area,d.lang),min(pitch*1.69,10),REG,INK,"right")
        line(y-pitch*.48)
        y-=pitch
    tx(x,y,tr("Total intérieur hors escalier","Net interior excluding stair"),10.8,BOLD)
    tx(r,y,_area(total,d.lang),11.4,BOLD,INK,"right")
    y-=8.3
    if outside:
        extras="    /    ".join(f"{n}   {_area(a,d.lang)} m²" for n,a in outside)
        tx(x,y,extras,8.3,REG,SOFT,limit=138)
    start=min(y-12,151)
    heading(start,tr("PORTES ET FENÊTRES","DOORS AND WINDOWS"),"m")
    rows=_opening_rows(d)
    pitch=min(8.4,(start-86)/(max(len(rows),1)+1))
    for i,(name,value) in enumerate(rows,1):
        y=start-i*pitch
        tx(x,y,name,min(pitch*1.75,9.2),limit=91)
        tx(r,y,value,min(pitch*1.75,9.2),REG,INK,"right",44)
    heading(82,tr("LÉGENDE","KEY"))
    env=p.get("envelope") or {}
    for i,(key,name,colour) in enumerate([("wall",tr("Mur extérieur","Exterior wall"),WALL),
                                           ("partition",tr("Cloison","Partition"),PART)]):
        y=74-7*i
        h=2.9 if not i else 1.55
        out.path(rectangle(x,y-h/2,12,h),None,fill=colour)
        value=env.get(key)
        suffix=f"  ·  {value*100:g} cm" if value else ""
        tx(x+17,y,name+suffix,8.5)
    _line(out,[(x,60),(x+12,60)],SOFT,.14,None,True)
    tx(x+17,60,tr("Limite ouverte, débattement ou partie au-dessus de la coupe",
                  "Open boundary, door swing or element above cut"),8.4,limit=121)
    heading(50,tr("ESQUISSE   /   À CONFIRMER","STUDY   /   TO CONFIRM"))
    stair=(p.get("level") or {}).get("stairs")
    lines=[]
    if stair:
        h=stair["floor_height_mm"]/stair["risers"]
        rise=f"{h:.2f}".replace(".",",") if d.fr else f"{h:.2f}"
        lines.append(tr(f"{stair['risers']} hauteurs de {rise} mm  ·  giron {stair['going_mm']:g} mm.",
                        f"{stair['risers']} risers of {rise} mm  ·  going {stair['going_mm']:g} mm."))
    lines.append(tr("Plan d’impact, structure et conformité à vérifier. Hors exécution.",
                    "Check site plan, structure and local rules. Not for construction."))
    if d.callouts:
        lines.append(tr("Nom au tableau uniquement · ","Schedule only · ")+", ".join(d.callouts))
    elif d.colour:
        lines.append(tr("Mobilier et revêtements indicatifs. Impression A3 à 100 %.",
                        "Indicative furniture and finishes. Print A3 at 100%."))
    else:
        lines.append(tr("Portes en passage libre, fenêtres en baie brute. Impression à 100 %.",
                        "Door clearances and gross window openings. Print at 100%."))
    if p.get("height_check"):
        import section_height
        lines.insert(0,section_height.caption(p,d.lang))
        lines.insert(1,section_height.datum(p,d.lang))
    for i,note in enumerate(lines):
        emphasis = i==0 and p.get("height_check")
        tx(x,44.5-4.85*i,note,8.5 if emphasis else 8.15,BOLD if emphasis else REG,WINE if emphasis else INK,limit=137)
    unit=1 if k<=75 else max(2,round(k/50))
    step=1000*unit/k
    for i in range(4):
        out.path(rectangle(x+i*step,17,step,1.9),INK,.15,WHITE if i%2 else INK)
        tx(x+i*step,22,str(i*unit),7.6,REG,SOFT)
    tx(x+step*4,22,f"{4*unit} m",7.6,REG,SOFT,"center")
    tx(r,17.9,f"1:{k}",9,BOLD,INK,"right")


def _references(d, out):
    """Align default A and B cuts with the viewer. Keep the markers off the rails."""
    p, k = d.plan, d.scale
    stair = (p.get("level") or {}).get("stairs", {})
    if not d.regular or not stair.get("box"):
        return
    copper="#8E4226"
    cut_x = d.ox+round(stair["box"][0]+stair["flight_width_mm"]/2)/k
    cut_y = d.oy+int((d.h+1)//2)/k
    x,y,r,t = view_bounds(d, range(len(d.dims)))
    for xx, yy, key in ((cut_x, max(26, d.oy+y-8), "A"), (cut_x, min(268,d.oy+t+8), "A"),
                        (max(8,d.ox+x-8), cut_y, "B"), (min(278,d.ox+r+8),cut_y,"B")):
        _line(out, rectangle(xx-2.6,yy-2.6,5.2,5.2),None,0,copper)
        arrow = ([(xx+3,yy-1.6),(xx+4.9,yy),(xx+3,yy+1.6)] if key=="A" else
                 [(xx-1.6,yy+3),(xx,yy+4.9),(xx+1.6,yy+3)])
        _line(out,arrow,None,0,copper)
        out.label(xx,yy,key,8.35,BOLD,WHITE,"center",False)
    opening_markers(d,out,d.ox,d.oy,k,True)


def opening_markers(d,out,ox,oy,k,rails=False):
    """Match the IFC tags in plan and schedule, keeping dimension witnesses clear."""
    from audit_openings import tags
    p, copper = d.plan, "#8E4226"
    for o,tag in zip(p["openings"], tags(p), strict=True):
        short = tag.split("-")[-1]
        if o["kind"]=="window":
            x,y,r,t = o["box"]
            if y!=0 and t!=d.h:
                continue
            above = y>0
            marks = [coord/k for vert,a,b,axis,_ in d.dims
                     if rails and not vert and (axis>0)==above for coord in (a,b)]
            for delta in (0,-1,1,-2,2,-3,3,-4,4):
                at = (x+r)/(2*k)+delta
                if x/k<at<r/k and all(abs(m-at)>3.7 for m in marks):
                    xx,yy = ox+at,oy+(d.h/k+2.55 if above else -2.55)
                    _line(out,rectangle(xx-3.4,yy-1.6,6.8,3.2),None,0,"#DFEAE6")
                    out.label(xx,yy,short,7.2,BOLD,"#28574D","center",False)
                    break
            continue
        # The swing sector is reserved by the planner. Never redraw or mask the leaf.
        if o["kind"]!="door" or not o.get("swing") or o["clear"]/k<9:
            continue
        pivot, closed, *_, end = o["swing"]
        xy = [origin+(a+.395*(b+c-2*a))/k for origin,a,b,c in zip(
            (ox,oy),pivot,closed,end,strict=True)]
        out.label(*xy,short,min(7.5,o["clear"]/k*.6),BOLD,copper,"center",False)


def _render(d,out):
    k=d.scale
    def place(p):
        return d.ox+p[0]/k,d.oy+p[1]/k
    for points,layer,ink,weight,fill,dashed in d.paths:
        _line(out,[place(a) for a in points],ink,weight,fill,dashed)
    for vertical,items in [(False,d.texts),(True,d.vertical)]:
        for at,txt,sz,ink,bold in items:
            out.label(*place(at),txt,sz,BOLD if bold else REG,ink,"center",vertical)
    _dimensions(d,out)
    _references(d,out)
    direction=d.plan["_guide"].get("street")
    if direction:
        out.label(126,10,direction,8.2,BOLD,SOFT,"center",False)
    if d.regular:
        from studio_cartouche import panel
        panel(d,out)
    else:
        _panel(d,out)


def pdf(plan,lang,style,*,drawing=None):
    data=BytesIO()
    out=_Vector(data)
    out.page.setTitle("SMK / "+cad.title(plan,lang)+" / "+style)
    _render(drawing or scene(plan,lang,style),out)
    out.page.showPage()
    out.page.save()
    return data.getvalue()


def svg(plan,lang,style):
    out=guide_files._Svg("SMK / "+cad.title(plan,lang)+" / "+style)
    _render(scene(plan,lang,style),out)
    return ET.tostring(out.root,encoding="unicode")
