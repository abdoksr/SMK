"""A3 locating sheet for the Studio schedule. No new model dimensions."""
from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from architecture_files import REG,BOLD,TITLE
from studio_cartouche import INK, SOFT, RULE


def register_pdf(floors,report,revision,lang):
    fr=lang=="fr"
    tr=lambda f,b:f if fr else b
    buf=BytesIO()
    c=Canvas(buf,pagesize=(420*mm,297*mm),invariant=True)
    c.setTitle(tr("SMK / Cotes et surfaces","SMK / Dimensions and areas"))
    c.setAuthor("Studio Madaji Khaoula")
    accent="#994931"
    green="#225946"
    def area(n):
        s=f"{n:.2f}"
        return s.replace(".",",") if fr else s
    def box(x,y,w,h,tone):
        c.setFillColor(HexColor(tone))
        c.rect(x*mm,(297-y-h)*mm,w*mm,h*mm,fill=1,stroke=0)
    def label(x,y,s,size=11,face=REG,tone=INK,span=None,align="left"):
        s=str(s)
        width=stringWidth(s,face,1)
        if span:
            size=min(size,span*mm/max(.1,width))
        c.setFillColor(HexColor(tone))
        c.setFont(face,size)
        offset={"left":0,"right":1,"center":.5}[align]*width*size
        c.drawString(x*mm-offset,(297-y)*mm,s)
    for i,(p,f) in enumerate(zip(floors,report["floors"],strict=True)):
        check=f["measurements"]
        if check["faults"]:
            raise ValueError("Unverified dimensions")
        label(14,15,"SMK    /    STUDIO MADAJI KHAOULA",10,BOLD,SOFT)
        label(406,15,f"M   /   {i+1:02d}      ·      A3      ·      "+revision[:8].upper(),10,BOLD,SOFT,align="right")
        box(14,20,392,.2,RULE)
        label(14,35,tr("Cotes et surfaces","Dimensions and areas")+"   /   "+f["label"],25,TITLE)
        label(406,34,tr("Esquisse    /    Repérage sans échelle","Concept    /    Key plan, not to scale"),12,BOLD,accent,align="right")
        label(14,46,tr("Emprise intérieure des pièces et sens d’ouverture","Internal room footprints and door swings"),11,BOLD,SOFT)
        label(224,46,tr("Mesures intérieures en mm    /    Surfaces en m²","Internal spans in mm    /    Areas in m²"),11,BOLD,SOFT)
        w,h=round(p["width"]*1000),round(p["depth"]*1000)
        scale=min(193/w,156/h)
        lx=(235-scale*w)/2
        by=297-137-scale*h/2
        def xy(a,b):
            return ((lx+a*scale)*mm,(by+b*scale)*mm)
        def path(pts,tone=None,stroke=None,weight=.18):
            poly=c.beginPath()
            poly.moveTo(*xy(*pts[0]))
            for pt in pts[1:]:
                poly.lineTo(*xy(*pt))
            if tone:
                poly.close()
                c.setFillColor(HexColor(tone))
            if stroke:
                c.setLineWidth(weight*mm)
                c.setStrokeColor(HexColor(stroke))
            c.drawPath(poly,stroke=int(bool(stroke)),fill=int(bool(tone)))
        for cell in p["cells"]:
            fill={"corridor":"#F1E5D9","stairs":"#F2F1EE","bath":"#DCECE4","wc":"#DCECE4"}.get(cell["role"],"#F6F7F5")
            path(cell["polygon"],fill)
        for layer in ("walls","partitions"):
            for pts in p["geometry"][layer]:
                path(pts,INK)
        for layer in ("windows","doors","limits","stair_treads","stair_rails"):
            for pts in p["geometry"].get(layer,[]):
                path(pts,None,accent if layer=="doors" else SOFT,.26 if layer in ("windows","doors") else .15)
        for obj in p["objects"]:
            if obj["kind"] in ("shower","toilet","basin","bed","storage"):
                path([*obj["polygon"],obj["polygon"][0]],None,"#7F9E93")
        for cell in p["cells"]:
            a,b=xy(*cell["label"])
            c.setFillColor(HexColor(green))
            c.circle(a,b,3.8*mm,stroke=0,fill=1)
            label(a/mm,297-b/mm+1.15,f"{cell['number']:02d}",9,BOLD,"#FFFFFF",align="center")
        label(117,54,f"{w} × {h} mm",10,BOLD,SOFT,align="center")
        box(224,52,182,11,INK)
        for x,t in ((227,"N°"),(240,tr("Pièce","Room")),(311,"X"),(332,"Y"),(353,tr("Cible","Brief")),(378,tr("Plan","Plan")),(402,tr("Écart","Diff."))):
            label(x,59,t,10,BOLD,"#FFFFFF",align="left" if x<300 else "right")
        step=min(12,115/len(check["rooms"]))
        for j,r in enumerate(check["rooms"]):
            y=63+step*j
            if j%2==0:
                box(224,y,182,step,"#F1F4F1")
            y+=step*.64
            label(227,y,f"{r['cell']:02d}",10,BOLD,green)
            label(240,y,r["name"]+(" *" if r["irregular"] else ""),10.8,REG,INK,50)
            a=r["area_mm2"]/1e6
            explicit=not r["automatic"] and r["requested"] is not None
            delta=round(a,2)-r["requested"] if explicit else None
            for x,v in ((311,r["x_mm"]),(332,r["y_mm"]),(353,area(r["requested"]) if explicit else "—"),
                        (378,area(a)),(402,("+" if delta>0.00001 else "")+area(delta) if explicit else "—")):
                label(x,y,v,10.5,BOLD if x==378 else REG,INK,18,"right")
        box(224,181,182,.3,RULE)
        label(227,190,tr("Total hors escalier et trémie","Net total excluding stair and void"),11,BOLD)
        label(402,190,area(p["usable_area"])+" m²",12,BOLD,green,align="right")
        label(224,201,tr("X et Y mesurent les portées cotées du plan. * Pièce non rectangulaire.","X and Y follow the dimension lines. * Non-rectangular room."),10,REG,SOFT,180)
        label(224,209,tr("La surface suit le contour réel. Le tiret indique une surface automatique.","Area follows the polygon. A dash indicates an automatic area."),10,REG,SOFT,180)
        label(224,217,tr("Les écarts sont calculés avant le cumul des surfaces.","Room differences are shown before totals are calculated."),10,REG,SOFT,180)
        box(14,227,392,.3,RULE)
        label(14,239,tr("Vérifications du niveau","Storey review"),15,BOLD)
        label(224,239,tr("À relire avec l’agence","Review with the studio"),15,BOLD)
        label(14,249,tr(f"{check['count']} cotes contrôlées   /   {len(f['doors'])} portes   /   Couloir de {f['hall_mm']} mm",
                        f"{check['count']} dimensions checked   /   {len(f['doors'])} doors   /   {f['hall_mm']} mm hall"),11,BOLD,green,203)
        label(14,258,tr("Les gonds se lisent du côté poussant. Voir les baies et passages dans Revue.pdf.",
                        "Read hinges from the push side. See Revue.pdf for openings and clear widths."),10,REG,SOFT,203)
        points=[]
        if f["hall_mm"]<1200:
            points.append(tr("Couloir inférieur à 1,20 m. Revoir les surfaces.","Hall under 1.20 m. Reconsider area targets."))
        for w in f["wet"]:
            if not w["ok"]:
                points.append(w["door_tag"]+tr("    Implantation des sanitaires à reprendre.","    Review the fixture layout."))
        for door in f["doors"]:
            if not door["preferred"]:
                points.append(door["tag"]+tr("    Sens d’ouverture à arbitrer.","    Review swing direction."))
        if not points:
            points.append(tr("Vérifier l’intimité, la lumière et le confort de circulation.","Check privacy, daylight and ease of movement."))
        label(224,249,points[0],11,BOLD,accent,181)
        label(224,258,points[1] if len(points)==2 else tr("Voir les observations de la fiche de revue.","See the design review for details."),10,REG,SOFT,181)
        box(14,271,392,.25,RULE)
        label(14,281,tr("Plan de repérage uniquement. Pour l’impression cotée, utiliser Technique.pdf au format A3 à 100 %. Confirmer les dimensions avant exécution.",
                       "Key plan only. For dimensioned sheets, print Technique.pdf on A3 at 100%. Confirm dimensions before construction."),10,REG,SOFT,390)
        c.showPage()
    c.save()
    return buf.getvalue()
