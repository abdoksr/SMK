"""Vector profiles for the rectangular, checked R+1 and R+2 exchange.

Scene coordinates and dimensions are model mm. Looking east puts north on
the left. Looking north puts west on the left. No decorative overlays.
"""
from io import BytesIO

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely import LineString, Polygon, get_parts

from architecture_engine import digest
from architecture_files import _Vector, BOLD, REG, TITLE
from paper84 import Sheet
from studio_cartouche import INK, SOFT, RULE, TEAL


CLAY = "#99452E"
SAND, IVORY = "#F5F1E9", "#FFFEFB"
GLASS, TIMBER = "#B3D0D0", "#AF6C48"
CUT, SLAB, STAIR = "#223D42", "#31615E", "#BE633A"
PANELS = ("window", "door")


def project(floors, scene, view):
    """Match the initial planes in studio_sheets._references and levelVolume.js."""
    ground = floors[0]
    env = ground["envelope"]
    w, d, wall = (round(env[k]*1000) for k in ("width", "depth", "wall"))
    stair = ground["level"]["stairs"]
    offset = {"A": round(stair["box"][0]+stair["flight_width_mm"]/2),
              "B": (d+1)//2, "N": d, "S": 0}[view]
    section = view in ("A", "B")
    span = d if view == "A" else w
    faces = []
    for p in scene["elements"]:
        poly = Polygon(p["polygon"])
        if not poly.equals(poly.envelope):
            raise ValueError("Non-rectangular component")
        x, y, r, t = poly.bounds
        a, b, l, u = (x,r,y,t) if view == "A" else (y,t,x,r)
        if view == "N":
            a, b = d-b, d-a
        if section:
            if b <= offset:
                continue
        elif p["kind"] not in PANELS or a < 0 or b > wall:
            continue
        if view in ("A", "N"):
            l, u = span-u, span-l
        faces.append(dict(l=l, r=u, z=p["z"], h=p["height"], depth=a, cut=section and a<offset,
                          kind=p["kind"], index=p["index"], tag=p.get("tag")))
    # Back-to-front orthographic projection. Section faces always win.
    faces.sort(key=lambda f:(f["cut"], -f["depth"]))
    # A tag belongs only to a fully exposed panel seen face-on. Touching
    # edges are harmless. Never show a label through a nearer solid.
    for i, face in enumerate(faces):
        if face["kind"] not in PANELS or face["cut"] or face["r"]-face["l"]<500:
            continue
        face["exposed"] = not any(
            p["r"] > face["l"] and p["l"] < face["r"]
            and p["z"] < face["z"]+face["h"] and p["z"]+p["h"] > face["z"]
            for p in faces[i+1:])
    rooms = []
    if section:
        axis = 1 if view == "A" else 0
        line = LineString([(offset,0),(offset,d)] if axis else [(0,offset),(w,offset)])
        for p in floors:
            for cell in p["cells"]:
                room = Polygon(cell["polygon"])
                for seg in get_parts(line.intersection(room)):
                    if seg.length <= 0 or not room.contains(seg.interpolate(.5, normalized=True)):
                        continue
                    l, r = seg.bounds[axis], seg.bounds[axis+2]
                    if axis:
                        l, r = span-r, span-l
                    rooms.append((p["level"]["index"], l, r, cell))
    top = lambda kind: max(p["z"]+p["height"] for p in scene["elements"] if p["kind"] == kind)
    return dict(view=view, section=section, offset=offset, span=span, rooms=rooms, faces=faces,
                crown=top("parapet"), roof=top("roof"), arase=top("wall"), width=w, depth=d)


class Profile(Sheet):
    def locator(self, data, scene):
        """True ground-storey plan at 1 m, plus the retained side and direction."""
        view, offset = data["view"], data["offset"]
        w, d = data["width"], data["depth"]
        k = next(k for k in (150,200,250,300,400,500) if w/k<=78 and d/k<=63)
        ox, oy = 355-w/(2*k), 204-d/(2*k)
        x, y = lambda n: ox+n/k, lambda n: oy+n/k
        self.tx(305,244,self.tr("Repérage au RDC", "Ground floor key"),12,BOLD,TEAL)
        self.tx(405,244,f"1/{k}",10,BOLD,TEAL,"right")
        self.box(ox,oy,w/k,d/k,SAND)
        if data["section"]:
            a, b = (offset,0) if view=="A" else (0,offset)
            self.box(x(a),y(b),(w-a)/k,(d-b)/k,"#DFECE6")
        for e in scene["elements"]:
            if e["index"]!=0 or not e["z"] <= 1000 < e["z"]+e["height"]:
                continue
            if e["kind"] not in ("wall","partition","window","door"):
                continue
            a,b,u,v = Polygon(e["polygon"]).bounds
            self.box(x(a),y(b),(u-a)/k,(v-b)/k,TEAL if e["kind"] in PANELS else INK)
        for e in scene["elements"]:
            if e["index"]==0 and e["kind"]=="stair":
                a,b,u,v = Polygon(e["polygon"]).bounds
                self.box(x(a),y(b),(u-a)/k,(v-b)/k,None,SOFT,.13)
        self.path([(401,222),(401,231)],INK,.3)
        self.path([(399.6,227.5),(401,231.7),(402.4,227.5)],None,0,INK)
        self.tx(401,235,"N",9,BOLD,INK,"center")
        if view=="A":
            a,b = (x(offset),oy-4),(x(offset),y(d)+4)
            vx,vy = 1,0
        else:
            z = y(offset)+{"N":3.4,"S":-3.4,"B":0}[view]
            a,b = (ox-4,z),(x(w)+4,z)
            vx,vy = 0,(-1 if view=="N" else 1)
        self.path([a,b],CLAY,.44,None, data["section"])
        for u,v in (a,b):
            self.path([(u-vy*1.35,v+vx*1.35),(u+vx*3.2,v+vy*3.2),(u+vy*1.35,v-vx*1.35)],None,0,CLAY)
        loc = {"A":self.tr("X depuis l’ouest","X from west"),
               "B":self.tr("Y depuis le sud","Y from south"),
               "N":self.tr("Depuis le nord   /   Est à gauche","From north   /   East at left"),
               "S":self.tr("Depuis le sud   /   Ouest à gauche","From south   /   West at left")}[view]
        self.tx(355,161,loc+(f"   ·   {offset} mm" if data["section"] else ""),10,BOLD,CLAY,"center")

    def section(self, floors, data):
        x, y, k = self.x, self.y, self.k
        for f in data["faces"]:
            kind, cut = f["kind"], f["cut"]
            a,b = x(f["l"]), y(f["z"])
            w,h = (f["r"]-f["l"])/k, f["h"]/k
            if cut:
                fill = {"stair":STAIR,"slab":SLAB,"roof":SLAB,"door":TIMBER,"window":GLASS}.get(kind,CUT)
                self.box(a,b,w,h,fill,INK,.32)
                if kind in ("slab","roof"):
                    # Fine diagonal poche stays inside each cut prism.
                    i = .4
                    while i+h < w:
                        self.path([(a+i,b+.2),(a+i+h-.4,b+h-.2)],"#80A39A",.10)
                        i += 2.8
            elif kind in PANELS:
                self.box(a,b,w,h,GLASS if kind=="window" else "#D8C0A2",SOFT,.18)
                if w>5:
                    self.box(a+.75,b+.75,w-1.5,h-1.5,None,IVORY,.19)
                    if f.get("exposed"):
                        size = min(9, (w-2)*mm/stringWidth(f["tag"],BOLD,1))
                        if size>=7.4:
                            self.tx(a+w/2,b+h*.65,f["tag"],size,BOLD,INK,"center")
            elif kind=="stair":
                self.box(a,b,w,h,"#EECDB1","#906854",.21)
            else:
                self.box(a,b,w,h,SAND if kind=="partition" else "#EBE7DE")
        # Read the landing level from the spanning solid, not from a
        # hypothetical slope. The second flight is beyond the cut.
        if data["view"]=="A":
            for f in data["faces"]:
                stairs = floors[f["index"]]["level"]["stairs"]
                if not (f["cut"] and f["kind"]=="stair" and
                        f["r"]-f["l"] == stairs["landing_mm"]):
                    continue
                z = f["z"]+f["h"]
                mid = x((f["l"]+f["r"])/2)
                self.path([(mid-1.2,y(z)+2.4),(mid,y(z)),(mid+1.2,y(z)+2.4)],None,0,CLAY)
                self.tx(mid,y(z)+5.4,f"+{z:g}",8.6,BOLD,CLAY,"center")
        # Identify rooms only when the cut intersects their interior. Use
        # their sheet numbers when the full label cannot fit the interval.
        for idx,l,r,c in data["rooms"]:
            if c["role"]=="stairs":
                continue
            z = floors[idx]["level"]["elevation_mm"]
            elev = z+floors[idx]["level"]["stairs"]["floor_height_mm"]-545
            a,b = x((l+r)/2), y(elev)
            no = f'{c["number"]:02d}'
            for val in (no+"   "+c["name"], no):
                width = stringWidth(val,BOLD,9.3)/mm
                if width+3.5 <= (r-l)/k:
                    self.tx(a,b,val,9.3,BOLD,INK,"center")
                    break
        # Interior floor-to-soffit. A room with an open stairwell
        # cannot support this dimension. Skip obstructed or small strips.
        if data["view"]=="A":
            for i,plan in enumerate(floors):
                spans = [(r-l,l,r) for idx,l,r,c in data["rooms"]
                         if idx==i and c["role"]!="stairs" and r-l>=1800]
                if not spans:
                    continue
                _,l,r = max(spans)
                lo = plan["level"]["elevation_mm"]
                soffits = [f["z"] for f in data["faces"] if f["cut"] and
                           f["kind"] in ("slab","roof") and f["z"]>lo and
                           f["l"]<=l+200 and f["r"]>=l+450]
                if not soffits:
                    continue
                hi = min(soffits)
                if hi > lo+plan["level"]["stairs"]["floor_height_mm"]:
                    continue
                a = x(l)+5.5
                self.path([(a,y(lo)),(a,y(hi))],TEAL,.18)
                for b in (y(lo),y(hi)):
                    self.path([(a-.85,b-.85),(a+.85,b+.85)],TEAL,.32)
                self.tx(a+2.2,(y(lo)+y(hi))/2,f"{hi-lo:g}",9,BOLD,TEAL,"center",True)
        # One chain across room interiors, independent from the overall
        # dimension, avoids counting an imaginary partition at open plans.
        for idx,l,r,c in data["rooms"]:
            if idx==0 and c["role"]!="stairs" and (r-l)/k >= 13:
                self.dim(x(l),x(r),y(0)-10,y(-200),r-l)

    def elevation(self, floors, data):
        x,y,k = self.x,self.y,self.k
        span, crown = data["span"],data["crown"]
        self.box(x(0),y(0),span/k,crown/k,"#E5B19B",INK,.39)
        self.box(x(0),y(data["roof"]),span/k,(crown-data["roof"])/k,"#DA9A81",INK,.26)
        for f in floors[1:]:
            b = y(f["level"]["elevation_mm"])
            self.path([(x(0),b),(x(span),b)],"#AF6A51",.13,None,True)
        for f in data["faces"]:
            a,b = x(f["l"]),y(f["z"])
            w,h = (f["r"]-f["l"])/k, f["h"]/k
            door = f["kind"]=="door"
            self.box(a,b,w,h,TIMBER if door else GLASS,INK,.32)
            self.path([(a,b),(a+1,b),(a+1,b+h-1),(a+w,b+h-1),(a+w,b+h),(a,b+h)],None,0,INK)
            self.box(a+1.6,b+1.1,w-2.5,h-2.8,None,INK,.18)
            if not door:
                for q in (0,1.3):
                    self.path([(a+w*.63+q,b+h*.61),(a+w*.63+q+2,b+h*.61+3)],IVORY,.22)
            size = min(9, (w-1.1)*mm/stringWidth(f["tag"],BOLD,1))
            self.tx(a+w/2,b+h+3.3,f["tag"],size,BOLD,INK,"center")
            self.tx(a+w/2,b+h*.33,str(round(f["r"]-f["l"])),9.5,BOLD,INK,"center")
        # Set out ground floor centres from the same origin as the schedule.
        pts = [0]+sorted((f["l"]+f["r"])/2 for f in data["faces"] if f["index"]==0)+[span]
        for l,r in zip(pts,pts[1:]):
            if (r-l)/k>=13:
                self.dim(x(l),x(r),y(0)-10,y(0),r-l)

    def side(self, floors, data):
        tr, tx = self.tr, self.tx
        self.path([(305,153),(406,153)],TEAL,.32)
        if data["section"]:
            stair = floors[0]["level"]["stairs"]
            tx(305,143,tr("Lecture de la coupe","Reading the section"),13,TITLE,TEAL)
            items = [(CUT,tr("Mur ou cloison en coupe","Cut wall or partition")),
                     (SLAB,tr("Dalle en coupe","Cut slab")),
                     (STAIR,tr("Marche ou palier en coupe","Cut tread or landing")),
                     ("#EECDB1",tr("Volée en arrière-plan","Flight beyond"))]
            if data["view"]=="B":
                items[2] = ("#D8C0A2",tr("Porte en arrière-plan","Door beyond"))
            for i,(ink,label) in enumerate(items):
                self.box(305,130-i*8,9,4,ink)
                tx(318,132-i*8,label,9.6)
            self.path([(305,99),(406,99)],RULE)
            tx(305,89,tr("Escalier   /   par étage","Stair   /   per storey"),13,TITLE,TEAL)
            rise = f'{stair["floor_height_mm"]/stair["risers"]:.1f}'
            for i,(label,value) in enumerate((
                    (tr("Hauteurs","Risers"),str(stair["risers"])+" × "+tr(rise.replace(".",","),rise)),
                    (tr("Giron","Going"),stair["going_mm"]),
                    (tr("Largeur de volée","Flight width"),stair["flight_width_mm"]),
                    (tr("Palier intermédiaire","Half landing"),stair["landing_mm"]))):
                tx(305,78-8*i,label,9.6)
                tx(406,78-8*i,f"{value} mm",9.6,BOLD,INK,"right")
            if data["view"]=="B" and not any(i==0 for i,_,_,_ in data["rooms"]):
                # Half-depth may coincide with a partition. Never silently
                # move B–B away from the arrows on the approved plan.
                tx(305,39,tr("Aucune pièce traversée au RDC.","No ground floor room intersected."),9.2,BOLD,CLAY)
                hall = next((c for c in floors[0]["cells"] if c["role"]=="corridor"), None)
                if hall:
                    axis = round(Polygon(hall["polygon"]).representative_point().y)
                    tx(305,32,tr("Dégagement en 3D","3D corridor view")+f"   /   Y = {axis} mm",9.2,REG,SOFT)
            else:
                tx(305,39,tr("Numéros des pièces selon Planches.pdf.","Room numbers refer to Planches.pdf."),9.2,REG,SOFT)
                tx(305,32,tr("Chaîne basse sur les pièces du RDC.","Lower chain across ground floor rooms."),9.2,REG,SOFT)
        else:
            tx(305,143,tr("Implantation des baies","Opening positions"),13,TITLE,TEAL)
            rows = sorted(data["faces"],key=lambda f:(f["index"],f["l"]))
            for i,row in enumerate([[tr("Repère","Tag"),tr("Axe","Centre"),tr("L × H","W × H"),tr("Seuil","Base")]]+[
                [f["tag"], f'{(f["r"]+f["l"])/2:g}', f'{f["r"]-f["l"]:g} × {f["h"]:g}',
                 str(f["z"]-floors[f["index"]]["level"]["elevation_mm"])] for f in rows]):
                yy = 132-i*min(8.8,79/max(len(rows),1))
                if i%2:
                    self.box(304,yy-3.2,102,6.4,SAND)
                for col,(xx,val) in enumerate(zip((305,346,382,405),row)):
                    tx(xx,yy,tr(val.replace(".",","),val),8.9,BOLD if not col or not i else REG,
                       TEAL if not i else INK,"right" if col else "left")
            tx(305,40,tr("Axes depuis la gauche de cette élévation.","Centres from the left of this elevation."),9.2,REG,SOFT)
            tx(305,33,tr("Seuil ou allège depuis le sol du niveau.","Base or sill above the storey floor."),9.2,REG,SOFT)

    def draw(self, floors, scene, data, index, rev):
        tr, tx = self.tr, self.tx
        view, span, crown = data["view"], data["span"], data["crown"]
        k = self.k = next(s for s in (50,75,100,125,150,200,250) if span<=212*s and crown<=192*s)
        self.x = x = lambda u: 148+(u-span/2)/k
        self.y = y = lambda z: 145+(z-crown/2)/k
        heading = {"A":tr("Coupe A–A   /   Vers l’est","Section A–A   /   Looking east"),
                   "B":tr("Coupe B–B   /   Vers le nord","Section B–B   /   Looking north"),
                   "N":tr("Façade nord","North elevation"), "S":tr("Façade sud","South elevation")}[view]
        tx(14,280,"SMK   /   STUDIO MADAJI KHAOULA",9.2,BOLD,TEAL)
        tx(14,265,heading,24,TITLE)
        tx(406,280,f"V   /   {index:02d}    ·    A3    ·    {rev}",10,BOLD,INK,"right")
        tx(406,265,tr("Esquisse   /   Hors exécution","Concept   /   Not for construction"),10,BOLD,TEAL,"right")
        self.path([(14,254),(406,254)],RULE)
        self.path([(295,31),(295,246)],RULE)
        self.locator(data,scene)
        self.side(floors,data)
        if data["section"]:
            self.section(floors,data)
        else:
            self.elevation(floors,data)
        self.dim(x(0),x(span),y(0)-20,y(-200) if data["section"] else y(0),span)
        self.dim(y(0),y(crown),x(0)-19,x(0),crown,True)
        levels = [(p["level"]["label"],p["level"]["elevation_mm"]) for p in floors]
        levels.append((tr("Toit","Roof"),data["roof"]))
        for (_,l),(_,u) in zip(levels,levels[1:]):
            self.dim(y(l),y(u),x(0)-9,x(0),u-l,True)
        for name,z in levels+[(tr("Acrotère","Parapet"),crown)]:
            a,b = x(span),y(z)
            self.path([(a+.5,b),(a+33,b)],TEAL,.17)
            self.path([(a+1,b+2.6),(a+3,b),(a+5,b+2.6)],None,0,TEAL)
            tx(a+6,b+2.3,name,8.4,BOLD,TEAL)
            tx(a+33,b+2.3,f"+{z:g}",8.9,BOLD,INK,"right")
        self.path([(14,23),(406,23)],RULE)
        tx(406,16,tr("Arase","Wall top"),8.7,REG,SOFT,"right")
        tx(406,10,f'+{data["arase"]:g}',9,BOLD,INK,"right")
        tx(14,16,tr("Cotes et niveaux en mm   ·   Origine au sol du RDC   ·   Imprimer en A3 à 100 %.",
                    "Dimensions and levels in mm   ·   Ground floor datum   ·   Print at 100% on A3."),9.6,BOLD,TEAL)
        note = tr("Structure, garde-corps et échappée à vérifier. Les marches sont schématiques.",
                  "Verify structure, guardrails and headroom. Steps are schematic.") if data["section"] else tr(
                  "Façade sans décor. Teintes indicatives. Chaîne basse sur les axes des baies du RDC.",
                  "No decorative overlays. Indicative colours. Lower chain to ground floor opening centres.")
        tx(14,10,note,9.5,REG,SOFT)
        tx(295,13,f"1/{k}",12,BOLD,TEAL,"right")
        for i in range(4):
            self.box(310+1000*i/k,10,1000/k,2.2,INK if i%2==0 else IVORY,INK,.18)
        for i in (0,2,4):
            tx(310+1000*i/k,16,str(i)+(" m" if i==4 else ""),8.8,BOLD,INK,"center")
        self.out.page.showPage()


def pdf(floors, lang, scene):
    buf = BytesIO()
    out = _Vector(buf)
    sheet = Profile(out,lang)
    out.page.setTitle("SMK / "+sheet.tr("Coupes et façades","Sections and elevations"))
    rev = digest(floors)[:8].upper()
    for i,view in enumerate(("A","B","N","S"),1):
        sheet.draw(floors,scene,project(floors,scene,view),i,rev)
    out.page.save()
    return buf.getvalue()
