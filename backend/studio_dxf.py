"""Studio sketch exporter. The preview supplies model-space geometry in mm."""
from io import StringIO
from math import isclose

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment
from reportlab.pdfbase.pdfmetrics import stringWidth


# Preview geometry key, layer name, AutoCAD colour index, weight (1/100 mm).
_PATHS = (
    ("walls", "MURS", 7, 50),
    ("partitions", "CLOISONS", 7, 35),
    ("doors", "PORTES", 32, 20),
    ("windows", "FENETRES", 4, 20),
    ("fixtures", "MOBILIER", 8, 13),
    ("sanitary", "SANITAIRES", 143, 18),
    ("limits", "LIMITES", 8, 13),
)


def _path(model, layer, points, closed=False):
    """Use a closure flag instead of duplicating the start vertex."""
    if points[0] == points[-1]:
        points, closed = points[:-1], True
    if len(points) == 2 and not closed:
        return model.add_line(*points, dxfattribs={"layer": layer})
    return model.add_lwpolyline(points, close=closed, dxfattribs={"layer": layer})


def _text(model, x, y, value, height, width, rotation=0):
    # DXF heights measure capitals. Estimate Arial widths with its metric
    # equivalent Helvetica, reserving space for font substitution in CAD.
    limit = width * .66 / max(.01, stringWidth(value, "Helvetica", 1))
    model.add_text(value, height=min(height, limit), dxfattribs={
        "layer": "SMK-TEXTES", "style": "SMK-Arial", "rotation": rotation,
    }).set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER)


def _annotations(model, plan, lang):
    def area(value):
        number = f"{value:.2f}"
        return (number.replace(".", ",") if lang == "fr" else number) + " m²"

    for cell in plan["cells"]:
        x, y = cell["label"]
        xs = [p[0] for p in cell["polygon"]]
        available = min(x - min(xs), max(xs) - x)
        if cell["role"] == "bath":
            # Keep the door measurement and sanitary fittings legible.
            available = 2 * min(x - min(xs) - 200, max(xs) - x - 760)
        else:
            available *= 1.55
        _text(model, x, y + 66, cell["name"], 88, available)
        _text(model, x, y - 66, area(cell["area"]), 79, available)

    x, y = plan["stamp"]
    title = "Esquisse" if lang == "fr" else "Sketch"
    _text(model, x, y + 57, f"SMK • {title}", 75, 930)
    _text(model, x, y - 57, area(plan["area"]), 75, 930)
    x, y = plan["north"]
    _text(model, x, y, "N", 78, 115)
    _path(model, "SMK-TEXTES", [(x, y - 255), (x, y - 75)])
    _path(model, "SMK-TEXTES", [(x - 48, y - 155), (x, y - 75), (x + 48, y - 155)])


def _text_offset(dimension, dimensions):
    """Move the measurement along its own axis if another dimension crosses it."""
    vertical, lo, hi, line, _ = dimension
    crosses = [position for axis, a, b, position, _ in dimensions
               if axis != vertical and a - 50 <= line <= b + 50]
    centre = (lo + hi) / 2
    for delta in (0, 250, -250, 500, -500):
        x = centre + delta
        if lo + 180 < x < hi - 180 and all(abs(x - p) >= 195 for p in crosses):
            return delta
    return 0


def _dimensions(doc, model, dimensions, scale=None, offsets=None):
    """Keep the older studio DXF settings for models with no A3 layout."""
    key = f"SMK-{scale or 25}"
    doc.dimstyles.new(key, dxfattribs={
        "dimtxt": 1.83*scale if scale else 67, "dimdec": 0,
        "dimtsz": .58*scale if scale else 28, "dimtad": 0, "dimexe": .62*scale if scale else 30,
        "dimexo": 0, "dimgap": .4*scale if scale else 16, "dimasz": .8*scale if scale else 40, "dimtih": 0, "dimtoh": 0,
        "dimlfac": 1, "dimscale": 1, "dimlunit": 2, "dimtxsty": "SMK-Arial",
        "dimtfill": 1,
    })
    for index, rec in enumerate(dimensions):
        vertical, start, end, line, ref = rec
        if vertical:
            base, p1, p2 = (line, start), (ref, start), (ref, end)
        else:
            base, p1, p2 = (start, line), (start, ref), (end, ref)
        # The outer pair uses inward arrows to stay inside the footprint.
        style = {"dimtsz": 0, "dimasz": 1.15*scale if scale else 55,
                 "dimtxt": 2.4*scale if scale else 82} if index < 2 else {}
        dim = model.add_linear_dim(base, p1, p2, angle=90 if vertical else 0,
                                   dimstyle=key, override=style,
                                   dxfattribs={"layer": "SMK-COTES"})
        shift = offsets[index] if offsets is not None else _text_offset(rec, dimensions)
        if shift:
            dim.shift_text(shift, 0)
        dim.render()
        if scale and abs(shift) > abs(end-start)/2:
            # A manually moved DXF text does not get a leader from ezdxf.
            # Extend the anonymous dimension graphics only up to the text.
            edge = start if shift < 0 else end
            tail = edge+(-scale if shift < 0 else scale)
            points = [(line, q) if vertical else (q, line) for q in (edge, tail)]
            doc.blocks.get(dim.dimension.dxf.geometry).add_line(*points)
        if not isclose(dim.dimension.get_measurement(), abs(end - start), abs_tol=.001):
            raise ValueError("Invalid studio dimension")


def dxf(plan, project, lang):
    """Write R2013 in memory. Do not include the project name or original brief."""
    width, depth = round(plan["width"] * 1000, 6), round(plan["depth"] * 1000, 6)
    doc = ezdxf.new("R2013", units=units.MM)
    doc.header["$LUNITS"] = 2
    doc.header["$LUPREC"] = 0
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LIMMIN"] = (0, 0)
    doc.header["$LIMMAX"] = (width, depth)
    model = doc.modelspace()
    model.dxf.extmin = doc.header["$EXTMIN"] = (0, 0, 0)
    model.dxf.extmax = doc.header["$EXTMAX"] = (width, depth, 0)
    doc.set_modelspace_vport(height=max(depth, width * .75) * 1.1, center=(width / 2, depth / 2))

    doc.appids.new("SMK")
    doc.styles.new("SMK-Arial", dxfattribs={"font": "arial.ttf"})
    doc.layers.add("SMK-TEXTES", color=7, lineweight=18)
    doc.layers.add("SMK-COTES", color=124, lineweight=13)
    doc.layers.add("SMK-SURFACES", color=3, lineweight=13).off()
    doc.linetypes.add("SMK-DASH", pattern=[140, 75, -65], description="Open boundaries")
    for key, suffix, color, weight in _PATHS:
        layer = "SMK-" + suffix
        linetype = "SMK-DASH" if key == "limits" else "Continuous"
        doc.layers.add(layer, color=color, lineweight=weight, linetype=linetype)
        for points in plan["geometry"].get(key, ()):
            _path(model, layer, points, closed=key in ("walls", "partitions"))

    for cell in plan["cells"]:
        contour = _path(model, "SMK-SURFACES", cell["polygon"], closed=True)
        # Display labels round to hundredths. Keep exact net areas in XDATA.
        exact = cell["area_mm2"] / 1_000_000 if "area_mm2" in cell else float(cell["area"])
        contour.set_xdata("SMK", [(1000, cell["name"]), (1040, exact), (1000, "m²")])
    _annotations(model, plan, lang)
    _dimensions(doc, model, plan["dimensions"])
    stream = StringIO()
    doc.write(stream)
    return doc.encode(stream.getvalue())
