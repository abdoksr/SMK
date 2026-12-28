"""Single source for the stair plan, projected elevation and unfolded section.

Paper positions use A3 millimetres, positive Y upwards. CAD keeps each view
in model millimetres. The floor plan stays at the design origin (0, 0).
"""
from io import BytesIO, StringIO
from math import cos, dist, hypot, radians, sin
from xml.etree import ElementTree as ET

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment as Align
from ezdxf.lldxf.const import VSF_LOCK_ZOOM
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth

from architecture_files import BOLD, REG, TITLE, _Vector
from guide_files import _Svg

INK, WINE, BRASS = "#262426", "#511C2A", "#97612C"
SEA, MUTED, FAINT = "#285B59", "#655F5A", "#D5CCC2"
WHITE, TINT, LIGHT = "#FFFFFF", "#F6F1E9", "#E9F1EE"
TITLES = {
    "l": ("Quart tournant avec palier", "Quarter turn with landing"),
    "u": ("Demi-tour avec palier", "Half turn with landing"),
    "straight": ("Escalier droit", "Straight flight"),
    "winder": ("Quart tournant balancé", "Quarter-turn winders"),
    "spiral": ("Escalier hélicoïdal", "Spiral stair"),
}
VIEWS = {"plan": (11, 82, 188, 253), "elev": (194, 144, 409, 253),
         "section": (194, 24, 409, 129)}


def _scale(*ratios):
    return next(v for v in (10, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200, 250, 500, 1000)
                if v >= max(ratios))


def _runs(o):
    pos = [0.]
    for step in o["steps"]:
        path = step["walk"]
        pos.append(pos[-1]+sum(dist(a,b) for a,b in zip(path,path[1:])))
    return pos


def layout(spec, option):
    """Origin on paper and scale denominator for each drawing."""
    if not option.get("ok"):
        raise ValueError("No stair study to draw")
    w, d = option["width"], option["depth"]
    span = d if option["kind"] in ("straight", "u") else w
    top = option["height"]+spec["guard"]
    length = _runs(option)[-1]
    p = _scale(w/148, d/142)
    # Leave space for the slab below zero and the annotation below the
    # dimension. Otherwise a thick slab can clip the section in paper space.
    e = _scale(span/147, top/86, (top + 2*spec["slab"])/100)
    s = _scale(length/153, top/83, (top + 2*spec["slab"])/88)
    return dict(plan=(100-w/(2*p), 168-d/(2*p), p),
                elev=(295-span/(2*e), 202-top/(2*e), e),
                section=(297-length/(2*s), 81-top/(2*s), s))


def _rect(x, y, w, h):
    return [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]


def _number(v, nd=0, fr=True):
    val = f"{v:,.{nd}f}".replace(",", " ")
    return val.replace(".", ",") if fr else val


class _Scene:
    """Commands have both their original view and unscaled model points."""
    def __init__(self, spec, option):
        self.spec, self.o = spec, option
        self.fr = spec.get("lang","fr") == "fr"
        self.layout = layout(spec, option)
        self.items = []
        self.view = "paper"
        self.scale = 1

    def tr(self, a, b):
        return a if self.fr else b

    def number(self, value, places=0):
        return _number(value, places, self.fr)

    def level(self,z):
        return self.number((z + self.spec.get("elevation",0))/1000,3).replace(" ", "") if (
            z + self.spec.get("elevation",0)) < 0 else "+"+self.number((z+self.spec.get("elevation",0))/1000,3)

    def begin(self, view):
        self.view = view
        self.scale = self.layout[view][2]

    def path(self, pts, layer, color=INK, weight=.18, fill=None):
        self.items.append((self.view, "path", (pts, layer, color, weight, fill)))

    def text(self, p, text, size=8, color=INK, face=REG, align="center", layer="TEXTES",
             vertical=False, limit=None):
        if limit:
            size = min(size, size*limit*mm / max(.001, stringWidth(text, face, size)))
        self.items.append((self.view,"text",(p, str(text), size, face, color, align, vertical, layer)))

    def dim(self, a, b, ref, axis, vertical=False):
        if b-a > 0:
            self.items.append((self.view, "dimension", (a, b, ref, axis, vertical)))

    def frame(self):
        tr, o, sp, tx = self.tr, self.o, self.spec, self.text
        # Paper annotations stay independent of the 1:1 drawing.
        tx((12,283),"SMK",20,WINE,TITLE,"left")
        tx((34,284),tr("STUDIO MADAJI KHAOULA","STUDIO MADAJI KHAOULA"),8,BRASS,BOLD,"left")
        tx((34,279),tr("ÉTUDE D’ESCALIER","STAIR STUDY"),7,MUTED,REG,"left")
        tx((207,282),TITLES[o["kind"]][not self.fr],18,WINE,TITLE)
        mode = tr("Équilibré","Balanced") if sp["mode"]=="balanced" else "Standard"
        if o["kind"] != "straight":
            mode += "  /  "+(tr("droite","right") if sp["turn"]=="right" else tr("gauche","left"))
        tx((408,284),mode,9,WINE,BOLD,"right")
        tx((408,279),tr("A3   /   Cotes en mm   /   Niveaux en m","A3   /   Dimensions in mm   /   Levels in m"),7.6,MUTED,REG,"right")
        # Slope key on paper, derived from the geometry of this option.
        # Reserve the slab overhang to the left of the actual elevation.
        angle = radians(o["pitch"])
        x, y = 198, 220
        run = min(31, self.layout["elev"][0]-x-10)
        rise = run*o["rise"]/o["going"]
        self.path([(x,y),(x+run+1,y)],"PENTE",INK,.19)
        self.path([(x,y),(x+run,y+rise)],"PENTE",INK,.29)
        self.path([(x+run,y+rise),(x+run,y)],"PENTE",MUTED,.13)
        radius = run*.37
        self.path([(x+radius*cos(angle*i/20),y+radius*sin(angle*i/20)) for i in range(21)],
                  "PENTE",SEA,.2)
        tx((x+run/2,y-3.6),tr("Pente","Pitch")+"  "+self.number(o["pitch"],1)+"°",
           8,SEA,BOLD,layer="PENTE",limit=run+2)
        for y in (273,20):
            self.path([(12,y),(408,y)],"CADRE",WINE,.34)
        self.path([(191,24),(191,267)],"CADRE",FAINT)
        self.path([(195,143),(408,143)],"CADRE",FAINT)
        self.path([(12,81),(187,81)],"CADRE",FAINT)
        for name, i, x, y, edge, title in (
            ("plan","01",12,263,187,tr("Vue en plan","Plan")),
            ("elev","02",196,263,408,tr("Élévation latérale","Side elevation") if o["kind"] in ("u","straight")
               else tr("Élévation de face","Front elevation")),
            ("section","03",196,135,408,tr("Coupe développée sur la ligne de foulée","Unfolded section along walking line"))):
            tx((x,y),i,9,BRASS,BOLD,"left")
            tx((x+9,y),title,13,WINE,TITLE,"left")
            tx((edge,y),"1/"+str(self.layout[name][2]),9,SEA,BOLD,"right")
        tx((12,74),tr("Paramètres de l’étude","Study parameters"),12,WINE,TITLE,"left")
        tx((187,74),self.level(0)+"  /  "+self.level(o["height"])+" m",8,SEA,BOLD,"right")
        f = self.number
        pair = lambda x,y: f(x)+" × "+f(y)
        ow,od = sp.get("opening_width"),sp.get("opening_depth")
        opening = pair(ow,od) if ow else tr("Emprise entière*","Full footprint*")
        rows = [
            (tr("Réservation","Available bay"),pair(sp["width"],sp["depth"])),
            (tr("Largeur de volée","Flight width"),f(o["flight"])),
            (tr("Hauteurs","Risers"),str(o["risers"])+" × "+f(o["rise"],1)),
            (tr("Emprise","Footprint"),pair(o["width"],o["depth"])),
            (tr("Trémie","Floor opening"),opening),
            (tr("Giron moyen","Mean going"),f(o["going"],1)),
            (tr("Pente nominale","Nominal pitch"),f(o["pitch"],1)+"°"),
            (tr("Dalle / garde-corps","Slab / guard height"),f(sp["slab"])+" / "+f(sp["guard"])),
            (tr("Module 2h + g","Module 2h + g"),f(2*o["rise"]+o["going"],1)),
            (tr("Développé en plan","Plan walk length"),f(_runs(o)[-1])),
            (tr("Échappée visée","Target headroom"),f(sp["clearance"])),
            (tr("Échappée étudiée","Studied headroom"),f(o["clearance"]) if o.get("clearance") is not None else tr("À vérifier","Check")),
        ]
        for i, (key,value) in enumerate(rows):
            x, y = 12+59*(i%3), 65-10*(i//3)
            tx((x,y),key,7.6,MUTED,REG,"left")
            tx((x,y-4),value,9.4,INK,BOLD,"left",limit=54)
        tx((12,24.5),tr("* Trémie supposée sur toute l’emprise. Vérifier les appuis et les accès.",
                       "* Full opening assumed. Check supports and approaches.") if not ow else
                       tr("Trémie centrée. Seule la partie sur l’emprise est tracée. Vérifier les appuis.",
                          "Centred opening. Only the portion within the footprint is shown. Check supports."),7.8,SEA,REG,"left",limit=107)
        if o["kind"] in ("spiral", "winder"):
            note = (tr("Moins d’un tour. Raccord d’arrivée à concevoir.",
                       "Under one turn. Design the arrival connection.") if o["kind"] == "spiral" else
                    tr("Giron sur l’axe courbe. Vérifier les collets.",
                       "Going on the curved centreline. Verify narrow ends."))
            tx((187,24.5),note,7.3,WINE,REG,"right",limit=65)
        tx((12,12),tr("ESQUISSE   /   HORS EXÉCUTION","STUDY   /   NOT FOR CONSTRUCTION"),8,WINE,BOLD,"left")
        tx((207,12),tr("Montée isolée. Vérifier les autres volées, poutres, échappées, garde-corps et règles locales.",
                       "Single storey. Check other flights, beams, headroom, guards and local rules."),8,MUTED)
        tx((408,12),tr("Imprimer à 100 %","Print at 100%"),8,WINE,BOLD,"right")

    def plan(self):
        from shapely import LineString, Polygon, Point
        self.begin("plan")
        s,o = self.scale,self.o
        a,b = o["width"],o["depth"]
        steps = o["steps"]
        for step in steps:
            self.path(step["polygon"], "PALIERS" if step["landing"] else "MARCHES",
                      INK, .2, TINT if step["landing"] else WHITE)
        for step in steps:
            self.path(step["nose"], "NEZ", INK, .22)
        self.path(o["exit"],"NEZ",INK,.42)
        # Keep the full tread polygons as the measured CAD source, even at
        # shared edges. Highlight the free edges independently of numbering.
        from shapely import union_all, get_parts
        footprint=union_all([Polygon(v["polygon"]) for v in steps])
        for part in get_parts(footprint):
            if part.geom_type == "Polygon":
                self.path(list(part.exterior.coords),"RIVES",INK,.42)
        if self.spec.get("opening_width"):
            x,y,r,t = o["opening"]
            for a0,b0 in zip(_rect(x,y,r-x,t-y),_rect(x,y,r-x,t-y)[1:]+[(x,y)]):
                self.dashes(a0,b0,"TREMIE",SEA)
        walk = [steps[0]["walk"][0]]+[p for st in steps for p in st["walk"][1:]]
        route = LineString(walk)
        dot = route.interpolate(min(2.8*s,o["going"]*.45))
        tip = route.interpolate(-min(.8*s,o["going"]*.13))
        tail = route.interpolate(-min(4.4*s,o["going"]*.87))
        dx,dy = tip.x-tail.x,tip.y-tail.y
        from shapely.ops import substring
        line = substring(route, route.project(dot),route.project(tail))
        self.path(list(line.coords),"FOULEE",WINE,.38)
        self.path(list(dot.buffer(min(s*1.45,o["going"]*.32),quad_segs=8).exterior.coords)[:-1],"REPERE",WINE,.15,WINE)
        self.path([(tip.x,tip.y),(tail.x-dy*.46,tail.y+dx*.46),
                   (tail.x+dy*.46,tail.y-dx*.46)],"REPERE",WINE,.2,WINE)
        size = min(8, 1.42*o["going"]/s)
        for step in steps:
            self.text(step["label"],f'{step["number"]:02d}',size,INK,BOLD,layer="NUMEROS")
        # Place the last number across the arrival line, in free space.
        end = LineString(o["exit"])
        mid = end.interpolate(.5,normalized=True)
        vx,vy=dx/hypot(dx,dy),dy/hypot(dx,dy)
        last=(mid.x+vx*3.1*s,mid.y+vy*3.1*s)
        if footprint.distance(Point(last)) < 1.9*s:
            last = end.interpolate(.84,normalized=True)
            last = (last.x-vx*2.1*s,last.y-vy*2.1*s)
        self.text(last,f'{o["risers"]:02d}',size,WINE,BOLD,layer="NUMEROS")
        self.dim(0,a,0,-10*s)
        self.dim(0,b,0,-10*s,True)
        x1,x2=sorted(v[0] for v in steps[0]["nose"])
        if x2-x1>.1 and a-(x2-x1)>3*s and abs(x2-x1-o["flight"])<1:
            self.dim(x1,x2,0,-5*s)
        if o["kind"] in ("u","l"):
            edge = next((v for v in steps if v["landing"]),None)
            if edge:
                y0 = min(p[1] for p in edge["polygon"])
                self.dim(y0,b,a,a+9*s,True)
                self.dim(0,y0,a,a+9*s,True)
        if o["kind"]=="l":
            runs = [p[0] for p in next(v for v in steps if v["landing"])["polygon"]]
            join = max(runs) if self.spec["turn"]=="right" else min(runs)
            if 4*s<join<a-4*s:
                self.dim(0,join,b,b+7*s)
                self.dim(join,a,b,b+7*s)

    def dashes(self, a, b, layer, color=MUTED):
        n=max(1,round(dist(a,b)/(self.scale*3)))
        for i in range(n):
            self.path([tuple(x+(y-x)*t/n for x,y in zip(a,b)) for t in (i,i+.55)],layer,color,.18)

    def levels(self, span, label_steps):
        o,s = self.o,self.scale
        h = o["height"]
        align=span+13*s
        self.dim(0,h,span,span+8*s,True)
        for z in [0,*label_steps,h]:
            self.path([(span+12*s,z+1.4*s),(span+14*s,z+1.4*s),(align,z)],"NIVEAUX",SEA,.12,SEA)
            self.path([(align,z),(span+26*s,z)],"NIVEAUX",SEA,.18)
            self.text((span+20*s,z+2*s),self.level(z),7.5,SEA,BOLD,layer="ALTITUDES")
        if len(label_steps)==1:
            z, = label_steps
            self.dim(0,z,span,span+3.5*s,True)
            self.dim(z,h,span,span+3.5*s,True)

    def elevation(self):
        self.begin("elev")
        s,o,spec = self.scale,self.o,self.spec
        steps,h,guard=o["steps"],o["height"],spec["guard"]
        axis = int(o["kind"] in ("straight","u"))
        span = o["depth"] if axis else o["width"]
        layer = "ELEVATION"
        side = spec["turn"] == "left"
        # Project true horizontal tread edges onto XZ or YZ, with the
        # intermediate platform spanning both flights in side elevation.
        for step in steps:
            z=step["z"]
            low,high = min(v[axis] for v in step["polygon"]),max(v[axis] for v in step["polygon"])
            foot=z-o["rise"]
            bottom = min(v[axis] for v in step["nose"])
            top = max(v[axis] for v in step["nose"])
            self.path([(low,z),(high,z)],layer,INK,.32)
            if high-low>1:
                self.path([(bottom,foot),(bottom,z)],layer,INK,.25)
                if top-bottom>1:
                    self.path([(top,foot),(top,z)],layer,INK,.25)
            if step["landing"]:
                self.path(_rect(low,z-spec["slab"],high-low,spec["slab"]),layer,INK,.24,TINT)
        for edge,z in ((steps[0]["nose"],0),(o["exit"],h)):
            left,right=sorted(v[axis] for v in edge)
            if right-left < 1:
                origin=left
                self.path([(origin,z if not z else z-o["rise"]),(origin,z)],layer,INK,.34)
                sign=-1 if origin<span/2 else 1
                left,right=sorted((origin,origin+7*s*sign))
            self.path(_rect(left,z-spec["slab"],right-left,spec["slab"]),layer,INK,.21,LIGHT)
        # Follow the outer nosing line. An edge viewed end-on projects to a
        # post; the guard across the half landing is horizontal.
        rails=[]
        for step in steps+[dict(nose=o["exit"],z=h,landing=False)]:
            p=step["nose"]
            if o["kind"] in ("winder","spiral"):
                x=p[0][axis]
            else:
                x=(max if side else min)(v[axis] for v in p)
            z=step["z"]
            rails.append((x,z))
            if step["landing"]:
                low,high=min(v[axis] for v in step["polygon"]),max(v[axis] for v in step["polygon"])
                rails.extend([(high if axis or not side else low,z)])
            if o["kind"]=="u" and step["landing"]:
                # Draw the return only once in projection.
                rails = rails[:-1]
                self.railing([(x,z),(high,z)],guard)
        # Space balusters uniformly on long horizontal spans as well.
        self.railing(rails,guard)
        self.dim(0,span,-spec["slab"],-spec["slab"]-6*s)
        self.levels(span,[v["z"] for v in steps if v["landing"]])
        self.dim(h,h+guard,span,span+8*s,True)

    def railing(self, pts, height):
        posts = []
        for (x,y),(r,v) in zip(pts,pts[1:]):
            count = max(1,round(abs(r-x)/190)) if abs(v-y)<.01 else 1
            posts.extend((x+i*(r-x)/count,y+i*(v-y)/count) for i in range(count))
        posts.append(pts[-1])
        for x,z in dict.fromkeys(posts):
            self.path([(x,z),(x,z+height)],"GARDE-CORPS",MUTED,.16)
        for shift in (height,height-48):
            chain=[]
            for x,z in pts:
                if not chain or chain[-1]!=(x,z+shift):
                    chain.append((x,z+shift))
            if len(chain)>1:
                self.path(chain,"GARDE-CORPS",INK,.28 if shift==height else .15)

    def section(self):
        self.begin("section")
        s,o,sp = self.scale,self.o,self.spec
        u=_runs(o)
        h=o["height"]
        slab=sp["slab"]
        profile=[(0,0)]
        rail=[]
        layer="COUPE"
        for j,step in enumerate(o["steps"]):
            z=step["z"]
            profile.extend([(u[j],z),(u[j+1],z)])
            rail.append((u[j],z))
            if step["landing"]:
                rail.append((u[j+1],z))
                self.path(_rect(u[j],z-slab,u[j+1]-u[j],slab),layer,INK,.18,TINT)
            if j==0 or step["landing"] or j==len(o["steps"])-1:
                offset = (slab if step["landing"] else 0) + 3.4*s
                self.text(((u[j]+u[j+1])/2,z-offset),f'{step["number"]:02d}',7,MUTED,REG,layer="ANNOTATIONS")
        profile.append((u[-1],h))
        rail.append((u[-1],h))
        self.path(profile,layer,INK,.38)
        self.railing(rail,sp["guard"])
        for x,z in ((-8*s,0),(u[-1],h)):
            self.path(_rect(x,z-slab,8*s,slab),layer,INK,.24,LIGHT)
        self.dim(0,u[-1],0,-slab-7*s)
        self.levels(u[-1],[])
        self.path(_rect(-8*s,h-slab,8*s,slab),layer,INK,.2,LIGHT)
        self.text((-10*s,h-slab/2),self.tr("Dalle","Slab"),7,MUTED,REG,"right")
        self.dim(0,h-slab,-8*s,-12*s,True)
        # This vertical mark is at the approach, not a blanket claim
        # about headroom under the next storey or traffic in the building.
        if o.get("clearance") is not None:
            text=self.tr("Échappée min. étudiée","Min. studied headroom")+"  "+self.number(o["clearance"])+" mm"
            self.text((u[-1],h+sp["guard"]+3.2*s),text,7.2,SEA,BOLD,"right",layer="ANNOTATIONS")
        label = self.tr("Longueur sur ligne de foulée","Length on walk line")
        self.text((u[-1]/2,-slab-11*s),label,7,MUTED,layer="ANNOTATIONS")


def _scene(spec,option):
    scene=_Scene(spec,option)
    scene.frame()
    scene.plan()
    scene.elevation()
    scene.section()
    return scene


def _graphics(spec,option,output,scene=None):
    scene=scene or _scene(spec,option)
    for view,op,args in scene.items:
        x,y,k=scene.layout.get(view,(0,0,1))
        def pt(p):
            return x+p[0]/k,y+p[1]/k
        if op=="path":
            pts,_,color,weight,fill=args
            output.path([pt(p) for p in pts],color,weight,fill)
        elif op=="text":
            p,txt,size,face,color,align,vertical,_=args
            output.label(*pt(p),txt,size,face,color,align,vertical)
        else:
            a,b,ref,axis,vertical=args
            def point(v,t):
                return pt((t,v) if vertical else (v,t))
            for v in (a,b):
                output.path([point(v,ref),point(v,axis)],FAINT,.13)
                u,vv=point(v,axis)
                output.path([(u-.6,vv-.6),(u+.6,vv+.6)],SEA,.22)
            output.path([point(a,axis),point(b,axis)],SEA,.16)
            text=scene.number(b-a,1 if abs(round(b-a)-(b-a))>.04 else 0)
            size=7.5
            w=stringWidth(text,BOLD,size)/mm+1.4
            h=3.1
            if vertical:
                w,h=h,w
            u,v=point((a+b)/2,axis)
            output.path(_rect(u-w/2,v-h/2,w,h),None,fill=WHITE)
            output.label(u,v,text,size,BOLD,SEA,"center",vertical)


def svg(spec,option):
    out=_Svg("SMK / "+TITLES[option["kind"]][spec.get("lang")=="en"])
    _graphics(spec,option,out)
    return ET.tostring(out.root,encoding="unicode")


def pdf(spec,option):
    stream=BytesIO()
    sheet=_Vector(stream)
    sheet.page.setTitle("SMK | "+TITLES[option["kind"]][spec.get("lang")=="en"])
    _graphics(spec,option,sheet)
    sheet.page.showPage()
    sheet.page.save()
    return stream.getvalue()


def _native_dim(doc,model,origin,denom,rec):
    a,b,ref,axis,vert=rec
    x,y=origin
    base,p,q=(((x+axis,y+a),(x+ref,y+a),(x+ref,y+b)) if vert else
              ((x+a,y+axis),(x+a,y+ref),(x+b,y+ref)))
    style="SMK-"+str(denom)
    if style not in doc.dimstyles:
        doc.dimstyles.new(style,dxfattribs={
            "dimtxt":1.92*denom,"dimtsz":.58*denom,"dimexe":.65*denom,"dimgap":.4*denom,
            "dimtxsty":"SMK-Arial","dimtad":0,"dimdec":0,"dimlfac":1,
            "dimscale":1,"dimlunit":2,"dimtfill":1})
    dim=model.add_linear_dim(base,p,q,angle=90 if vert else 0,dimstyle=style,
        override={"dimdec":int(abs(round(b-a)-(b-a))>.04)},dxfattribs={"layer":"SMK-COTES"})
    dim.render()
    if abs(dim.dimension.get_measurement()-(b-a))>.001:
        raise ValueError("Native dimension differs from model")


def dxf(spec,option):
    """1:1 model and three locked viewports. Paper-space titles are not part of the model."""
    scene=_scene(spec,option)
    x0=option["width"]+15000
    origins={"paper":(0,0),"plan":(0,0),"elev":(x0,0),"section":(x0,-18000)}
    wide=x0+max(_runs(option)[-1],option["width"],option["depth"])
    low=-21000
    top=option["height"]+spec["guard"]+3000
    return exchange(scene,origins,VIEWS,wide,low,top)


def exchange(scene,origins,views,wide,low,top):
    doc=ezdxf.new("R2013",units=units.MM)
    doc.header["$MEASUREMENT"]=1
    doc.styles.new("SMK-Arial",dxfattribs={"font":"arial.ttf"})
    doc.layouts.rename("Layout1","SMK-A3")
    sheet=doc.layouts.get("SMK-A3")
    sheet.page_setup(size=(420,297),units="mm",scale=(1,1),name="SMK-A3")
    doc.layers.add("SMK-VUES",plot=False,color=253)
    doc.layers.add("SMK-COTES",color=124,lineweight=18)
    model=doc.modelspace()
    for name,(xa,ya,xb,yb) in views.items():
        x,y,k=scene.layout[name]
        dx,dy=origins[name]
        xc,yc=(xa+xb)/2,(ya+yb)/2
        vp=sheet.add_viewport((xc,yc),(xb-xa,yb-ya),(dx+(xc-x)*k,dy+(yc-y)*k),
                              (yb-ya)*k,dxfattribs={"layer":"SMK-VUES"})
        vp.dxf.flags |= VSF_LOCK_ZOOM
    for name,op,args in scene.items:
        k=scene.layout.get(name,(0,0,1))[2]
        x,y=origins[name]
        space=sheet if name=="paper" else model
        if op=="dimension":
            _native_dim(doc,space,(x,y),k,args)
            continue
        if op=="path":
            pts,suffix,color,weight,fill=args
        else:
            pos,txt,size,face,color,align,vertical,suffix=args
            weight=.16
        layer="SMK-"+suffix
        if layer not in doc.layers:
            doc.layers.add(layer,color={SEA:124,WINE:14,BRASS:32,MUTED:8,FAINT:253}.get(color,7),
                           lineweight=35 if weight>=.3 else 18)
        if op=="text":
            justify={"center":Align.MIDDLE_CENTER,"right":Align.MIDDLE_RIGHT,"left":Align.MIDDLE_LEFT}[align]
            space.add_text(txt,height=.69*size*k/mm,rotation=90 if vertical else 0,
                           dxfattribs={"layer":layer,"style":"SMK-Arial"}).set_placement(
                               (x+pos[0],y+pos[1]),align=justify)
        else:
            points=[(x+a,y+b) for a,b in pts]
            closed=bool(fill) or points[0]==points[-1]
            if points[0]==points[-1]:
                points=points[:-1]
            if len(points)<2:
                continue
            space.add_lwpolyline(points,close=closed,dxfattribs={"layer":layer})
            if fill in (WINE,SEA):
                if "SMK-TRAMES" not in doc.layers:
                    doc.layers.add("SMK-TRAMES",color=7,lineweight=13)
                hatch=space.add_hatch(color=14 if fill==WINE else 124,dxfattribs={"layer":"SMK-TRAMES"})
                hatch.paths.add_polyline_path(points,is_closed=True)
    model.dxf.extmin=(-2500,low,0)
    model.dxf.extmax=(wide+4500,top,0)
    doc.set_modelspace_vport(height=max(top-low,wide*.8),center=(wide/2,(low+top)/2))
    result=StringIO()
    doc.write(result)
    payload=result.getvalue()
    check=ezdxf.read(StringIO(payload))
    audit=check.audit()
    if audit.errors or audit.fixes or check.units!=units.MM:
        raise ValueError("Invalid stair exchange file")
    return payload.encode("utf-8")
