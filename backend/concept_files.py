"""Vector output, in model space. Both views use the same bottom-left origin."""
from collections import defaultdict
from io import BytesIO
import re
from unicodedata import normalize

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

TINT = dict(living="#ECD8BA", private="#DDD5DE", service="#CFDED9",
            circulation="#EEE9E0", outdoor="#DCE4C9", other="#E1E2E7")


def lines(cells):
    # Merge touching and overlapping collinear edges. Internal walls are not
    # drawn twice where neighboring blocks have different subdivisions.
    segments = defaultdict(list)
    for c in cells:
        x, y, w, h = (c[k] for k in ("x", "y", "w", "h"))
        for axis, edge, low, high in (("X", y, x, x+w), ("X", y+h, x, x+w),
                                      ("Y", x, y, y+h), ("Y", x+w, y, y+h)):
            segments[axis, round(edge * 1000, 3)].append((round(low*1000, 3), round(high*1000, 3)))
    for (axis, fixed), ranges in sorted(segments.items()):
        merged = []
        for low, high in sorted(ranges):
            if merged and low <= merged[-1][1] + .001:
                merged[-1][1] = max(merged[-1][1], high)
            else:
                merged.append([low, high])
        for a, b in merged:
            yield (a, fixed, b, fixed) if axis == "X" else (fixed, a, fixed, b)


def ascii_label(value):
    # R12 ASCII labels. A stable number links non-Latin names to the room schedule.
    value = normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"[^-A-Za-z0-9 /.+()_=]", " ", value).strip()[:85]


def dxf(plan, project, lang):
    if plan.get("kind") == "studio":
        from studio_dxf import dxf as studio_dxf
        return studio_dxf(plan, project, lang)
    out = BytesIO()

    def put(*pairs):
        for code, value in zip(pairs[::2], pairs[1::2]):
            if isinstance(value, float):
                value = f"{value:.4f}"
            out.write(f"{code:3d}\r\n{value}\r\n".encode("ascii"))

    def text(x, y, size, label, layer):
        put(0, "TEXT", 8, layer, 10, x, 20, y, 30, 0, 40, size, 1, ascii_label(label), 7, "STANDARD")

    width, depth = plan["width"]*1000, plan["depth"]*1000
    put(0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009", 9, "$LUNITS", 70, 2,
        9, "$EXTMIN", 10, 0, 20, -width*.08, 30, 0, 9, "$EXTMAX", 10, width, 20, depth, 30, 0,
        0, "ENDSEC", 0, "SECTION", 2, "TABLES",
        0, "TABLE", 2, "LTYPE", 70, 1, 0, "LTYPE", 2, "CONTINUOUS", 70, 0, 3, "Solid", 72, 65, 73, 0, 40, 0,
        0, "ENDTAB", 0, "TABLE", 2, "LAYER", 70, 4)
    for layer, color in (("0", 7), ("SMK-ZONES", 7), ("SMK-NOMS", 3), ("SMK-ETUDE", 1)):
        put(0, "LAYER", 2, layer, 70, 0, 62, color, 6, "CONTINUOUS")
    put(0, "ENDTAB", 0, "TABLE", 2, "STYLE", 70, 1, 0, "STYLE", 2, "STANDARD",
        70, 0, 40, 0, 41, 1, 50, 0, 71, 0, 42, 2.5, 3, "txt", 4, "", 0, "ENDTAB",
        0, "ENDSEC", 0, "SECTION", 2, "BLOCKS", 0, "ENDSEC", 0, "SECTION", 2, "ENTITIES")
    for x, y, right, top in lines(plan["cells"]):
        put(0, "LINE", 8, "SMK-ZONES", 10, x, 20, y, 30, 0, 11, right, 21, top, 31, 0)
    for c in plan["cells"]:
        label = f"{c['number']:02d} {ascii_label(c['name'])}"
        size = min(c["w"]*810/max(12, len(label)), c["h"]*185, width/42)
        x, y = (c["x"]+.07*c["w"])*1000, (c["y"]+.5*c["h"])*1000
        text(x, y+.25*size, size, label, "SMK-NOMS")
        text(x, y-1.45*size, size*.8, f"{c['area']:g} m2", "SMK-NOMS")
    label = "ZONAGE INDICATIF - NON EXECUTOIRE" if lang == "fr" else "CONCEPT ONLY - NOT FOR CONSTRUCTION"
    text(0, -width*.029, width*.016, f"SMK / {label} / 1 UNIT = 1 mm", "SMK-ETUDE")
    text(0, -width*.054, width*.012, f"{width:g} x {depth:g} mm / {plan['area']:g} m2", "SMK-ETUDE")
    put(0, "ENDSEC", 0, "EOF")
    return out.getvalue()


def pdf(plan, project, lang):
    if plan.get("kind") == "studio":
        from studio_pdf import pdf as studio_pdf
        return studio_pdf(plan, project, lang)
    out = BytesIO()
    page = canvas.Canvas(out, pagesize=landscape(A4), invariant=1)
    page.setTitle("SMK | Étude de surfaces")
    page.setAuthor("Studio Madaji Khaoula")
    fr = lang == "fr"
    wine, gold, ink = "#451119", "#92632E", "#342D29"
    w, d = plan["width"], plan["depth"]
    scale = min(423/w, 355/d)
    left, bottom = 260-w*scale/2, 286-d*scale/2
    cells = plan["cells"]

    def label(x, y, s, size=10, color=ink, font="Helvetica", align="left", limit=None):
        value = " ".join(str(s).split())
        if limit and page.stringWidth(value, font, size) > limit:
            value = value[:140]
            while value and page.stringWidth(value+"...", font, size) > limit:
                value = value[:-1]
            value += "..."
        page.setFont(font, size)
        page.setFillColor(HexColor(color))
        {"left": page.drawString, "right": page.drawRightString, "center": page.drawCentredString}[align](x, y, value)

    for start in range(0, len(cells), 15):
        label(39, 551, "SMK     /     STUDIO MADAJI KHAOULA", 10, gold, "Helvetica-Bold")
        label(802, 551, "ÉTUDE DE SURFACES" if fr else "AREA STUDY", 10, wine, "Helvetica-Bold", "right")
        label(39, 515, project, 24, wine, "Times-Roman", limit=570)
        label(802, 515, f"{plan['area']:.2f} m²", 19, wine, "Times-Roman", "right")
        page.setStrokeColor(HexColor("#CFBDAB"))
        page.line(39, 497, 802, 497)
        page.line(39, 69, 802, 69)
        for c in cells:
            x, y = left+c["x"]*scale, bottom+c["y"]*scale
            a, b = scale*c["w"], scale*c["h"]
            page.setFillColor(HexColor(TINT[c["group"]]))
            page.rect(x, y, a, b, stroke=0, fill=1)
            size = min(14, a/1.65, b*.52)
            if size >= 4:
                label(x+a/2, y+b/2-size*.35, f"{c['number']:02d}", size, wine, "Helvetica-Bold", "center")
        page.setStrokeColor(HexColor(wine))
        page.setLineWidth(.85)
        for x, y, x2, y2 in lines(cells):
            page.line(left+x*scale/1000, bottom+y*scale/1000, left+x2*scale/1000, bottom+y2*scale/1000)
        label(260, 86, f"{w:.2f} m   ×   {d:.2f} m", 10, gold, "Helvetica-Bold", "center")
        label(501, 469, "ESPACES" if fr else "ROOMS", 9, gold, "Helvetica-Bold")
        label(799, 469, "SURFACE" if fr else "AREA", 9, gold, "Helvetica-Bold", "right")
        for pos, c in enumerate(cells[start:start+15]):
            y = 445-23*pos
            page.setFillColor(HexColor(TINT[c["group"]]))
            page.rect(501, y-2, 13, 12, stroke=0, fill=1)
            label(522, y, f"{c['number']:02d}", 9, wine, "Helvetica-Bold")
            label(545, y, c["name"], 10, limit=180)
            label(799, y, f"{c['area']:.2f} m²", 10, ink, "Helvetica", "right")
        label(501, 86, ("Dont extérieur" if fr else "Including outdoor space") + f"   {plan['outdoor']:.2f} m²", 10, gold)
        label(39, 46, "DOCUMENT DE TRAVAIL   /   À VÉRIFIER PAR KHAOULA" if fr else "DRAFT   /   FOR KHAOULA'S REVIEW",
              10, wine, "Helvetica-Bold")
        label(39, 30, "Schéma sans échelle d’impression. Hors murs. Accès, ouvertures et contraintes du site à étudier."
              if fr else "Diagram not to scale on paper. Walls excluded. Check access, openings and site constraints.", 9)
        label(800, 35, f"{page.getPageNumber()} / {(len(cells)+14)//15}", 10, gold, align="right")
        page.showPage()
    page.save()
    return out.getvalue()
