"""Street elevation and true longitudinal slice of a coordinated L-stair house.

PDF, SVG and CAD share one scene. The cut axis runs from street to rear through
the first flight. All openings, treads and shaft voids come from the IFC solids.
Construction details not present in those solids are not inferred.
"""
from io import BytesIO
from xml.etree import ElementTree as ET

from shapely import LineString, Polygon, get_parts

from bim_geometry import SILL, WINDOW, DOOR
from building_ifc import _parts
from corner_stair import coordinate
from guide_files import _model
import section_height
from stair_sheet import (_Scene, _rect, _graphics, _Svg, _Vector, exchange, BOLD,
                         REG, TITLE, SEA, WINE, INK, MUTED, FAINT, TINT, WHITE)

VIEWS = {"street": (10, 46, 194, 248), "cut": (200, 46, 411, 248)}
GLASS, LIGHT, STONE = "#DFEBED", "#FAF8F4", "#D6C3AB"


def supports(stack):
    return 2 <= len(stack) <= 5 and all(
        p.get("level", {}).get("stairs", {}).get("kind") == "l"
        and p["level"].get("section") and p.get("court_mm") and not p.get("parcel")
        for p in stack)


def _intervals(shape, axis):
    """Disjoint depths physically crossed by the cut. Keep voids open."""
    for part in get_parts(shape.intersection(axis)):
        if part.length:
            yield part.bounds[1], part.bounds[3]


def _fronts(hosts):
    """Nearest opaque wall line at each x, including the recessed roof rooms."""
    spans = []
    for host in hosts:
        if host.kind in ("wall", "partition"):
            x, y, r, _ = host.gross.shape.bounds
            spans.append((x, r, y))
    stops = sorted({v for a,b,_ in spans for v in (a,b)})
    faces = []
    for a,b in zip(stops, stops[1:]):
        y = min((t for l,r,t in spans if l <= a and b <= r), default=None)
        if y is None:
            continue
        if faces and faces[-1][1:] == (a,y):
            faces[-1] = (faces[-1][0], b, y)
        else:
            faces.append((a,b,y))
    for a,b,y in faces:
        openings = []
        for h in hosts:
            for cut in h.cuts:
                x, edge, r, _ = cut.hole.shape.bounds
                if edge == y and a <= x and r <= b and cut.kind in ("door", "window"):
                    openings.append(cut)
        yield a,b,y,openings


class Building(_Scene):
    def __init__(self, stack, lang="fr"):
        if not supports(stack):
            raise ValueError("Expected a coordinated residential quarter turn")
        self.lang, self.fr = lang, lang == "fr"
        self.spec, self.items, self.view, self.scale = {}, [], "paper", 1
        self.stack = stack
        section_height.verify(stack)
        for p in stack:
            _model(p, lang)
        beams = [b for p in stack for b in p["level"].get("beams", [])]
        coordinate([dict(p,level=dict(p["level"])) for p in stack],lang,beams)
        self.w, self.d = (round(stack[0][k]*1000) for k in ("width","depth"))
        if any(round(p["width"]*1000) != self.w or round(p["depth"]*1000) != self.d
               for p in stack):
            raise ValueError("Inconsistent building shell")
        stair = stack[0]["level"]["stairs"]
        self.x = Polygon(stair["steps"][0]["polygon"]).centroid.x
        self.axis = LineString([(self.x,0),(self.x,self.d)])
        self.slab = stair["slab_mm"]
        self.high = stack[-1]["elevation_mm"] + stack[-1]["height_mm"]
        if self.slab != stack[0].get("clearance", {}).get("slab_mm", self.slab):
            raise ValueError("Unreviewed slab")
        self.parts = list(_parts(stack, True, self.slab))
        self.k = k = next(v for v in (50,60,65,75,80,100,125,150,200,250,500)
                          if self.high/v <= 177 and self.w/v <= 141 and self.d/v <= 173)
        origin = 151-self.high/(2*k)
        self.layout = {"street": (112-self.w/(2*k), origin, k),
                       "cut": (296-self.d/(2*k), origin, k)}
        self._frame()
        self._street()
        self._section()

    def _frame(self):
        tx,tr,k = self.text,self.tr,self.k
        tx((12,285),"SMK   /   STUDIO MADAJI KHAOULA",8,SEA,BOLD,"left")
        tx((12,273),tr("Façade et coupe du bâtiment","Elevation and building section"),22,WINE,TITLE,"left")
        prefix = section_height.heading(self.stack[0], self.lang)
        tx((408,284),(prefix+"    /    " if prefix else "")+f"R+{len(self.stack)-2}    /    A3    /    1:{k}",
           10,WINE,BOLD,"right")
        tx((408,275),tr("ESQUISSE PROVISOIRE   /   HORS EXÉCUTION",
                         "CONCEPT STUDY   /   NOT FOR CONSTRUCTION"),8,MUTED,BOLD,"right")
        for y in (266,44):
            self.path([(12,y),(408,y)],"CADRE",FAINT,.26)
        self.path([(197,258),(197,49)],"CADRE",FAINT)
        tx((12,258),tr("01    FAÇADE SUR RUE","01    STREET ELEVATION"),10,SEA,BOLD,"left")
        tx((202,258),tr("02    COUPE LONGITUDINALE  A–A","02    LONGITUDINAL SECTION  A–A"),10,SEA,BOLD,"left")
        offset=self.number(self.x)
        tx((408,258),tr(f"Axe à {offset} mm du bord gauche vu depuis la rue",
                         f"Cut {offset} mm from left edge as viewed from street"),
           8,MUTED,REG,"right",limit=113)
        tx((12,36),tr("HYPOTHÈSES DE DESSIN","DRAWING ASSUMPTIONS"),8,WINE,BOLD,"left")
        tx((12,29),tr(f"Dalles de {self.slab} mm. Fenêtres de {WINDOW} mm sur allège de {SILL} mm. Portes de {DOOR} mm.",
                      f"Slabs {self.slab} mm. Windows {WINDOW} mm on {SILL} mm sills. Doors {DOOR} mm."),
           8,INK,REG,"left",limit=180)
        tx((12,23),tr("Menuiseries indicatives. Couverture, acrotères et protections à définir.",
                      "Indicative joinery. Roof, parapets and guards to be designed."),8,INK,REG,"left")
        tx((12,17),tr("La coupe traverse la première volée. Voir la coupe développée pour le retour.",
                      "Section through the first flight. See unfolded section for the return."),8,INK,REG,"left")
        tx((12,10),tr("Cotes en mm, niveaux en m depuis le RDC. À gauche de la coupe, brut sous dalle. Imprimer à 100 %.",
                      "Dimensions in mm, levels in m from ground floor. Left chain shows unfinished slab clearance. Print at 100%."),8,MUTED,REG,"left",limit=180)
        ground=self.stack[0]
        if ground.get("height_check"):
            tx((202,36),section_height.caption(ground,self.lang),9,WINE,BOLD,"left",limit=200)
            tx((202,29),section_height.datum(ground,self.lang),8,INK,REG,"left",limit=200)
        tx((202,23),tr("Vérifier les niveaux finis, les poutres et la structure. Hauteurs des baies à valider.",
                       "Check finished levels, beams and structure. Confirm opening heights."),8,INK,REG,"left")
        for i,(ink,label) in enumerate(((INK,tr("Éléments coupés","Cut elements")),
                                        (GLASS,tr("Vitrage","Glazing")),
                                        (STONE,tr("Escalier","Stair")))):
            x=202+47*i
            self.path(_rect(x,12,5,3),"LEGENDE",MUTED,.12,ink)
            tx((x+7,13.5),label,7.8,MUTED,REG,"left")
        # Graphic metre bar in paper space.
        x0 = 354
        n = max(1, int(48*k/1000))
        step=1000/k
        for j in range(n):
            self.path(_rect(x0+j*step,11,step,2.1),"ECHELLE",INK,.15,INK if not j%2 else WHITE)
        tx((x0,17),"0",7.5,MUTED)
        tx((x0+n*step,17),str(n)+" m",7.5,MUTED)

    def _bay(self, cut, level):
        hole = cut.hole
        a,_,b,_ = hole.shape.bounds
        w,h,z = b-a,hole.height,hole.z
        door = cut.kind == "door"
        layer="PORTES" if door else "FENETRES"
        self.path(_rect(a,z,w,h),"BAIES-"+layer,INK,.29,STONE if door else WHITE)
        # Thin frame and reflected glass are graphic symbols, not extra bays.
        pad=min(50,w*.1)
        if door:
            self.path(_rect(a+pad,z,w-2*pad,h-pad),layer,MUTED,.17,"#E9DFD0")
            source = next(o for o in level["openings"] if tuple(o["box"]) == hole.shape.bounds)
            if source.get("swing"):
                pull = b-pad*2 if source["swing"][0][0] < (a+b)/2 else a+pad*2
                self.path([(pull,z+h*.42),(pull,z+h*.57)],layer,INK,.42)
        else:
            self.path(_rect(a+pad,z+pad,w-2*pad,h-2*pad),layer,MUTED,.15,GLASS)
            if w>=1100:
                self.path(_rect(a+w/2-16,z+pad,32,h-2*pad),layer,MUTED,.12,WHITE)
            for fraction in (.17,.25):
                xx=a+w*fraction
                length=min(w*.15,h*.24)
                self.path([(xx,z+h*.58),(xx+length,z+h*.58+length)],"REFLETS","#98B6B9",.13)
            self.path([(a,z+pad),(b,z+pad)],layer,INK,.20)

    def _street(self):
        self.begin("street")
        k,w=self.k,self.w
        for i,name,z,_,hosts,_ in self.parts:
            p=self.stack[i]
            roof=i==len(self.stack)-1
            h=p["height_mm"]
            faces=list(_fronts(hosts))
            if not roof:
                # Check the complete street wall including its uncut end piers.
                intervals=[poly.bounds[::2] for poly in
                                 [Polygon(points) for points in p["geometry"]["walls"]]
                                 if poly.bounds[1]==0]
                intervals += [tuple(o["box"][::2]) for o in p["openings"]
                              if o["box"][1]==0 and o["kind"] in ("door","window")]
                cursor=0
                for left,right in sorted(intervals):
                    if left != cursor or right <= left:
                        raise ValueError("Gap or overlap at street opening")
                    cursor=right
                if cursor != w or len(faces)!=1 or faces[0][:3]!=(0,w,0):
                    raise ValueError("Unverified street facade")
            for a,b,depth,openings in faces:
                layer="FACADE" if not roof else "SUPERSTRUCTURE"
                self.path(_rect(a,z,b-a,h),layer,INK,.24,LIGHT if depth==0 else TINT)
                self.path(_rect(a,z+h-self.slab,b-a,self.slab),"BANDEAUX",MUTED,.13,"#E5DBCC")
                for op in openings:
                    self._bay(op,p)
            self._mark(z,name)
        self._mark(self.high,self.tr("Sommet","Top"))
        self.path([(-2*k,0),(w+2*k,0)],"SOL",INK,.46)
        self.dim(0,w,0,-10*k)
        for z,sign in ((-k,-1),(self.high+k,1)):
            self.path([(self.x,z),(self.x,z+3*k*sign)],"AXE",WINE,.32)
            self.text((self.x,z+6*k*sign),"A",8,WINE,BOLD,layer="AXE")

    def _mark(self,z,name):
        k=self.k
        self.path([(-24*k,z),(0,z)],"NIVEAUX",SEA,.16)
        self.path([(-4*k,z),(-5*k,z+1.55*k),(-3*k,z+1.55*k)],"NIVEAUX",SEA,.16,SEA)
        self.text((-24*k,z+3*k),name,7.7,MUTED,BOLD,"left",limit=18,layer="NIVEAUX")
        self.text((-24*k,z-3*k),self.level(z),8.5,WINE,BOLD,"left",layer="NIVEAUX")

    def _slice(self,part,layer,color,ink=INK):
        for a,b in _intervals(part.shape,self.axis):
            self.path(_rect(a,part.z,b-a,part.height),layer,ink,.23,color)

    def _section(self):
        self.begin("cut")
        k,d=self.k,self.d
        for i,name,z,_,hosts,stair in self.parts:
            p=self.stack[i]
            h=p["height_mm"]
            roof=i==len(self.parts)-1
            for c in p["cells"]:
                if c["role"]=="stairs":
                    continue
                intervals=list(_intervals(Polygon(c["polygon"]),self.axis))
                if intervals:
                    a,b=max(intervals,key=lambda span:span[1]-span[0])
                    if c["role"]!="terrace":
                        self.path(_rect(a,z,b-a,h-self.slab),"ESPACES",WHITE,.08,LIGHT)
                    if b-a>=14*k:
                        self.text(((a+b)/2,z+.42*(h-self.slab)),c["name"],8,MUTED,REG,
                                  layer="PIECES",limit=(b-a)/k-3)
            for host in hosts:
                color=MUTED if host.kind=="partition" else INK
                for part in host.parts():
                    self._slice(part,{"wall":"MURS","slab":"DALLES","partition":"CLOISONS"}[host.kind],color)
                for cut in host.cuts:
                    panel=cut.panel()
                    if panel:
                        self._slice(panel,"MENUISERIES",GLASS if cut.kind=="window" else STONE)
            for beam in p["level"].get("beams",()):
                if beam["x"]<=self.x<=beam["right"]:
                    self.path(_rect(beam["y"],z+h-beam["drop"],beam["top"]-beam["y"],beam["drop"]),
                              "POUTRES",INK,.18,INK)
            if stair:
                for tread in stair["flights"][0]:
                    self._slice(tread,"MARCHES",STONE)
                self._slice(stair["landing"],"REPOS",STONE)
                a,b=next(_intervals(stair["landing"].shape,self.axis))
                top=stair["landing"].z+stair["landing"].height
                self.text(((a+b)/2,top+4*k),self.level(top),7.4,SEA,BOLD,layer="NIVEAUX",
                          limit=(b-a)/k-1)
            if roof:
                # A roof-height allowance, not an IFC structural roof slab.
                spans=[span for c in p["cells"] if c["role"]!="terrace"
                       for span in _intervals(Polygon(c["polygon"]),self.axis)]
                start=min(a for a,b in spans)
                # Include the outermost wall crossed by the roof-level cut.
                start=min([start] + [a for host in hosts if host.kind != "slab"
                           for a,_ in _intervals(host.gross.shape,self.axis)])
                self.path(_rect(start,z+h-self.slab,d-start,self.slab),"LIMITE-HAUTE",MUTED,.21,TINT)
            if not roof:
                self.dim(z,z+h-self.slab,0,-5*k,True)
            self.dim(z,z+h,d,d+7*k,True)
        self.dim(0,self.high,d+7*k,d+15*k,True)
        self.dim(0,d,-self.slab,-10*k)
        for x,label in ((0,self.tr("Rue","Street")),(d,self.tr("Fond","Rear"))):
            self.text((x,-6*k),label,7.5,SEA,BOLD,"left" if not x else "right",layer="AXE")


def svg(stack,lang="fr"):
    out=_Svg("SMK / "+("Façade et coupe" if lang=="fr" else "Elevation and section"))
    _graphics(None,None,out,Building(stack,lang))
    return ET.tostring(out.root,encoding="unicode")


def pdf(stack,lang="fr"):
    out=BytesIO()
    page=_Vector(out)
    page.page.setTitle("SMK | "+("Façade et coupe" if lang=="fr" else "Elevation and section"))
    _graphics(None,None,page,Building(stack,lang))
    page.page.showPage()
    page.page.save()
    return out.getvalue()


def dxf(stack,lang="fr"):
    scene=Building(stack,lang)
    offset=scene.w+80*scene.k
    return exchange(scene,{"paper":(0,0),"street":(0,0),"cut":(offset,0)},VIEWS,
                    offset+scene.d,-15*scene.k,scene.high+12*scene.k)
