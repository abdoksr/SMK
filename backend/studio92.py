"""One A3 review sheet, derived only from approved model geometry."""
from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from architecture_files import REG,BOLD,TITLE
from studio_cartouche import INK, SOFT, RULE


def review_pdf(report, revision, lang):
    data = BytesIO()
    c = Canvas(data, pagesize=(420*mm,297*mm), invariant=True)
    brown = "#994931"
    green = "#225946"
    tr = lambda a,b: a if lang=="fr" else b
    c.setTitle(tr("SMK / Revue de conception","SMK / Design review"))
    c.setAuthor("Studio Madaji Khaoula")

    def box(x,y,w,h,tone):
        c.setFillColor(HexColor(tone))
        c.rect(x*mm,(297-y-h)*mm,w*mm,h*mm,fill=1,stroke=0)

    def label(x,y,s,size=11,face=REG,tone=INK,span=None):
        s=str(s)
        if span:
            size=min(size,span*mm/max(.1,stringWidth(s,face,1)))
        c.setFillColor(HexColor(tone))
        c.setFont(face,size)
        c.drawString(x*mm,(297-y)*mm,s)

    statuses = {"attention":(tr("À revoir","Revisit"),brown),"review":(tr("Relecture","Review"),SOFT),
                "checked":(tr("Vérifié","Checked"),green)}
    label(14,15,"SMK    /    STUDIO MADAJI KHAOULA",10,BOLD,SOFT)
    label(333,15,"S   /   01      ·      A3      ·      "+revision[:8].upper(),10,BOLD,SOFT)
    box(14,20,392,.2,RULE)
    label(14,35,tr("Revue de conception","Design review"),27,TITLE)
    label(215,34,tr("Esquisse   /   Cibles internes   /   Hors exécution",
                    "Concept   /   Studio targets   /   Not for construction"),12,BOLD,brown)
    label(14,46,tr("L’agence valide les arbitrages. Les contrôles portent sur les éléments représentés.",
                   "The studio reviews design trade-offs. Checks refer to the modelled elements."),11,REG,SOFT)
    for i,check in enumerate(report["checks"]):
        y=51+10*i
        if not i%2:
            box(14,y,392,10,"#F1F4F1")
        label(18,y+6.6,str(i+1).zfill(2),10,BOLD,SOFT)
        label(32,y+6.6,check["title"],11,BOLD,span=51)
        status,tone=statuses[check["status"]]
        label(90,y+6.6,status,10.5,BOLD,tone)
        label(134,y+6.6,check["detail"],11,span=265)
    label(14,155,tr("Portes et pièces d’eau","Doors and bathrooms"),18,TITLE)
    label(133,155,tr("Gonds vus du côté poussant. Largeurs de baie et de passage libre en mm.",
                     "Hinges from the push side. Rough openings and clear widths in mm."),11,REG,SOFT)
    for i,f in enumerate(report["floors"]):
        x=14+i*132
        box(x,162,128,10,INK)
        for u,v in [(3,f["label"]),(37,tr("Gonds","Hinges")),(71,tr("Baie","Opening")),(103,tr("Libre","Clear"))]:
            label(x+u,168.5,v,10,BOLD,"#FFFFFF",span=24)
        step=min(8,67/max(len(f["doors"]),1))
        for k,d in enumerate(f["doors"]):
            y=172+step*(k+1)
            label(x+3,y-1.6,d["tag"],9.8,BOLD)
            label(x+37,y-1.6,tr("Gauche","Left") if d["hinge"]=="left" else tr("Droite","Right"),9.8)
            label(x+71,y-1.6,d["width_mm"],9.8)
            label(x+103,y-1.6,d["clear_mm"],9.8)
            box(x,y,128,.15,RULE)
        label(x+3,247,tr("Dégagement","Hall")+"   /   "+str(f["hall_mm"])+" mm",11,BOLD)
        for j,w in enumerate(f["wet"]):
            info=[w["door_tag"]]
            if w["wc_lateral"] is not None:
                info.append(tr("Dos WC ","WC back ")+tr({"E":"est","W":"ouest","S":"sud","N":"nord"}.get(w["wc_back"],"?"),w["wc_back"] or "?"))
            if w["shower_mm"]:
                info.append(tr("Douche ","Shower ")+" × ".join(map(str,w["shower_mm"])))
            label(x+3,255+j*7,"   /   ".join(info),10,BOLD,green if w["ok"] else brown,120)
    box(14,271,392,.22,RULE)
    label(14,281,tr("Les appuis, les vues depuis le seuil et les dégagements sont lus en plan. Confirmer appareils, évacuations, éclairage, accessibilité et conformité sur le projet.",
                     "Back walls, views from thresholds and clearances are read in plan. Confirm equipment, drainage, light, accessibility and compliance on site."),10,REG,SOFT,390)
    c.showPage()
    c.save()
    return data.getvalue()
