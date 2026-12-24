"""Vector A3 plan drawn from the same millimetre paths as the CAD export."""
from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


def pdf(plan, project, lang):
    fr = lang == "fr"

    def tr(a, b):
        return a if fr else b

    def area(value):
        val = f"{value:.2f}"
        return val.replace(".", ",") if fr else val

    def length(value):
        return f"{value:,.0f}".replace(",", " ")

    out = BytesIO()
    page = canvas.Canvas(out, pagesize=(420*mm, 297*mm), invariant=1)
    page.setAuthor("Studio Madaji Khaoula")
    page.setTitle(tr("SMK | Studio · Esquisse automatique", "SMK | Studio · Automated sketch"))
    page.setLineJoin(1)
    ink, wine, gold, soft, green = "#342E2D", "#561F2E", "#935F33", "#DCD2C6", "#365F5B"
    colors = dict(entry="#F8EDDB", bath="#E7F0ED", kitchen="#F3ECE6", living="#FCFAF6")
    regular, bold, title = "Helvetica", "Helvetica-Bold", "Times-Roman"

    def text(x, y, value, size=10, font=regular, color=ink, align="left", maxw=0, angle=0):
        value = " ".join(str(value).split())
        if maxw:
            while value and page.stringWidth(value, font, size) > maxw*mm:
                value = value[:-2] + "…" if len(value) > 2 else ""
        page.saveState()
        page.translate(x*mm, y*mm)
        page.rotate(angle)
        page.setFillColor(HexColor(color))
        page.setFont(font, size)
        {"left": page.drawString, "right": page.drawRightString, "center": page.drawCentredString}[align](0, 0, value)
        page.restoreState()

    def path(pts, color, weight=.2, fill=None):
        if fill:
            page.setFillColor(HexColor(fill))
        if color:
            page.setStrokeColor(HexColor(color))
        page.setLineWidth(weight*mm)
        p = page.beginPath()
        p.moveTo(pts[0][0]*mm, pts[0][1]*mm)
        for x, y in pts[1:]:
            p.lineTo(x*mm, y*mm)
        if fill:
            p.close()
        page.drawPath(p, stroke=bool(color), fill=bool(fill))

    def rule(x, right, y, color=soft, weight=.2):
        path([(x, y), (right, y)], color, weight)

    w, h = round(plan["width"]*1000), round(plan["depth"]*1000)
    scale = 25 if w <= 7000 and h <= 5000 else 50
    ox, oy = 164-w/(2*scale), 143-h/(2*scale)

    def pos(x, y):
        return ox+x/scale, oy+y/scale

    text(15, 281, "SMK     /     STUDIO MADAJI KHAOULA", 10, bold, gold)
    text(14.6, 268, tr("Studio  /  Esquisse automatique", "Studio  /  Automated sketch"), 25, title, wine)
    text(276, 280, project, 13, title, wine, "right", 105)
    text(276, 270, f"1/{scale}    ·    A3    ·    mm", 11, bold, ink, "right")
    text(295, 280, "N", 10, bold, wine, "center")
    path([(295, 278), (292, 267), (295, 270), (298, 267)], wine, .28, "#FFFFFF")
    path([(295, 278), (292, 267), (295, 270)], wine, .28, wine)
    text(317, 280, tr("SURFACE UTILE", "NET AREA"), 9.5, bold, gold)
    text(405, 269, area(plan["area"])+" m²", 25, title, wine, "right")
    rule(15, 405, 260, wine, .4)
    for cell in plan["cells"]:
        path([pos(*p) for p in cell["polygon"]], None, fill=colors[cell["role"]])
    for key, color, weight in (
        ("limits", gold, .18), ("walls", ink, .22), ("partitions", ink, .22),
        ("windows", green, .23), ("doors", wine, .35), ("fixtures", "#776555", .21),
        ("sanitary", green, .25),
    ):
        if key == "limits":
            page.setDash(1.6*mm, .95*mm)
        for pts in plan["geometry"][key]:
            fill = color if key in ("walls", "partitions") else "#FFFFFF" if pts[0] == pts[-1] else None
            path([pos(*p) for p in pts], color, weight, fill)
        page.setDash()
    for cell in plan["cells"]:
        x, y = pos(*cell["label"])
        if scale == 25:
            text(x, y+1, cell["name"], 11, bold, wine, "center", 39 if cell["role"] == "bath" else 50)
            text(x, y-4.6, area(cell["area"])+" m²", 9.8, regular, ink, "center")
        else:
            text(x, y-1, f'{cell["number"]:02d}', 10, bold, wine, "center")

    def dim(lo, hi, xy, vertical=False, direction=1, color=ink):
        start, end = (oy+lo/scale, oy+hi/scale) if vertical else (ox+lo/scale, ox+hi/scale)
        axis = xy+direction*7

        def point(t, offset):
            return (offset, t) if vertical else (t, offset)

        for t in (start, end):
            path([point(t, xy+direction*.6), point(t, axis+direction*1.1)], soft, .2)
            x, y = point(t, axis)
            path([(x-.87, y-.87), (x+.87, y+.87)], color, .24)
        path([point(start, axis), point(end, axis)], color, .19)
        x, y = point((start+end)/2, axis)
        text(x-1.4*vertical, y+1.35*(not vertical), length(hi-lo), 9.6, bold, color,
             "center", angle=90 if vertical else 0)

    dim(0, w, oy+h/scale, color=wine)
    dim(0, h, ox, True, -1, wine)
    south = plan["dimensions"][3]
    dim(south[1], south[2], oy, direction=-1, color=green)
    text(317, 246, tr("Programme", "Schedule"), 17, title, wine)
    for x, name, align in [(317, tr("Espace", "Room"), "left"), (385, tr("Demandé", "Target"), "right"),
                           (405, tr("Obtenu", "Drawn"), "right")]:
        text(x, 235, name, 9, bold, gold, align)
    for i, cell in enumerate(plan["cells"]):
        y = 224-10*i
        rule(317, 405, y+7)
        text(317, y, f'{cell["number"]:02d}', 9, bold, gold)
        text(324, y, cell["name"], 10, regular, ink, maxw=42)
        text(385, y, area(cell["requested"]), 10, regular, ink, "right")
        text(405, y, area(cell["area"]), 10, bold, wine, "right")
    rule(317, 405, 190, wine)
    text(317, 183, "Total (m²)", 10.5, bold)
    text(385, 183, area(plan["requested_area"]), 10.5, bold, ink, "right")
    text(405, 183, area(plan["area"]), 10.5, bold, wine, "right")
    text(317, 167, tr("Cotes de principe", "Nominal dimensions"), 16, title, wine)
    for i, (name, value) in enumerate([
        (tr("Murs extérieurs", "External walls"), plan["envelope"]["wall"]*1000),
        (tr("Cloisons", "Partitions"), plan["envelope"]["partition"]*1000),
        (tr("Passage d’entrée au nord", "North entrance clearance"), plan["entrance"]),
        (tr("Passage de la salle d’eau", "Bathroom clearance"), plan["door"]),
        (tr("Fenêtre au sud", "South window"), plan["south_window"]),
    ]):
        y = 155-9*i
        rule(317, 405, y+5.8)
        text(317, y, name)
        text(405, y, length(value)+" mm", 10, bold, green, "right")
    text(317, 102, tr("Hypothèses", "Assumptions"), 16, title, wine)
    details = [
        tr("La cuisine et l’entrée restent ouvertes.", "The kitchen and entrance are open."),
        tr("Les pointillés délimitent les surfaces.", "Dashed lines mark the limits of each area."),
        tr("Le seuil de la salle d’eau est exclu du calcul.", "The bathroom threshold is excluded."),
        tr("La porte coulisse du côté de l’entrée.", "The bathroom door slides on the entry side."),
        tr("Deux fenêtres hautes sont proposées au nord.", "Two high north windows are proposed."),
        tr("Le lit mesure 140 × 190 cm.", "Bed size is 140 × 190 cm."),
    ]
    for i, line in enumerate(details):
        text(317, 91-6.6*i, line, 9.9)
    rule(317, 405, 46)
    text(317, 39, tr("À VÉRIFIER PAR KHAOULA", "FOR KHAOULA’S REVIEW"), 9.2, bold, gold)
    text(317, 32, tr("Passages réels, percements et ventilation.", "Clearances, openings and ventilation."), 10)
    x0 = 154
    for n in range(4):
        x = x0+500*n/scale
        path([(x, 32), (x+500/scale, 32), (x+500/scale, 33.6), (x, 33.6)],
             ink, .15, ink if n % 2 == 0 else "#FFFFFF")
    for n in (0, 1, 2):
        text(x0+1000*n/scale, 27, str(n)+(" m" if n == 2 else ""), 8.5, regular, ink, "center")
    rule(15, 405, 21, wine, .3)
    text(15, 12, tr("SMK   /   ASSISTANT PLANS", "SMK   /   PLAN ASSISTANT"), 9.3, bold, wine)
    text(210, 12, tr("Esquisse préliminaire • Hors exécution", "Preliminary sketch • Not for construction"),
         10, regular, ink, "center")
    text(405, 12, tr("Impression à 100 % sans ajustement", "Print at 100% without scaling"),
         9.5, bold, wine, "right")
    page.showPage()
    page.save()
    return out.getvalue()
