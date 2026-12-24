"""In-memory sketch exports. One model-space millimetre is one DXF unit.

A3 and PNG use the same drawing routine. Only the PDF has a print scale.
The exporter receives reviewed geometry, never a project or the source prompt.
"""
from functools import lru_cache
from io import BytesIO, StringIO
from math import hypot

import ezdxf
from ezdxf import units
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from shapely import LineString, Point, Polygon, box, get_parts, union_all
from shapely.ops import polylabel

from studio_dxf import _PATHS, _dimensions, _path, _text, _text_offset

INK, WINE, GOLD, SOFT, GREEN = "#342E2D", "#561F2E", "#935F33", "#DCD2C6", "#365F5B"
WHITE, PALE = "#FFFFFF", "#FBF8F4"
FILL = dict(entry="#F8EDDB", bath="#E7F0ED", kitchen="#F3ECE6", living="#FCFAF6", wc="#E7F0ED",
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


def _check(plan):
    if plan.get("kind") not in ("architecture", "studio") or not plan.get("cells"):
        raise ValueError("Expected an architectural sketch")
    if any(i["severity"] in ("critical", "blocked", "error", "blocking") for i in plan.get("issues", [])):
        raise ValueError("Resolve blocking findings before exporting")
    for cell in plan["cells"]:
        measured = _measured(cell)
        if not (measured > 0 and abs(measured-cell["area"]) <= .005001):
            raise ValueError("Invalid room area")


def _spaced_dimensions(plan):
    """Avoid collisions in the dimension text, retaining its witness points."""
    layout = list(plan["dimensions"])
    placed = list(layout[:2])
    # Native CAD text has no reliable opaque background in third-party viewers.
    # Plan the annotation space around the drawn symbols, including door arcs.
    lines = union_all([LineString(pts) for layer in ("windows", "sanitary", "fixtures", "doors")
                       for pts in plan["geometry"].get(layer, ())])
    for i in sorted(range(2, len(layout)), key=lambda j: abs(layout[j][2]-layout[j][1])):
        v, lo, hi, axis, witness = layout[i]
        mid = (lo+hi)/2
        across = plan["width" if v else "depth"]*1000
        direction = 1 if axis >= witness else -1
        choices = []
        for shift in (0, 300, -300, 600, -600, 900, -900, 1200, -1200):
            line = axis+direction*shift
            if line < 90 or line > across-90 or (v and shift < 0):
                continue
            overlap = any(v == other and abs(line-at) < 240 and min(end, hi) > max(start, lo)
                          for other, start, end, at, _ in placed)
            bounds = (box(line-80, mid-160, line+80, mid+160) if v else
                      box(mid-160, line-80, mid+160, line+80))
            cost = 10000*overlap + 2000*lines.intersects(bounds) + abs(shift) + 200*(shift < 0)
            choices.append((cost, line))
            if not cost:
                break
        if choices:
            layout[i] = (v, lo, hi, min(choices)[1], witness)
        placed.append(layout[i])
    return layout


def _presentation(plan):
    """Find space for annotations without moving walls, openings or objects."""
    dimensions = _spaced_dimensions(plan)
    blockers = [Polygon(o["polygon"]) for o in plan.get("objects", ())]
    blockers.extend(Polygon(o["swing"]) for o in plan.get("openings", ()) if o.get("swing"))
    for v, lo, hi, axis, _ in dimensions:
        blockers.append(box(axis-35, lo, axis+35, hi) if v else box(lo, axis-35, hi, axis+35))
    mask = union_all(blockers)
    cells = []
    for c in plan["cells"]:
        floor = Polygon(c["polygon"]).difference(mask)
        x, y = c["label"]
        if not floor.covers(box(x-170, y-150, x+170, y+150)):
            # A shifted centre near the original anchor is preferable to a
            # leader line crossing a bathroom or a narrow circulation zone.
            fits = [piece for piece in get_parts(floor) if piece.area > 0]
            if fits:
                pick = max((polylabel(piece, tolerance=24) for piece in fits),
                           key=lambda p: p.distance(floor.boundary) - .04*p.distance(Point(x, y)))
                x, y = round(pick.x), round(pick.y)
        cells.append(dict(c, label=(x, y)))
    return dict(plan, cells=cells, dimensions=dimensions)


def dxf(plan, lang="fr"):
    """Native DIMENSIONs, editable contours, unrounded polygon areas in XDATA."""
    _check(plan)
    plan = _presentation(plan)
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
    for key, suffix, color, weight in _PATHS:
        layer = "SMK-" + suffix
        doc.layers.add(layer, color=color, lineweight=weight,
                       linetype="SMK-DASH" if key == "limits" else "Continuous")
        for points in plan["geometry"].get(key, ()):
            _path(model, layer, points, closed=key in ("walls", "partitions"))
    for cell in plan["cells"]:
        name = _clean(cell["name"])
        contour = _path(model, "SMK-SURFACES", cell["polygon"], closed=True)
        contour.set_xdata("SMK", [(1000, name), (1040, _measured(cell)), (1000, "m²")])
        x, y = cell["label"]
        xs = [p[0] for p in cell["polygon"]]
        available = max(100, min(x-min(xs), max(xs)-x) * 1.65)
        _text(model, x, y+70, name, 94, available)
        _text(model, x, y-70, _area(cell["area"], lang)+" m²", 78, available)
    if plan.get("north"):
        x, y = plan["north"]
        _text(model, x, y, "N", 78, 115)
        _path(model, "SMK-TEXTES", [(x, y-255), (x, y-75)])
        _path(model, "SMK-TEXTES", [(x-48, y-155), (x, y-75), (x+48, y-155)])
    if plan.get("stamp"):
        x, y = plan["stamp"]
        _text(model, x, y+57, "SMK • " + ("Esquisse" if lang == "fr" else "Sketch"), 75, 930)
        _text(model, x, y-57, _area(plan["area"], lang)+" m²", 75, 930)
    _dimensions(doc, model, plan["dimensions"])
    stream = StringIO()
    doc.write(stream)
    return doc.encode(stream.getvalue())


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
    scale = next(n for n in (25, 50, 75, 100, 150, 200, 250, 500, 1000) if w/n <= 280 and h/n <= 200)
    ox, oy = 158-w/(2*scale), 145-h/(2*scale)

    def pos(x, y):
        return ox+x/scale, oy+y/scale

    label(15, 282, "SMK     /     STUDIO MADAJI KHAOULA", 10, BOLD, GOLD)
    label(14.6, 271, tr("Esquisse de plain-pied", "Single-storey sketch"), 25, TITLE, WINE)
    label(275, 280, tr("PLAN COTÉ", "DIMENSIONED PLAN"), 9, BOLD, GOLD, "right")
    label(275, 271, f"1/{scale}    ·    A3    ·    mm" if isinstance(sheet, _Vector)
          else tr("Aperçu    ·    mm", "Preview    ·    mm"), 11, BOLD, INK, "right")
    label(294, 282, "N", 10, BOLD, WINE, "center")
    sheet.path([(294, 278), (291, 267), (294, 270), (297, 267)], WINE, .28, WHITE)
    sheet.path([(294, 278), (291, 267), (294, 270)], WINE, .28, WINE)
    label(317, 281, tr("SURFACE UTILE", "NET AREA"), 9.5, BOLD, GOLD)
    label(405, 271, _area(plan["area"], lang)+" m²", 25, TITLE, WINE, "right")
    rule(15, 405, 260, WINE, .4)

    for cell in plan["cells"]:
        shade = FILL.get(cell["role"], FILL.get(cell.get("group"), PALE))
        sheet.path([pos(*p) for p in cell["polygon"]], None, fill=shade)
    for key, color, weight in (
        ("limits", GOLD, .18), ("walls", INK, .19), ("partitions", INK, .19),
        ("windows", GREEN, .24), ("doors", WINE, .32), ("fixtures", "#776555", .21),
        ("sanitary", GREEN, .25),
    ):
        for pts in plan["geometry"].get(key, ()):
            points = [pos(*p) for p in pts]
            if key == "limits":
                for (x, y), (u, v) in zip(points, points[1:]):
                    n = max(1, round(hypot(u-x, v-y)/2.5))
                    for i in range(n):
                        sheet.path([(x+(u-x)*a/n, y+(v-y)*a/n) for a in (i, i+.60)], color, weight)
            else:
                fill = color if key in ("walls", "partitions") else WHITE if pts[0] == pts[-1] else None
                sheet.path(points, color, weight, fill)

    # Place the overall pair outside the footprint. Interior labels use the
    # same crossing-aware shift as the native dimension entities in the DXF.
    dimensions = plan["dimensions"]
    for rec in dimensions:
        vertical, lo, hi, axis, ref = rec
        outer = (lo == 0 and hi == (h if vertical else w))
        if outer:
            axis, ref = (-7*scale, 0) if vertical else (h+7*scale, h)
        color = WINE if outer else GREEN
        tick = .85 if outer else .55

        def point(t, offset):
            return pos(offset, t) if vertical else pos(t, offset)

        for value in (lo, hi):
            if axis != ref:
                sheet.path([point(value, ref), point(value, axis)], SOFT, .16)
            x, y = point(value, axis)
            sheet.path([(x-tick, y-tick), (x+tick, y+tick)], color, .2)
        sheet.path([point(lo, axis), point(hi, axis)], color, .16)
        shift = 0 if outer else _text_offset(rec, dimensions)
        x, y = point((lo+hi)/2+shift, axis)
        value, size = f"{abs(hi-lo):,.0f}".replace(",", " "), 9.7 if outer else 7.4
        tw, th = stringWidth(value, BOLD, size)/mm+1.4, size/mm+1
        if vertical:
            tw, th = th, tw
        box(x-tw/2, y-th/2, tw, th, WHITE)
        label(x, y, value, size, BOLD, color, "center", vertical=vertical)
    for cell in plan["cells"]:
        x, y = pos(*cell["label"])
        box(x-3.1, y-2.55, 6.2, 5.1, WINE)
        label(x, y, f'{cell["number"]:02d}', 9, BOLD, WHITE, "center")

    cells = plan["cells"]
    label(311, 248, tr("Programme", "Schedule"), 17, TITLE, WINE)
    label(405, 248, "m²", 10, BOLD, GOLD, "right")
    compact = len(cells) > 13
    per_column = (len(cells)+1)//2 if compact else len(cells)
    row = min(10, 118/per_column)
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
            label(target, y, _area(cell["requested"], lang), size, REG, INK, "right")
            label(right, y, _area(cell["area"], lang), size, BOLD, WINE, "right")
    y = 227-row*per_column
    rule(311, 405, y+4, WINE)
    label(311, y-2, tr("Total utile", "Net total"), 10, BOLD)
    label(386, y-2, _area(plan["requested_area"], lang), 10, BOLD, INK, "right")
    label(405, y-2, _area(plan["area"], lang), 10, BOLD, WINE, "right")
    y -= 17
    label(311, y, tr("Hypothèses", "Assumptions"), 15, TITLE, WINE)
    wall, partition = (round(plan["envelope"][k]*1000) for k in ("wall", "partition"))
    doors = [o["clear"] for o in plan.get("openings", ()) if o["kind"] == "door"]
    clear = min(doors) if doors else plan.get("door")
    details = [tr(f"Murs de {wall} mm et cloisons de {partition} mm.",
                  f"{wall} mm outer walls and {partition} mm partitions."),
               tr("Les pointillés délimitent les espaces ouverts.", "Dashed lines separate open spaces."),
               tr("Surfaces mesurées au nu intérieur des murs.", "Areas measured inside finished walls.")]
    if clear:
        details.append(tr(f"Passage libre minimal dessiné de {clear:g} mm.", f"Minimum drawn door clearance of {clear:g} mm."))
    for detail in details:
        y -= 7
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
    _check(plan)
    out = BytesIO()
    sheet = _Vector(out)
    _sheet(sheet, _presentation(plan), lang)
    sheet.page.showPage()
    sheet.page.save()
    return out.getvalue()


def png(plan, lang="fr"):
    _check(plan)
    out = BytesIO()
    sheet = _Raster()
    _sheet(sheet, _presentation(plan), lang)
    sheet.image.save(out, "PNG")
    return out.getvalue()
