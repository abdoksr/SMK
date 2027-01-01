"""SMK A3 layout for regular floor plans. All paper coordinates are in mm."""
from base64 import b64encode
from datetime import datetime
from zoneinfo import ZoneInfo
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from architecture_files import _Vector, _area, _clean, REG, BOLD, TITLE

TEAL, INK, SOFT, RULE = "#4D6972", "#243B41", "#51656C", "#C9D0CB"
LOGO = Path(__file__).with_name("logo-smk.png")


@lru_cache(maxsize=1)
def _logo_uri():
    return "data:image/png;base64," + b64encode(LOGO.read_bytes()).decode("ascii")


def _logo(out):
    if isinstance(out, _Vector):
        out.page.drawImage(str(LOGO), 296*mm, 255*mm, 34*mm, 20.59*mm, mask="auto")
    else:
        ET.SubElement(out.root, "image", x="296", y="21.41", width="34", height="20.59",
                      href=_logo_uri())


def panel(d, out):
    """Shared SVG and print furniture. Titles and totals come from the approved model."""
    from studio_sheets import rectangle, metres, WALL, PART
    tr, p = d.tr, d.plan
    level = p.get("level") or {}
    idx = level.get("index", 0)
    label = level.get("label") or p.get("label") or tr("Plain-pied", "Single storey")
    title = (tr("Rez-de-chaussée", "Ground floor"), tr("Premier étage", "First floor"),
             tr("Deuxième étage", "Second floor"))[idx] if level and 0 <= idx < 3 else label
    z = level.get("elevation_mm", p.get("elevation_mm"))
    left, right = 296, 396

    def tx(x, y, text, size=10, font=REG, color=INK, align="left", limit=100):
        text = _clean(text)
        size = min(size, limit*mm/max(.01, stringWidth(text, font, 1)))
        out.label(x, y, text, size, font, color, align, False)

    def heading(y, name):
        tx(left, y, name, 8.9, BOLD, TEAL)

    def divider(y, ink=RULE, width=.17):
        out.path([(left,y),(right,y)], ink, width)

    def fill(x, y, w, h, ink):
        out.path(rectangle(x, y, w, h), None, 0, ink)

    fill(283,10,126,277,"#F6F4EF")
    fill(294,253,38,24.6,TEAL)
    _logo(out)
    from sheet_finish import PETROL, COPPER
    accent=PETROL if d.colour else COPPER
    fill(283,286.2,126,.8,accent)
    tx(right,271,tr("ÉTUDE DE NIVEAU","FLOOR STUDY"),9.4,BOLD,INK,"right",59)
    tx(right,262,tr("Cotes en mètres","Dimensions in metres"),9.6,REG,TEAL,"right",59)
    if level.get("stairs",{}).get("box"):
        tx(right,256,tr("Coupes initiales A et B","Default cuts A and B"),8.5,REG,TEAL,"right",59)
    divider(247)
    heading(238,tr("PLAN MEUBLÉ","FURNISHED PLAN") if d.colour else tr("PLAN COTÉ","DIMENSIONED PLAN"))
    if z is not None:
        elevation = ("+" if z >= 0 else "") + metres(z,d.fr) + " m"
        tx(right,238,label+"   /   "+elevation,9.5,BOLD,TEAL,"right",50)
    tx(left,224,title,25,TITLE)
    inside = [(c,poly) for c,poly in d.rooms if c["role"] not in {"stairs","terrace","court"}]
    outside = [(c,poly) for c,poly in d.rooms if c["role"] in {"stairs","terrace","court"}]
    total = sum(poly.area for c,poly in inside)/1e6
    tx(left,211,tr("Surface utile","Net floor area"),10.4,REG,SOFT)
    tx(right,211,_area(total,d.lang)+" m²",16,BOLD,INK,"right")
    divider(202,TEAL,.26)
    heading(194,tr("PIÈCES","ROOMS"))
    tx(right,194,"m²",9,BOLD,TEAL,"right")
    rooms = inside + outside
    pitch = min(8.8, 71/max(1,len(rooms)))
    for i,(cell,poly) in enumerate(rooms):
        y = 190-(i+.5)*pitch
        size = min(10.2,pitch*1.62)
        omit = i >= len(inside)
        suffix = tr(" (hors total)"," (excluded)") if omit else ""
        ink = SOFT if omit else INK
        badge=min(pitch*.72,5.6)
        fill(left,y-badge/2,badge,badge,"#D8E4E2" if not omit else "#E6E3DD")
        tx(left+badge*.5,y,f"{cell['number']:02d}",min(size,8.6),BOLD,PETROL,"center",badge-.5)
        tx(left+9,y,cell["name"]+suffix,size,REG,ink,limit=69)
        tx(right,y,_area(poly.area/1e6,d.lang),size,REG,ink,"right",20)
        divider(y-.5*pitch)
    divider(112,TEAL,.25)
    heading(104,tr("LECTURE DU PLAN","DRAWING KEY"))
    for j,(key,role,ink) in enumerate([
            ("wall",tr("Mur extérieur","Exterior wall"),WALL),
            ("partition",tr("Cloison","Partition"),PART)]):
        y = 95-j*7.1
        height = 2.5 if not j else 1.24
        fill(left,y-height/2,9,height,ink)
        value = (p.get("envelope") or {}).get(key)
        suffix = f"  ·  {value*100:g} cm" if value else ""
        tx(left+13,y,role+suffix,9.6)
    for j in range(4):
        a = left+j*2.45
        out.path([(a,80.8),(a+1.4,80.8)],TEAL,.25)
    tx(left+13,80.8,tr("Débattement ou limite ouverte","Door swing or open boundary"),9.5)
    if d.callouts:
        tx(left,73.5,tr("Au tableau uniquement · ","Schedule only · ")+", ".join(d.callouts),8.4,REG,SOFT)
    elif p.get("openings"):
        doors=sum(o["kind"]=="door" for o in p["openings"])
        windows=sum(o["kind"]=="window" for o in p["openings"])
        tx(left,72.4,tr("Portes","Doors")+f"  {doors}     /     "+tr("Fenêtres","Windows")+f"  {windows}",9.4,BOLD,accent)
    divider(65,TEAL,.25)
    stair = level.get("stairs")
    if stair:
        heading(57,tr("ESCALIER","STAIRCASE"))
        width = metres(stair["flight_width_mm"],d.fr)
        tx(left,49,tr("Largeur de volée","Flight width")+"  ·  "+width+" m",9.6)
        rise = _area(stair["floor_height_mm"]/stair["risers"]/10,d.lang)
        going = _area(stair["going_mm"]/10,d.lang)
        tx(left,42,str(stair["risers"])+tr(" hauteurs de "," risers of ")+rise+
           " cm  ·  "+tr("giron ","going ")+going+" cm",9.5)
    else:
        heading(57,tr("ENVELOPPE","FOOTPRINT"))
        tx(left,49,metres(d.w,d.fr)+" × "+metres(d.h,d.fr)+" m",10)
        if p.get("via_living"):
            tx(left,42,tr("Exception – accès par le séjour","Exception – access through living room"),9.5,BOLD)
    if stair and stair.get("box"):
        tx(left,36,tr(f"P = porte   ·   F = fenêtre   ·   préfixe IFC N{idx}-",f"P = door   ·   F = window   ·   IFC prefix N{idx}-"),8.5,REG,SOFT)
    divider(32)
    heading(24,tr("ESQUISSE","SKETCH"))
    tx(right,24,tr("Hors exécution","Not for construction"),9.4,BOLD,TEAL,"right")
    from architecture_engine import digest
    revision = digest([p.get(field) for field in ("geometry", "cells", "openings", "level")])[:8].upper()
    tx(left,16,tr("Indice  ","Revision  ")+revision,8.5,BOLD,INK)
    tx(right,16,datetime.now(ZoneInfo("Africa/Casablanca")).date().isoformat(),8.5,REG,SOFT,"right")
    tx(14,279,"SMK   /   STUDIO MADAJI KHAOULA",9.1,BOLD)
    fill(113,275.6,58,6.8,accent)
    tx(142,279,tr("Présentation","Presentation") if d.colour else tr("Technique","Technical"),
       10,BOLD,"#FFFFFF","center",55)
    tx(272,279,("M" if d.colour else "C")+f"   /   {idx+1:02d}",9,BOLD,INK,"right")
    for y in (271.5,22.3):
        out.path([(14,y),(272,y)],RULE,.18)
    # The north arrow stays in the header, outside all dimension chains.
    x,y = 238,278
    tx(x-5,y+1,"N",8.4,BOLD,INK,"center")
    out.path([(x,y+5),(x-2.2,y-4),(x,y-2),(x+2.2,y-4),(x,y+5)],INK,.2)
    out.path([(x,y+5),(x-2.2,y-4),(x,y-2)],None,0,INK)
    unit = max(1, round(d.scale/50))
    step = 1000*unit/d.scale
    if step > 21:
        unit,step = unit/2,step/2
    for j in range(5):
        x = 15+j*step
        if j < 4:
            out.path(rectangle(x,11.5,step,1.45),INK,.15,"#FFFFFF" if j%2 else INK)
        text = f"{j*unit:g}"
        tx(x,16,(text.replace(".",",") if d.fr else text)+(" m" if j==4 else ""),8,REG,SOFT,"center")
    tx(105,14.3,f"1/{d.scale}",11.5,BOLD)
    tx(129,14.3,tr("A3 à 100 %","A3 at 100%"),9.5,REG,TEAL)
    note = (tr("Mobilier et revêtements indicatifs","Indicative furniture and finishes") if d.colour else
            tr("Cotes brutes en m · finitions à confirmer","Rough sizes in m · confirm finishes"))
    tx(272,14.3,note,9.5,REG,SOFT,"right",94)
