"""In-memory sketch exports. One model-space millimetre is one DXF unit.

PDF and DXF paper space share a print scale. PNG is for screen use.
The exporter receives reviewed geometry, never a project or the source prompt.
"""
from functools import lru_cache
from io import BytesIO
from math import hypot

import ezdxf
from ezdxf import units
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

import architecture_cad as cad
from export_validator import ExportValidationError, require_valid
from symbol_coverage import verify_symbols
from studio_dxf import _PATHS, _dimensions, _path, _text
from sheet_annotations import presentation as _presentation, visible_segments

INK, WINE, GOLD, SOFT, GREEN = "#342E2D", "#561F2E", "#935F33", "#DCD2C6", "#365F5B"
WHITE, PALE = "#FFFFFF", "#FBF8F4"
FILL = dict(stairs=WHITE, entry="#F8EDDB", bath="#E7F0ED", kitchen="#F3ECE6", living="#FCFAF6", wc="#E7F0ED",
            bedroom="#F2EDF0", master="#F2EDF0", corridor="#FAF3E8", private="#F2EDF0")
REG, BOLD, TITLE = "Helvetica", "Helvetica-Bold", "Times-Roman"


def _clean(value):
    return " ".join("".join(c if c.isprintable() else " " for c in str(value)).split())


def _area(value, lang):
    text = f"{value:.2f}"
    return text.replace(".", ",") if lang == "fr" else text


def _measured(cell):
    polygon = cell["polygon"]
    return abs(sum(x*v-y*u for (x, y), (u, v) in zip(polygon, polygon[1:]+polygon[:1]))) / 2_000_000


def _check(plan, lang="fr"):
    if plan.get("kind") not in ("architecture", "studio") or not plan.get("cells"):
        raise ValueError("Expected an architectural sketch")
    # Only consult the selected plan. The search log may describe rejected
    # alternatives, and historical plans predate the coordination log.
    tickets = [t for t in (plan.get("coordination") or {}).get("tickets", ())
               if t.get("severity") == "CRITICAL" and t.get("status") != "RESOLVED"]
    if tickets:
        issues = [dict(id=t.get("category"), location=t.get("location"), severity="critical",
                       message=t.get("description"), suggestion=t.get("proposed_action")) for t in tickets]
        raise ExportValidationError("plan", issues, tickets=tickets)
    if any(i["severity"] in ("critical", "blocked", "error", "blocking") for i in plan.get("issues", [])):
        raise ValueError("Resolve blocking findings before exporting")
    if plan.get("coordination"):
        issues = verify_symbols(plan, lang)
        if issues:
            raise ExportValidationError("plan", issues)
    for cell in plan["cells"]:
        measured = _measured(cell)
        if not (measured > 0 and abs(measured-cell["area"]) <= .005001):
            raise ValueError("Invalid room area")


def dxf(plan, lang="fr"):
    """Native DIMENSIONs, editable contours, unrounded polygon areas in XDATA."""
    _check(plan, lang)
    plan = _presentation(plan, lang)
    width, depth = (round(plan[k] * 1000, 6) for k in ("width", "depth"))
    doc = ezdxf.new("R2013", units=units.MM)
    doc.header["$LUNITS"], doc.header["$LUPREC"], doc.header["$MEASUREMENT"] = 2, 0, 1
    model = doc.modelspace()
    model.dxf.extmin = doc.header["$EXTMIN"] = (0, 0, 0)
    model.dxf.extmax = doc.header["$EXTMAX"] = (width, depth, 0)
    doc.header["$LIMMIN"], doc.header["$LIMMAX"] = (0, 0), (width, depth)
    doc.set_modelspace_vport(height=max(depth, width * .75)*1.25, center=(width/2, depth/2))
    doc.appids.new("SMK")
    doc.styles.new("SMK-Arial", dxfattribs={"font": "arial.ttf"})
    doc.layers.add("SMK-TEXTES", color=7, lineweight=18)
    doc.layers.add("SMK-COTES", color=124, lineweight=13)
    doc.layers.add("SMK-SURFACES", color=3, lineweight=13).off()
    doc.linetypes.add("SMK-DASH", pattern=[140, 75, -65], description="Open boundaries")
    scale = cad.denominator(width, depth)
    cad.model_layers(doc, plan, _PATHS)
    for cell in plan["cells"]:
        name = _clean(cell["name"])
        contour = _path(model, "SMK-SURFACES", cell["polygon"], closed=True)
        contour.set_xdata("SMK", [(1000, name), (1040, _measured(cell)), (1000, "m²")])
        note = cell["annotation"]
        if note["leader"]:
            _path(model, "SMK-TEXTES", note["leader"])
            model.add_circle(note["leader"][0], .55*scale, dxfattribs={"layer": "SMK-TEXTES"})
        if note["number"]:
            _text(model, *note["number"], f'{cell["number"]:02d}', scale*2, scale*6)
        for x, y, text, pt in note["lines"]:
            _text(model, x, y, text, pt/mm*.70*scale, float("inf"), rotation=90 if note["vertical"] else 0)
    _dimensions(doc, model, plan["dimensions"], scale, plan["offsets"])
    # Each dimension owns its anonymous display block. Trim linework only,
    # preserving the editable native dimensions and their exact measurements.
    for dim in model.query("DIMENSION"):
        block = doc.blocks.get(dim.dxf.geometry)
        for line in list(block.query("LINE")):
            a, b = tuple(line.dxf.start)[:2], tuple(line.dxf.end)[:2]
            fragments = visible_segments(a, b, plan["stroke_mask"])
            if fragments == [(a, b)]:
                continue
            for start, stop in fragments:
                part = line.copy()
                part.dxf.start, part.dxf.end = start, stop
                block.add_entity(part)
            block.delete_entity(line)
    cad.layout(doc, plan, lang, _area)
    return cad.checked_bytes(doc, plan, lang)


class _Vector:
    def __init__(self, stream):
        self.page = canvas.Canvas(stream, pagesize=(420*mm, 297*mm), invariant=1)
        self.page.setAuthor("Studio Madaji Khaoula")
        self.page.setTitle("SMK | Esquisse 2D")
        self.page.setLineJoin(1)

    def path(self, points, stroke=INK, weight=.2, fill=None):
        page = self.page
        if stroke:
            page.setStrokeColor(HexColor(stroke))
            page.setLineWidth(weight*mm)
        if fill:
            page.setFillColor(HexColor(fill))
        p = page.beginPath()
        for i, (x, y) in enumerate(points):
            (p.lineTo if i else p.moveTo)(x*mm, y*mm)
        if fill:
            p.close()
        page.drawPath(p, stroke=bool(stroke), fill=bool(fill))

    def label(self, x, y, value, size, font, color, align, vertical):
        page = self.page
        page.saveState()
        page.translate(x*mm, y*mm)
        if vertical:
            page.rotate(90)
        page.setFillColor(HexColor(color))
        page.setFont(font, size)
        method = {"left": page.drawString, "right": page.drawRightString, "center": page.drawCentredString}
        method[align](0, -size*.34, value)
        page.restoreState()


@lru_cache(maxsize=32)
def _font(face, size):
    filename = {REG: "DejaVuSans", BOLD: "DejaVuSans-Bold", TITLE: "DejaVuSerif"}[face]
    try:
        return ImageFont.truetype(filename+".ttf", size)
    except OSError:
        return ImageFont.load_default(size)


class _Raster:
    """A3 aspect ratio. Pixel coordinates have their origin at the top left."""
    scale = 6

    def __init__(self):
        self.image = Image.new("RGB", (420*self.scale, 297*self.scale), WHITE)
        self.draw = ImageDraw.Draw(self.image)

    def point(self, x, y):
        return round(x*self.scale), round((297-y)*self.scale)

    def path(self, points, stroke=INK, weight=.2, fill=None):
        coords = [self.point(*p) for p in points]
        if fill:
            self.draw.polygon(coords, fill=fill)
            coords.append(coords[0])
        if stroke:
            self.draw.line(coords, stroke, width=max(1, round(weight*self.scale)), joint="curve")

    def label(self, x, y, value, size, font, color, align, vertical):
        font = _font(font, round(.93*size*self.scale/mm))
        p = self.point(x, y)
        if not vertical:
            anchor = {"left": "lm", "center": "mm", "right": "rm"}[align]
            self.draw.text(p, value, font=font, anchor=anchor, fill=color)
            return
        mask = Image.new("L", (round(font.getlength(value))+6, font.size*2))
        ImageDraw.Draw(mask).text((mask.width/2, mask.height/2), value, font=font, anchor="mm", fill=255)
        mask = mask.transpose(Image.Transpose.ROTATE_90)
        self.image.paste(color, (p[0]-mask.width//2, p[1]-mask.height//2,
                                 p[0]-mask.width//2+mask.width, p[1]-mask.height//2+mask.height), mask)


def _sheet(sheet, plan, lang):
    """All paper coordinates in mm, all model coordinates in mm, text sizes in pt."""
    def tr(fr, en):
        return fr if lang == "fr" else en

    def label(x, y, value, size=10, font=REG, color=INK, align="left", limit=None, vertical=False):
        value = _clean(value)
        if limit and stringWidth(value, font, size) > limit*mm:
            while value and stringWidth(value+"…", font, size) > limit*mm:
                value = value[:-1]
            value += "…"
        sheet.label(x, y, value, size, font, color, align, vertical)

    def box(x, y, w, h, color):
        sheet.path([(x, y), (x+w, y), (x+w, y+h), (x, y+h)], None, fill=color)

    def rule(x, end, y, color=SOFT, weight=.2):
        sheet.path([(x, y), (end, y)], color, weight)

    w, h = (round(plan[k]*1000, 6) for k in ("width", "depth"))
    scale = cad.denominator(w, h)
    ox, oy = 158-w/(2*scale), 145-h/(2*scale)

    def pos(x, y):
        return ox+x/scale, oy+y/scale

    label(15, 282, "SMK     /     STUDIO MADAJI KHAOULA", 10, BOLD, GOLD)
    label(14.6, 271, cad.title(plan, lang), 25, TITLE, WINE)
    caption = tr("PLAN COTÉ", "DIMENSIONED PLAN")
    if plan.get("revision"):
        caption += "   ·   " + cad.revision(plan)
    label(275, 280, caption, 9, BOLD, GOLD, "right")
    label(275, 271, f"1/{scale}    ·    A3    ·    mm" if isinstance(sheet, _Vector)
          else tr("Aperçu    ·    mm", "Preview    ·    mm"), 11, BOLD, INK, "right")
    guide = plan.get("_guide", {})
    if not guide.get("street"):
        label(294, 282, "N", 10, BOLD, WINE, "center")
        sheet.path([(294, 278), (291, 267), (294, 270), (297, 267)], WINE, .28, WHITE)
        sheet.path([(294, 278), (291, 267), (294, 270)], WINE, .28, WINE)
    else:
        label(158, 145-h/(2*scale)-6, guide["street"], 9, BOLD, GREEN, "center")
    label(317, 281, tr("AVEC PATIO", "WITH PATIO") if plan.get("courtyard") else tr("SURFACE UTILE", "NET AREA"), 9.5, BOLD, GOLD)
    label(405, 271, _area(plan.get("usable_area", plan["area"]), lang)+" m²", 25, TITLE, WINE, "right")
    rule(15, 405, 260, WINE, .4)

    court = guide.get("court")
    if court:
        sheet.path([pos(*p) for p in court["outline"]], GREEN, .16, "#F1F6F1")
        for x, y, value in court["lines"]:
            label(*pos(x, y), value, 9, BOLD, GREEN, "center", limit=court["width"]/scale)
    for cell in plan["cells"]:
        shade = FILL.get(cell["role"], FILL.get(cell.get("group"), PALE))
        sheet.path([pos(*p) for p in cell["polygon"]], None, fill=shade)
    for key, color, weight in (
        ("limits", GOLD, .18), ("walls", INK, .19), ("partitions", INK, .19),
        ("windows", GREEN, .24), ("doors", WINE, .32), ("fixtures", "#776555", .21),
        ("sanitary", GREEN, .25), ("stair_treads", "#4A4642", .19),
        ("stair_rails", INK, .32), ("stair_route", "#171615", .38),
    ):
        for pts in plan["geometry"].get(key, ()):
            points = [pos(*p) for p in pts]
            if key == "limits":
                for (x, y), (u, v) in zip(points, points[1:]):
                    n = max(1, round(hypot(u-x, v-y)/2.5))
                    for i in range(n):
                        sheet.path([(x+(u-x)*a/n, y+(v-y)*a/n) for a in (i, i+.60)], color, weight)
            else:
                fill = None
                if key in ("walls", "partitions"):
                    fill = color
                elif pts[0] == pts[-1]:
                    fill = color if key == "stair_route" else WHITE
                sheet.path(points, color, weight, fill)

    for (x,y), num in cad.step_labels(plan):
        label(*pos(x,y),num,6.3,BOLD,WINE,"center")
    # Place the overall pair outside the footprint. Interior labels use the
    # same crossing-aware shift as the native dimension entities in the DXF.
    dimensions = plan["dimensions"]
    for index, rec in enumerate(dimensions):
        vertical, lo, hi, axis, ref = rec
        outer = (lo == 0 and hi == (h if vertical else w))
        if outer:
            axis, ref = (-7*scale, 0) if vertical else (h+7*scale, h)
        color = WINE if outer else GREEN
        tick = .85 if outer else .55

        def point(t, offset):
            return pos(offset, t) if vertical else pos(t, offset)

        def model(t, across):
            return (across, t) if vertical else (t, across)

        def draw(a, b, ink, weight):
            for start, end in visible_segments(a, b, plan["stroke_mask"]):
                sheet.path([pos(*start), pos(*end)], ink, weight)

        for value in (lo, hi):
            if axis != ref:
                draw(model(value, ref), model(value, axis), SOFT, .16)
            x, y = model(value, axis)
            draw((x-tick*scale, y-tick*scale), (x+tick*scale, y+tick*scale), color, .2)
        shift = 0 if outer else plan["offsets"][index]
        centre = (lo+hi)/2+shift
        draw(model(min(lo, centre), axis), model(max(hi, centre), axis), color, .16)
        x, y = point(centre, axis)
        value, size = f"{abs(hi-lo):,.0f}".replace(",", " "), 9.7 if outer else 7.4
        tw, th = stringWidth(value, BOLD, size)/mm+1.4, size/mm+1
        if vertical:
            tw, th = th, tw
        box(x-tw/2, y-th/2, tw, th, WHITE)
        label(x, y, value, size, BOLD, color, "center", vertical=vertical)
    for cell in plan["cells"]:
        note = cell["annotation"]
        if note["leader"]:
            start, end = (pos(*p) for p in note["leader"])
            sheet.path([start, end], WHITE, .64)
            sheet.path([start, end], WINE, .25)
            box(start[0]-.5, start[1]-.5, 1, 1, WINE)
        if note["number"]:
            x, y = pos(*note["number"])
            box(x-2.8, y-2.35, 5.6, 4.7, WINE)
            label(x, y, f'{cell["number"]:02d}', 8.3, BOLD, WHITE, "center")
        for i, (x, y, text, pt) in enumerate(note["lines"]):
            last = i == len(note["lines"])-1
            label(*pos(x, y), text, pt, REG if last else BOLD, INK if last else WINE, "center",
                  vertical=note["vertical"])

    cells = plan["cells"]
    label(311, 248, tr("Programme", "Schedule"), 17, TITLE, WINE)
    label(405, 248, "m²", 10, BOLD, GOLD, "right")
    compact = len(cells) > 13
    per_column = (len(cells)+1)//2 if compact else len(cells)
    row = min(10, (100 if plan.get("level") or plan.get("courtyard") else 110)/per_column)
    for col in range(2 if compact else 1):
        left, right = (311+49*col, 356+49*col) if compact else (311, 405)
        target = right-(12 if compact else 19)
        size = 7 if compact else 9.4
        label(left, 237, tr("Espace", "Room"), size, BOLD, GOLD)
        label(target, 237, tr("Prévu" if compact else "Demandé", "Target"), size, BOLD, GOLD, "right")
        label(right, 237, tr("Obtenu", "Drawn"), size, BOLD, GOLD, "right")
        for i, cell in enumerate(cells[col*per_column:(col+1)*per_column]):
            y = 227-i*row
            rule(left, right, y+row*.52)
            label(left, y, f'{cell["number"]:02d}', size, BOLD, GOLD)
            label(left+(5 if compact else 8), y, cell["name"], size, REG, INK, limit=15 if compact else 46)
            label(target, y, "—" if cell.get("automatic") else _area(cell["requested"], lang), size, REG, INK, "right")
            label(right, y, _area(cell["area"], lang), size, BOLD, WINE, "right")
    y = 227-row*per_column
    rule(311, 405, y+4, WINE)
    if plan.get("level"):
        label(311, y-2, guide.get("total_label", tr("Avec escalier", "With stairs")), 10, BOLD)
    else:
        label(311, y-2, tr("Total avec patio", "With patio") if plan.get("courtyard") else tr("Total utile", "Net total"), 10, BOLD)
    label(386, y-2, "—" if any(c.get("automatic") for c in cells) else _area(plan["requested_area"], lang), 10, BOLD, INK, "right")
    label(405, y-2, _area(plan["area"], lang), 10, BOLD, WINE, "right")
    if plan.get("courtyard"):
        y -= 8
        label(311, y-2, tr("Intérieur hors patio", "Indoor area"), 9, BOLD)
        label(405, y-2, _area(plan["indoor_area"], lang), 9, BOLD, WINE, "right")
    y -= 17
    label(311, y, tr("Hypothèses", "Assumptions"), 15, TITLE, WINE)
    wall, partition = (round(plan["envelope"][k]*1000) for k in ("wall", "partition"))
    doors = [o["clear"] for o in plan.get("openings", ()) if o["kind"] == "door"]
    clear = min(doors) if doors else plan.get("door")
    details = [tr(f"Murs de {wall} mm et cloisons de {partition} mm.",
                  f"{wall} mm outer walls and {partition} mm partitions."),
               tr("Les pointillés délimitent les espaces ouverts.", "Dashed lines separate open spaces."),
               tr("Surfaces mesurées au nu intérieur des murs.", "Areas measured inside finished walls.")]
    if plan.get("level"):
        details.extend(cad.stairs_note(plan["level"], lang))
    if clear:
        details.append(tr(f"Passage libre minimal dessiné de {clear:g} mm.", f"Minimum drawn door clearance of {clear:g} mm."))
    details.extend(cad.fitting_notes(plan, lang))
    details.extend(guide.get("notes", ()))
    # Keep the last baseline at least 6 mm above the footer rule. The
    # limitations heading, its three lines and optional review count follow.
    reserved = 21 + 6 + 12 + 3*7 + (9 if plan.get("issues") else 0)
    step = min(7, (y-reserved)/len(details))
    for detail in details:
        y -= step
        label(311, y, detail, 9.5)
    y -= 12
    label(311, y, tr("Limites", "Limitations"), 15, TITLE, WINE)
    for detail in [tr("Mobilier et équipements indicatifs.", "Indicative furniture and fixtures."),
                   tr("Structure et réseaux à étudier.", "Structure and services require further design."),
                   tr("Conformité réglementaire à vérifier.", "Regulatory compliance requires verification.")]:
        y -= 7
        label(311, y, detail, 9.5)
    if plan.get("issues"):
        label(311, y-9, tr("Points à revoir dans SMK", "Items to review in SMK") + f' ({len(plan["issues"])})',
              9, BOLD, GOLD)
    x0 = 158-1000/scale
    for n in range(4):
        x = x0+500*n/scale
        sheet.path([(x, 31), (x+500/scale, 31), (x+500/scale, 32.6), (x, 32.6)],
                   INK, .15, INK if n % 2 == 0 else WHITE)
    for n in (0, 1, 2):
        label(x0+1000*n/scale, 27, str(n)+(" m" if n == 2 else ""), 8.5, REG, INK, "center")
    rule(15, 405, 21, WINE, .3)
    label(15, 12, tr("SMK   /   ASSISTANT PLANS", "SMK   /   PLAN ASSISTANT"), 9.3, BOLD, WINE)
    label(210, 12, tr("Esquisse préliminaire • Hors exécution", "Preliminary sketch • Not for construction"),
          10, REG, INK, "center")
    label(405, 12, tr("Impression à 100 % sans ajustement", "Print at 100% without scaling")
          if isinstance(sheet, _Vector) else tr("Image sans échelle", "Image not to scale"), 9.5, BOLD, WINE, "right")


def pdf(plan, lang="fr"):
    _check(plan, lang)
    out = BytesIO()
    sheet = _Vector(out)
    plan = _presentation(plan, lang)
    _sheet(sheet, plan, lang)
    sheet.page.showPage()
    sheet.page.save()
    return require_valid(plan, out.getvalue(), "pdf", lang)


def png(plan, lang="fr"):
    _check(plan, lang)
    out = BytesIO()
    sheet = _Raster()
    _sheet(sheet, _presentation(plan, lang), lang)
    sheet.image.save(out, "PNG")
    return out.getvalue()
