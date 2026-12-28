"""Developed section of the actual approved stacked L, in model mm."""
from io import BytesIO
from math import atan, degrees
from xml.etree import ElementTree as ET

from architecture_cad import step_labels
from corner_stair import coordinate
from stair_sheet import (_Scene, _rect, _graphics, exchange, _Svg, _Vector, INK,
                         MUTED, WINE, SEA, FAINT, TINT, BOLD, REG, TITLE)

VIEWS = {"cut": (11,30,219,254), "plan": (225,121,336,251)}


class Developed(_Scene):
    def __init__(self, stack, lang):
        self.spec, self.fr, self.items, self.view, self.scale = {}, lang=="fr", [], "paper", 1
        s=stack[0]["level"]["stairs"]
        review=coordinate([dict(p,level=dict(p["level"])) for p in stack],lang,
                          [b for p in stack for b in p["level"].get("beams",[])])
        import section_height
        section_height.verify(stack)
        high=stack[-1]["elevation_mm"]+stack[-1]["height_mm"]
        x,y,r,t=s["box"]
        span=s["run_mm"]+s["landing_mm"]+s["return_mm"]
        k=next(v for v in (50,60,65,75,80,90,100,125,150,200) if high/v<201 and span/v<119)
        f=next(v for v in (40,50,60,75,100) if (r-x)/v<80 and (t-y)/v<104)
        self.layout={"cut": (106-span/(2*k),147-high/(2*k),k),
                     "plan":(280-(r-x)/(2*f),186-(t-y)/(2*f),f)}
        tx,tr=self.text,self.tr
        tx((12,285),"SMK   /   STUDIO MADAJI KHAOULA",8,SEA,BOLD,"left")
        tx((12,273),tr("Escalier en L   /   Du rez-de-chaussée à la terrasse",
                       "L stair   /   Ground floor to roof terrace"),22,WINE,TITLE,"left")
        prefix = section_height.heading(stack[0], lang)
        tx((407,283),(prefix+"     /     " if prefix else "")+"R+"+str(len(stack)-2)+"     /     A3     /     mm",11,WINE,BOLD,"right")
        tx((407,275),tr("ÉTUDE PROVISOIRE","PRELIMINARY STUDY"),8,MUTED,BOLD,"right")
        for v in (267,25):
            self.path([(12,v),(408,v)],"CADRE",FAINT,.25)
        self.path([(221,259),(221,32)],"CADRE",FAINT)
        tx((12,260),tr("01    COUPE DÉVELOPPÉE","01    UNFOLDED SECTION")+f"     1/{k}",10,SEA,BOLD,"left")
        tx((227,260),tr("02    PLAN TYPE","02    TYPICAL PLAN")+f"     1/{f}",10,SEA,BOLD,"left")
        tx((340,245),tr("PAR ÉTAGE","PER STOREY"),8,SEA,BOLD,"left")
        h=s["floor_height_mm"]/s["risers"]
        specs=[(tr("Hauteurs","Risers"),str(s["risers"])+" × "+self.number(h,2)),
               (tr("Giron","Going"),self.number(s["going_mm"])),
               (tr("Largeur","Width"),self.number(s["flight_width_mm"])),
               (tr("Palier","Landing"),self.number(s["landing_mm"])),
               (tr("Pente","Pitch"),self.number(degrees(atan(h/s["going_mm"])),1)+"°"),
               ("2 h + g",self.number(2*h+s["going_mm"],1)),
               (tr("Dalle supposée","Slab assumed"),self.number(s["slab_mm"]))]
        for i,(name,value) in enumerate(specs):
            a=233-i*12
            tx((340,a),name,8,MUTED,REG,"left")
            tx((407,a),value,9,INK,BOLD,"right")
            self.path([(340,a-5),(407,a-5)],"CADRE",FAINT,.12)
        tx((340,143),tr("Escalier hors finitions","Stair before finishes"),8,MUTED,REG,"left")
        tx((340,133),self.number(review["clearance_mm"])+" mm",15,WINE,BOLD,"left")
        if stack[0].get("height_check"):
            tx((227,26.9),section_height.caption(stack[0],lang),8,WINE,BOLD,"left",limit=178)
            tx((12,30),section_height.datum(stack[0],lang),8,MUTED,REG,"left",limit=188)
        study=stack[0].get("clearance", {})
        low=study.get("lowest")
        if low:
            finish=study["finish_mm"]
            allowance=(str(finish)+" mm") if finish is not None else tr("non précisées","unspecified")
            tx((227,127),tr("Pièces de vie · minimum calculé ","Living spaces · lowest ")+str(low["free_mm"])+
               " mm   /   "+tr("Finitions ","Finishes ")+allowance,8,INK,BOLD,"left",limit=178)
            value=study["min_clear_mm"]
            tx((227,121),tr("Objectif du projet ","Project target ")+(str(value)+" mm" if value else tr("à confirmer","unconfirmed"))+
               tr("   /   Vérifier la structure et les retombées.","   /   Check beam drops and structure."),8,MUTED,REG,"left",limit=178)
        tx((227,114),tr("03    REPÈRES DE MONTÉE","03    ASCENT LEVELS"),10,SEA,BOLD,"left")
        land=next(step for step in s["steps"] if step["landing"])
        cols=[229,279,320,370]
        for i,label in enumerate([tr("Liaison","Link"),tr("Départ","Start"),tr("Repos","Half landing"),tr("Arrivée","Arrival")]):
            tx((cols[i],104),label,8,MUTED,BOLD,"left")
        for i,p in enumerate(stack[:-1]):
            z=p["elevation_mm"]
            y0=94-9*i
            self.path([(227,y0+5),(407,y0+5)],"CADRE",FAINT,.14)
            for j,word in enumerate([p["label"]+" / "+stack[i+1]["label"],self.level(z),
                                     self.level(z+land["z"]),self.level(z+p["height_mm"])]):
                tx((cols[j],y0),word,9,INK,BOLD if not j else REG,"left")
        tx((227,55),tr("POINTS À CONFIRMER","TO CONFIRM"),8,WINE,BOLD,"left")
        for i,line in enumerate([review["warning"].split(".")[0]+".",
            tr("Épaisseur indicative sous les marches et les dalles. Garde-corps schématiques.",
               "Indicative thickness under treads and floors. Schematic guards."),
            tr("Vérifier les appuis, les poutres et l’échappée sur la coupe structurelle.",
               "Check supports, beams and headroom against structural sections.")]):
            tx((227,47-6*i),line,8,INK,REG,"left",limit=178)
        tx((12,17),tr("Les deux volées à 90° sont dépliées sur la ligne de foulée. Le retour par le palier d’étage se lit en plan.",
                       "The 90° flights are unfolded along their walking line. See floor plans for the return path."),9,INK,REG,"left")
        tx((12,11),tr("Niveaux en mètres. Hauteurs arrondies pour la lecture. Impression A3 à 100 %.",
                       "Elevations in metres. Rounded display values. Print A3 at 100%."),8,MUTED,REG,"left")
        tx((408,14),"SMK     /     L–01",10,WINE,BOLD,"right")
        self.begin("plan")
        for key in ("stair_treads","stair_rails","stair_route"):
            for line in stack[1]["geometry"][key]:
                self.path([(a-x,b-y) for a,b in line],key.upper().replace("_","-"),
                          SEA if key=="stair_route" else INK,.22,SEA if line[0]==line[-1] else None)
        p=stack[1]["level"]["stairs"]["opening_polygon"]
        self.path([(a-x,b-y) for a,b in p+[p[0]]],"TREMIE",WINE,.35)
        for (a,b),num in step_labels(stack[1]):
            self.text((a-x,b-y),num,7,WINE,BOLD,layer="NUMEROS-ESCALIER")
        self.dim(0,r-x,t-y,t-y+7*f)
        self.dim(0,t-y,0,-7*f,True)
        self.begin("cut")
        slab=s["slab_mm"]
        for i,p in enumerate(stack):
            z=p["elevation_mm"]
            for a,b in ((-10*k,0),(span,span+10*k)):
                self.path(_rect(a,z-slab,b-a,slab),"DALLES",INK,.28,TINT)
            self.dim(z,z+p["height_mm"],-10*k,-19*k,True)
            if i==len(stack)-1:
                self.path(_rect(-10*k,high-slab,span+20*k,slab),"DALLES",INK,.3,TINT)
            else:
                trace=[(0,z)]
                rail=[]
                at=0
                for step in s["steps"]:
                    dz=z+step["z"]
                    end=at+(s["landing_mm"] if step["landing"] else s["going_mm"])
                    trace.extend([(at,dz),(end,dz)])
                    rail.append((at,dz))
                    if step["landing"]:
                        rail.append((end,dz))
                        tx(((at+end)/2,dz-7*k),self.level(dz),7.5,SEA,BOLD)
                    at=end
                trace.append((span,z+p["height_mm"]))
                rail.append(trace[-1])
                self.path(trace,"MARCHES",INK,.38)
                self.path([(a,b-slab) for a,b in rail],"SOUS-FACE",INK,.26)
                self.railing(rail,950)
            tx((span+13*k,z+3*k),p["label"],8,MUTED,BOLD,"left")
            tx((span+13*k,z-2.8*k),self.level(z),9,WINE,BOLD,"left")
            self.path([(span+10*k,z),(span+30*k,z)],"REPERES",SEA,.16)
        self.dim(0,high,-10*k,-29*k,True)
        for a,b in ((0,s["run_mm"]),(s["run_mm"],span-s["return_mm"]),(span-s["return_mm"],span)):
            self.dim(a,b,0,-8*k)


def svg(stack,lang):
    out=_Svg("SMK / L")
    _graphics(None,None,out,Developed(stack,lang))
    return ET.tostring(out.root,encoding="unicode")


def pdf(stack,lang):
    stream=BytesIO()
    sheet=_Vector(stream)
    sheet.page.setTitle("SMK | L")
    _graphics(None,None,sheet,Developed(stack,lang))
    sheet.page.showPage()
    sheet.page.save()
    return stream.getvalue()


def dxf(stack,lang):
    scene=Developed(stack,lang)
    return exchange(scene,{"paper":(0,0),"plan":(0,0),"cut":(20000,0)},VIEWS,
                    30000,-3000,stack[-1]["elevation_mm"]+stack[-1]["height_mm"]+2000)
