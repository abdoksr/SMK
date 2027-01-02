"""Plan-view symbols detailed within their individual measured footprints.

All geometry stays in model millimetres. Only the stroke weights and text sizes
are paper units (mm and points). The same vector paths serve screen, PDF and CAD.
"""
from math import cos, pi, sin

from shapely import Point, Polygon

INK = "#514740"
FINE = "#897C71"
WHITE = "#FFFEFB"
CLOTH = "#F1EBE1"
WOOD = "#F7F2E9"
LINEN = "#EAE5DC"
WATER = "#EFF5F4"
WET = {"shower", "basin", "toilet"}
TABLES = {"desk", "reception_desk", "meeting_table", "table", "dining_table"}


def _back(kind, shape, room, tables):
    """The local back edge rests against the nearest wall, or faces away from the table."""
    x, y, r, t = shape.bounds
    w, d = r-x, t-y
    if kind in ("chair", "dining_chair") and tables:
        table = min(tables, key=shape.distance)
        # Measure against the nearest table edge, not the centre. At a
        # six-place table the first and last chairs are far off centre.
        cx, cy = shape.centroid.coords[0]
        a, b, c, e = table.bounds
        dx, dy = cx-max(a, min(cx,c)), cy-max(b, min(cy,e))
        if abs(dx) > abs(dy):
            return "left" if dx < 0 else "right"
        return "bottom" if dy < 0 else "top"
    horizontal = w >= d
    if kind in ("toilet", "bed", "car"):
        horizontal = not horizontal
    if kind in ("fridge", "washer", "basin") and max(w,d) < 1.12*min(w,d):
        sides = ("top", "bottom", "left", "right")
    else:
        sides = ("top", "bottom") if horizontal else ("left", "right")
    if room is None:
        return sides[0]
    centre = {"top":((x+r)/2,t), "bottom":((x+r)/2,y), "left":(x,(y+t)/2), "right":(r,(y+t)/2)}
    return min(sides, key=lambda side: room.boundary.distance(Point(centre[side])))


def _arc(x, y, rx, ry, start, end, count):
    for i in range(count+1):
        angle = start+(end-start)*i/count
        yield x+rx*cos(angle), y+ry*sin(angle)


class _Symbol:
    """Local u runs along the back edge. v increases into the room."""
    def __init__(self, bounds, back, layer, path, text):
        x,y,r,t = bounds
        self.origin, self.along, self.normal = {
            "bottom": ((x,y), (1,0), (0,1)), "top": ((x,t), (1,0), (0,-1)),
            "left": ((x,y), (0,1), (1,0)), "right": ((r,y), (0,1), (-1,0)),
        }[back]
        self.w,self.d = (r-x,t-y) if back in ("bottom","top") else (t-y,r-x)
        self.layer,self.path,self.text = layer,path,text

    def to_world(self, u, v):
        x,y = self.origin
        return (x + self.along[0]*u + self.normal[0]*v,
                y + self.along[1]*u + self.normal[1]*v)

    def local(self, x, y):
        dx,dy = x-self.origin[0],y-self.origin[1]
        return (dx*self.along[0]+dy*self.along[1],dx*self.normal[0]+dy*self.normal[1])

    def line(self, points, color=FINE, weight=.13, fill=None, dashed=False):
        world=[]
        for a,b in points:
            x,y = self.to_world(a,b)
            point = round(x,4),round(y,4)
            if not world or world[-1]!=point:
                world.append(point)
        if fill and world[-1]!=world[0]:
            world.append(world[0])
        self.path(world,self.layer,color=color,weight=weight,fill=fill,dashed=dashed)

    def box(self, x,y,r,t, radius=0, fill=WHITE, color=INK, weight=.17):
        radius=min(radius,(r-x)/2,(t-y)/2)
        if radius>0:
            pts=[]
            for i,(a,b) in enumerate(((r-radius,t-radius),(x+radius,t-radius),
                                      (x+radius,y+radius),(r-radius,y+radius))):
                pts.extend(_arc(a,b,radius,radius,i*pi/2,(i+1)*pi/2,4))
        else:
            pts=[(x,y),(r,y),(r,t),(x,t)]
        self.line(pts+[pts[0]],color,weight,fill)

    def oval(self,x,y,rx,ry=None,fill=WHITE,color=INK):
        self.line(_arc(x,y,rx,ry or rx,0,2*pi,24),color,.15,fill)

    def wet(self, kind, screens=False):
        w,d=self.w,self.d
        if kind=="toilet":
            self.oval(w*.5,d*.574,w*.463,d*.426)
            self.oval(w*.5,d*.622,w*.298,d*.285,WATER)
            self.box(0,0,w,d*.245,31)
            self.oval(w*.5,d*.125,min(w,d)*.073)
        elif kind=="basin":
            self.box(0,0,w,d,19)
            self.oval(.5*w,.57*d,.426*w,.368*d,WATER)
            self.oval(.50*w,.54*d,min(w,d)*.05)
            self.line([(.5*w,.108*d),(.5*w,.362*d)],INK,.24)
            self.oval(.50*w,.108*d,min(w,d)*.048)
        elif w >= 1200 and d >= 900:
            # Rear channel, centre axis and optional 900 mm opening.
            self.box(0,0,w,d,fill=WATER)
            self.box(.215*w,56,.785*w,96,7,FINE,INK,.15)
            self.line([(.244*w,76),(.756*w,76)],WHITE,.1)
            for x, end in ((32,.215*w),(w-32,.785*w)):
                self.line([(x,d-38),(end,96)],FINE,.11)
            self.oval(w/2,250,116,fill=WHITE)
            self.line([(w/2,0),(w/2,135)],INK,.23)
            self.oval(w/2,250,25,fill=WATER)
            if screens:
                pane = (w-900)/2
                for a, b in ((0,pane),(w-pane,w)):
                    self.box(a,d-22,b,d-2,0,"#85B7AD","#175450",.22)
                    self.line([(a,d-38),(a,d)],INK,.26)
                    self.line([(b,d-38),(b,d)],INK,.26)
        else:
            self.box(0,0,w,d)
            self.box(.052*w,.052*d,.948*w,.948*d,12,WATER,FINE,.12)
            for x in (.052*w,.948*w):
                for y in (.052*d,.948*d):
                    self.line([(x,y),(.5*w,.5*d)])
            self.oval(w*.5,d*.5,.057*min(w,d))

    def sofa(self, sedari):
        w,d=self.w,self.d
        arm = 0 if sedari else min(193,w*.119)
        n=max(2,round(w/650)) if sedari else max(2,round((w-2*arm)/700))
        span=(w-2*arm)/n
        self.box(0,0,w,d,22 if sedari else 85,"#D6C6B5",INK,.23)
        for i in range(n):
            x=arm+i*span
            if sedari:
                self.box(x+6,12,x+span-6,.26*d,45)
                self.box(x+6,.26*d+10,x+span-6,d-10,20,WOOD)
                a,b=x+span/2,.136*d
                for l,h in ((75,46),(37,23)):
                    self.line([(a-l,b),(a,b+h),(a+l,b),(a,b-h),(a-l,b)],INK,.13)
                self.line([(x+22,d-55),(x+span-22,d-55)],FINE,.12)
            else:
                self.box(x+7,.24*d,x+span-7,d-20,67,WHITE,FINE)
                self.box(x+7,.064*d,x+span-7,.3*d,61,LINEN,INK,.16)
                self.line([(x+82,.124*d),(x+span-82,.124*d)],FINE,.11)
        if not sedari:
            for x in (10,w-arm+10):
                self.box(x,.07*d,x+arm-20,d-15,60,"#CEB9A1",INK,.22)
                self.line([(x+arm*.24,d*.208),(x+arm*.24,d*.842)],FINE,.11)
        # A pair of angled throw cushions with a small stitched edge.
        half=min(124,d*.148,span*.24)
        for sign in (1,-1):
            cx,cy=arm+half*1.28,d*.368
            for k in (1,.81):
                def point(u,v):
                    x=cx+k*half*(u*.963+v*.267)
                    return (x if sign==1 else w-x, cy+k*half*(v*.963-u*.267))
                corners=[point(a,b) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1),(-1,-1))]
                self.line(corners,FINE,.118,("#E2D2BC" if sedari else WHITE) if k==1 else None)

    def nightstand(self):
        w,d=self.w,self.d
        self.box(0,0,w,d,27,WOOD)
        self.box(w*.034,d*.72,w*.966,d*.975,12,WHITE,FINE,.13)
        self.line([(w*.38,d*.845),(w*.62,d*.845)],INK,.21)
        self.oval(w*.5,d*.367,w*.253)
        self.oval(w*.5,d*.367,w*.083,fill=CLOTH,color=FINE)

    def coffee(self):
        w,d=self.w,self.d
        if d==w:
            self.oval(w/2,d/2,w/2,fill=WOOD)
            self.oval(w/2,d/2,w/2-25,fill=CLOTH,color=FINE)
        else:
            self.box(0,0,w,d,d*.5,WOOD)
            self.box(25,25,w-25,d-25,d*.5,CLOTH,FINE,.105)
        self.oval(.355*w,.47*d,.155*d)
        self.oval(.355*w,.47*d,.076*d,fill="#D9E3D2")
        self.box(.556*w,.333*d,.722*w,.635*d,10,WHITE,FINE,.12)
        self.line([(.588*w,.338*d),(.588*w,.632*d)],FINE,.1)

    def bed(self):
        w,d=self.w,self.d
        self.box(0,0,w,d,47)
        self.box(0,0,w,.052*d,14,WOOD)
        count=2 if w>=1150 else 1
        for i in range(count):
            a,b=(i+.5)*w/count,d*.175
            half=min(306,w/count*.435)
            self.box(a-half,b-.087*d,a+half,b+.087*d,72,WHITE)
            self.line([(a-half+54,b-.069*d),(a-half+54,b+.069*d)])
        self.box(12,.306*d,w-12,d-12,40,LINEN,FINE)
        self.box(12,.287*d,w-12,.377*d,23,WHITE,FINE,.14)
        self.line([(26,.771*d),(w-26,.771*d)],FINE,.12)
        self.line([(26,.892*d),(w-26,.892*d)],FINE,.12)

    def seat(self):
        w,d=self.w,self.d
        self.box(.04*w,.115*d,.96*w,d,78)
        self.box(0,0,w,.195*d,42,CLOTH)

    def storage(self):
        w,d=self.w,self.d
        self.box(0,0,w,d,0,WOOD)
        count=max(1,round(w/750))
        for i in range(count):
            a,b=i*w/count,(i+1)*w/count
            self.line([(a,0),(b,d-40)],FINE,.11)
            self.line([(b,0),(a,d-40)],FINE,.11)
            if i:
                self.line([(a,0),(a,d-40)],INK)
        self.line([(0,d-40),(w,d-40)],INK)

    def kitchen(self, kind, fixtures):
        w,d=self.w,self.d
        self.box(0,0,w,d,0,WHITE)
        if kind in ("washer","fridge"):
            self.line([(0,d-52),(w,d-52)],INK)
            self.line([(.10*w,d-26),(.4*w,d-26)],INK,.26)
            if kind=="washer":
                self.oval(.5*w,.45*d,.313*min(w,d),fill=WATER)
                self.oval(.5*w,.45*d,.238*min(w,d))
            else:
                self.text(self.to_world(.5*w,.46*d),"R",size=7,color=INK,bold=True)
            return
        # Recover existing appliance positions from the referenced P21 marks.
        # This handles mirrored arrangements and counters split into two runs.
        self.line([(0,.12*d),(w,.12*d)],FINE,.12,dashed=True)
        jets=[]
        for stroke in fixtures:
            if len(stroke)<5 or stroke[0]!=stroke[-1]:
                continue
            xs,ys=zip(*stroke)
            x,y,r,t=min(xs),min(ys),max(xs),max(ys)
            u1,v1=self.local(x,y)
            u2,v2=self.local(r,t)
            left,right=sorted((u1,u2))
            low,high=sorted((v1,v2))
            if left<0 or low<0 or right>w or high>d:
                continue
            if len(stroke)>10 and 120<=right-left<=190 and 120<=high-low<=190:
                jets.append(((left+right)/2,(low+high)/2,(right-left)/2))
            elif len(stroke)==5 and 500<=right-left<=760 and 315<=high-low<=520:
                self.box(left,low,right,high,38,WHITE)
                mid=(left+right)/2
                for lo,hi in ((left+18,mid-9),(mid+9,right-18)):
                    self.box(lo,low+29,hi,high-20,32,WATER,FINE,.13)
                    self.oval((lo+hi)/2,(low+high)/2,24)
                self.line([(mid,max(0,low-20)),(mid,low+103)],INK,.27)
        if jets:
            self.box(max(0,min(x-r for x,y,r in jets)-55),max(0,min(y-r for x,y,r in jets)-45),
                     min(w,max(x+r for x,y,r in jets)+55),min(d,max(y+r for x,y,r in jets)+45),31)
            for x,y,r in jets:
                self.oval(x,y,r)

    def car(self):
        w,d=self.w,self.d
        self.box(0,0,w,d,.18*w,CLOTH)
        self.box(.073*w,.18*d,.927*w,.86*d,.13*w,WHITE)
        self.box(.16*w,.31*d,.84*w,.75*d,.08*w,WOOD)
        for x in (.078*w,.922*w):
            self.line([(x,.535*d),(.5*w,.535*d)],INK)


def enrich(plan):
    """Place accents only on the floor copy shared by SVG, PDF and DXF."""
    from studio_accessories import furnish

    def symbol_for(kind, shape, room):
        return _Symbol(shape.bounds, _back(kind,shape,room,()), None, None, None)

    return furnish(plan, symbol_for)


def shower_screens(room, tray):
    """Match the walk-in screen positions shared with the 3D model."""
    if room is None:
        return False
    x,y,r,t = tray.bounds
    a,b,u,v = room.bounds
    return r-x >= 1800 and t-y >= 900 and x == a and r == u and (y == b or t == v)


def draw(plan, path, text):
    """Emit measured object details. The caller draws stair guards and rails."""
    floors={c["number"]:Polygon(c["polygon"]) for c in plan["cells"]}
    objects=plan.get("objects",())
    tables={}
    for o in objects:
        if o["kind"] in TABLES:
            tables.setdefault(o["cell"],[]).append(Polygon(o["polygon"]))
    for obj in objects:
        kind=obj["kind"]
        if kind=="guardrail":
            continue
        shape=Polygon(obj["polygon"])
        layer="SANITAIRES-DETAIL" if kind in WET else "MOBILIER-DETAIL"
        if not shape.equals(shape.envelope):
            path(list(shape.exterior.coords),layer,color=INK,weight=.17,fill=WHITE)
            continue
        back=_back(kind,shape,floors.get(obj["cell"]),tables.get(obj["cell"],()))
        pen=_Symbol(shape.bounds,back,layer,path,text)
        w,d=pen.w,pen.d
        if kind in WET:
            pen.wet(kind, kind=="shower" and shower_screens(floors.get(obj["cell"]),shape))
        elif kind=="sofa":
            pen.sofa(obj.get("style")=="sedari")
        elif kind=="bed":
            pen.bed()
        elif kind=="nightstand":
            pen.nightstand()
        elif kind=="coffee_table" or kind=="table" and any(
                x["kind"]=="sofa" and x["cell"]==obj["cell"] for x in objects):
            pen.coffee()
        elif kind in ("dining_chair","chair"):
            pen.seat()
        elif kind in ("storage","wardrobe"):
            pen.storage()
        elif kind in ("counter","fridge","washer"):
            pen.kitchen(kind,plan.get("geometry",{}).get("fixtures",()))
        elif kind=="car":
            pen.car()
        elif kind in TABLES:
            pen.box(0,0,w,d,88 if kind=="table" else 58)
            if kind in ("desk","reception_desk"):
                pen.line([(0,.17*d),(w,.17*d)])
        else:
            pen.box(0,0,w,d)
