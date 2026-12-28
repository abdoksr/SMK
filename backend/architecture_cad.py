"""SMK technical CAD layers, A3 layout and mandatory in-memory read-back.

Model and sheet units are millimetres. The sheet and all labels outside the
footprint live in paper space, leaving model space usable for 1:1 imports.
"""
from collections import Counter
from io import StringIO
from math import isclose

from ezdxf import units
from ezdxf.enums import TextEntityAlignment as Align
from ezdxf.lldxf.const import VSF_LOCK_ZOOM
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.ops import polylabel

from studio_dxf import _path

SHEET, FRAME, TABLE = "SMK-A3", "SMK-CARTOUCHE", "SMK-TABLEAU"
HATCH, AXES, NORTH, VIEW = "SMK-HACHURES", "SMK-AXES", "SMK-NORD", "SMK-VUE"
RIGHT, CENTRE = Align.MIDDLE_RIGHT, Align.MIDDLE_CENTER


def denominator(width, depth):
    for n in (25, 50, 75, 100, 150, 200, 250, 500, 1000):
        if width/n <= 280 and depth/n <= 200:
            return n
    raise ValueError("Plan exceeds available drawing scales")


def revision(plan):
    number = (plan.get("revision") or {}).get("number")
    return f"R{number:02d}" if type(number) is int and number >= 0 else "—"


def _axes(plan, width, depth):
    """Actual wall centres. No structural grid assumed."""
    wall = round(plan["envelope"]["wall"]*1000)
    part = round(plan["envelope"]["partition"]*1000)
    xs, ys = {wall/2, width-wall/2}, {wall/2, depth-wall/2}
    for path in plan["geometry"]["partitions"]:
        x, y, r, u = Polygon(path).bounds
        if r-x == part and u-y != part:
            xs.add((x+r)/2)
        if u-y == part and r-x != part:
            ys.add((y+u)/2)
    return sorted(xs), sorted(ys)


def _note(dst, layer, x, y, value, height=2.1, align=Align.MIDDLE_LEFT, limit=94, color=7):
    height = min(height, limit*.65/max(.01, stringWidth(value, "Helvetica", 1)))
    dst.add_text(value, height=height, dxfattribs={
        "layer": layer, "style": "SMK-Arial", "color": color,
    }).set_placement((x, y), align=align)


def _furniture(model, plan, layer, paths):
    """Group symbol strokes by their measured footprint, exactly once."""
    remain = list(paths)
    for index, obj in enumerate(plan.get("objects", ()), 1):
        if (obj["kind"] in {"shower", "basin", "toilet"}) != (layer == "SMK-SANITAIRES"):
            continue
        shape = Polygon(obj["polygon"])
        assigned, rest = [], []
        for stroke in remain:
            (assigned if shape.covers(LineString(stroke)) else rest).append(stroke)
        if assigned:
            remain = rest
            x, y, *_ = shape.bounds
            name = f"{layer}-{index:02d}"
            block = model.doc.blocks.new(name)
            block.units = units.MM
            for stroke in assigned:
                _path(block, "0", [(u-x, v-y) for u, v in stroke])
            model.add_blockref(name, (x, y), dxfattribs={"layer": layer})
    # Legacy studies have no object metadata. Keep all remaining strokes.
    for stroke in remain:
        _path(model, layer, stroke)


def _north(doc, plan):
    """Always show the north arrow on paper. Use free space for a model copy."""
    block = doc.blocks.new(NORTH)
    block.units = units.MM
    _note(block, "0", 0, 6, "N", 2.3, CENTRE)
    _path(block, "0", [(0, 3.5), (-2.8, -6.5), (0, -4), (2.8, -6.5)], closed=True)
    block.add_solid([(0, 3.5), (-2.8, -6.5), (0, -4)])
    used = [Polygon(o["polygon"]) for o in plan.get("objects", ())]
    used.extend(Polygon(o["swing"]) for o in plan.get("openings", ()) if o.get("swing"))
    for cell in plan["cells"]:
        if cell.get("annotation"):
            used.append(box(*cell["annotation"]["bounds"]))
        else:
            x, y = cell["label"]
            used.append(box(x-920, y-195, x+920, y+195))
    used.extend(box(*a) for a in plan.get("dimension_boxes", ()))
    for v, lo, hi, line, _ in plan["dimensions"]:
        used.append(box(line-80, lo, line+80, hi) if v else box(lo, line-80, hi, line+80))
    free = union_all([Polygon(c["polygon"]) for c in plan["cells"]]).difference(union_all(used))
    choices = [polylabel(piece, tolerance=50) for piece in get_parts(free)
               if piece.geom_type == "Polygon" and piece.area > 220_000]
    for centre in sorted(choices, key=lambda p: p.distance(free.boundary), reverse=True):
        x, y = centre.x, centre.y
        if free.covers(box(x-120, y-230, x+120, y+230)):
            doc.modelspace().add_blockref(NORTH, (x, y), dxfattribs={"layer": NORTH}).set_scale(29)
            break


# Separate architectural marks from loose furniture, including in CAD.
STAIR_LAYERS = (("stair_treads", "MARCHES", 7, 18),
                ("stair_rails", "GARDE-CORPS", 7, 35),
                ("stair_route", "SENS-ESCALIER", 7, 40))
STAIR_FILL = "SMK-REPERES-ESCALIER"


def step_labels(plan):
    stair = (plan.get("level") or {}).get("stairs") or {}
    if stair.get("kind") == "l":
        for step in stair["steps"]:
            yield step["label"], f"{step['number']:02d}"
        yield stair["arrival_label"], f"{stair['risers']:02d}"


def model_layers(doc, plan, paths):
    model = doc.modelspace()
    width, depth = (round(plan[k]*1000) for k in ("width", "depth"))
    scale = denominator(width, depth)
    doc.linetypes.add("SMK-CENTRE", pattern=[320, 230, -35, 20, -35], description="Wall centre")
    doc.layers.add(AXES, color=253, lineweight=9, linetype="SMK-CENTRE")
    doc.layers.add(HATCH, color=252, lineweight=9)
    doc.layers.add(NORTH, color=7, lineweight=20)
    xs, ys = _axes(plan, width, depth)
    # Keep the envelope axes continuous. Break only the interior projections
    # at the labels, so even a monochrome plot has no centreline through text.
    clear = union_all([box(*c["annotation"]["bounds"]) for c in plan["cells"] if c.get("annotation")]
                      + [box(*b) for b in plan.get("dimension_boxes", ())])
    for positions, extent, vertical in ((xs, depth, True), (ys, width, False)):
        for value in positions:
            line = LineString([(value, 0), (value, extent)] if vertical else [(0, value), (extent, value)])
            if value not in (positions[0], positions[-1]):
                line = line.difference(clear)
            for piece in get_parts(line):
                if piece.length > 0:
                    model.add_line(piece.coords[0], piece.coords[-1], dxfattribs={"layer": AXES})

    stairs = [row for row in STAIR_LAYERS if plan["geometry"].get(row[0])]
    if plan["geometry"].get("stair_route"):
        doc.layers.add(STAIR_FILL, color=7, lineweight=13)
    for key, suffix, color, weight in (*paths, *stairs):
        layer = "SMK-"+suffix
        doc.layers.add(layer, color=color, lineweight=weight,
                       linetype="SMK-DASH" if key == "limits" else "Continuous")
        strokes = plan["geometry"].get(key, ())
        if key in ("fixtures", "sanitary"):
            _furniture(model, plan, layer, strokes)
            continue
        closed = key in ("walls", "partitions")
        for points in strokes:
            if closed:
                hatch = model.add_hatch(dxfattribs={"layer": HATCH})
                hatch.set_pattern_fill("ANSI31", color=256, angle=90 if key == "partitions" else 0,
                                       scale=scale*.47)
                hatch.paths.add_polyline_path(points, is_closed=True)
            _path(model, layer, points, closed=closed)
            if key == "stair_route" and points[0] == points[-1]:
                # Native hatches on a print layer, plus editable closed outlines
                # for translators which discard solid fills on import.
                mark = model.add_hatch(color=256, dxfattribs={"layer": STAIR_FILL})
                mark.paths.add_polyline_path(points[:-1], is_closed=True)
    stair = (plan.get("level") or {}).get("stairs") or {}
    if stair.get("kind") == "l":
        doc.layers.add("SMK-NUMEROS-ESCALIER", color=14)
        for (x,y), num in step_labels(plan):
            _note(model, "SMK-NUMEROS-ESCALIER", x,y,num,80,CENTRE,200,14)
        if stair["opening_polygon"]:
            doc.layers.add("SMK-TREMIE",color=124,linetype="SMK-CENTRE")
            _path(model,"SMK-TREMIE",stair["opening_polygon"],closed=True)
    guide = plan.get("_guide", {})
    court = guide.get("court")
    if court:
        doc.layers.add("SMK-COUR", color=94, lineweight=18)
        _path(model, "SMK-COUR", court["outline"], closed=True)
        for x, y, value in court["lines"]:
            _note(model, "SMK-COUR", x, y, value, 2.2*scale, CENTRE, court["width"])
    if not guide.get("street"):
        _north(doc, plan)


def _cartouche(doc, sheet, plan, fr, scale):
    """Real block attributes can be edited after import."""
    block = doc.blocks.new(FRAME)
    block.units = units.MM
    _path(block, "0", [(0, 0), (96, 0), (96, 56), (0, 56)], closed=True)
    for y in (20, 39):
        _path(block, "0", [(0, y), (96, y)])
    for x in (32, 64):
        _path(block, "0", [(x, 0), (x, 20)])
    _note(block, "0", 4, 47.5, "SMK", 5, color=14)
    _note(block, "0", 22, 47.5, "STUDIO MADAJI KHAOULA", 2.75)
    fields = [
        ("DOCUMENT", 4, 25, "DOCUMENT", "Plan de niveau • Esquisse" if fr else "Floor plan • Sketch"),
        ("FORMAT", 4, 6, "FORMAT", "A3 / mm"),
        ("ECHELLE", 36, 6, "ÉCHELLE" if fr else "SCALE", f"1/{scale}"),
        ("INDICE", 68, 6, "INDICE" if fr else "REVISION", revision(plan)),
    ]
    for tag, x, y, title, value in fields:
        _note(block, "0", x, y+9, title, 1.8, color=32)
        block.add_attdef(tag, (x, y), text=value, height=2.9, dxfattribs={"style": "SMK-Arial"})
    ref = sheet.add_blockref(FRAME, (310, 16), dxfattribs={"layer": FRAME})
    ref.add_auto_attribs({tag: value for tag, *_, value in fields})


def title(plan, lang):
    if plan.get("via_living"):
        return "Exception – accès par le séjour" if lang == "fr" else "Exception – access through living room"
    level = plan.get("level")
    if not level:
        return "Esquisse de plain-pied" if lang == "fr" else "Single-storey sketch"
    return f"{level['label']}   /   {level['elevation_mm']/1000:+.2f} m"


def fitting_notes(plan, lang):
    """Keep unverified fitting and exhaust assumptions with the drawing."""
    openings = plan.get("openings") or ()
    windows = {n for o in openings if o["kind"] == "window" for n in (o["a"], o["b"]) if n}
    if openings and any(c.get("role") == "wc" and c["number"] not in windows for c in plan["cells"]):
        yield ("WC sans fenêtre. Extraction mécanique à valider." if lang == "fr"
               else "Windowless WC. Confirm mechanical ventilation.")
    if any(o.get("compact_fold") for o in openings):
        yield ("Porte pliante compacte. Rail et passage à valider." if lang == "fr"
               else "Compact folding door. Check track and clearance.")
    elif any(o.get("folding") for o in openings):
        yield ("Porte pliante. Vérifier la quincaillerie et le passage." if lang == "fr"
               else "Folding door. Check the hardware and clearance.")


def stairs_note(level, lang):
    s = level["stairs"]
    if s.get("kind") == "l":
        if lang == "fr":
            arrow = "Montée" if s["up"] else "Descente"
            rise = f"{s['rise_mm']:.2f}".replace(".", ",")
            return (f"L · {arrow} · {s['risers']} hauteurs de {rise} mm",
                    f"Giron {s['going_mm']:g} mm · volée {s['flight_width_mm']:g} mm")
        arrow = "Up" if s["up"] else "Down"
        return (f"L · {arrow} · {s['risers']} risers of {s['rise_mm']:.2f} mm",
                f"Going {s['going_mm']:g} mm · flight {s['flight_width_mm']:g} mm")
    if lang == "fr":
        return (f"Escalier · {s['risers']} hauteurs de {s['rise_mm']:.1f} mm",
                f"Giron {s['going_mm']:g} mm · volée {s['flight_width_mm']:g} mm")
    return (f"Stairs · {s['risers']} risers of {s['rise_mm']:.1f} mm",
            f"Going {s['going_mm']:g} mm · flight {s['flight_width_mm']:g} mm")


def _schedule(sheet, plan, lang, area):
    fr = lang == "fr"
    _note(sheet, TABLE, 310, 248, ("Programme" if fr else "Schedule") if plan.get("courtyard") or plan.get("level") else ("Surfaces utiles" if fr else "Net areas"), 3.6, color=14)
    _note(sheet, TABLE, 406, 248, "m²", 2.6, RIGHT)
    _note(sheet, TABLE, 310, 238, "Espace" if fr else "Room", color=32)
    _note(sheet, TABLE, 386, 238, "Demandé" if fr else "Target", 2.1, RIGHT, 18, 32)
    _note(sheet, TABLE, 406, 238, "Obtenu" if fr else "Drawn", 2.1, RIGHT, 18, 32)
    row = min(10, 120 / len(plan["cells"]))
    for i, cell in enumerate(plan["cells"]):
        top = 233-i*row
        y = top-row/2
        sheet.add_line((310, top), (406, top), dxfattribs={"layer": TABLE, "color": 253})
        _note(sheet, TABLE, 310, y, f'{cell["number"]:02d}', 2.1, color=32)
        _note(sheet, TABLE, 317, y, cell["name"], 2.1, limit=49)
        _note(sheet, TABLE, 386, y, "—" if cell.get("automatic") else area(cell["requested"], lang), 2.1, RIGHT, 18)
        _note(sheet, TABLE, 406, y, area(cell["area"], lang), 2.1, RIGHT, 18, 14)
    line = 233-row*len(plan["cells"])
    sheet.add_line((310, line), (406, line), dxfattribs={"layer": TABLE, "color": 14})
    if plan.get("level"):
        total = plan.get("_guide", {}).get("total_label", "Avec escalier" if fr else "With stairs")
        _note(sheet, TABLE, 310, line-6, total, 2.4)
        for i, note in enumerate(stairs_note(plan["level"], lang)):
            _note(sheet, TABLE, 310, line-13-6*i, note, 2.1)
    else:
        _note(sheet, TABLE, 310, line-6, ("Total avec patio" if fr else "With patio") if plan.get("courtyard") else ("Total utile" if fr else "Net total"), 2.4)
    _note(sheet, TABLE, 386, line-6, "—" if any(c.get("automatic") for c in plan["cells"]) else area(plan["requested_area"], lang), 2.4, RIGHT, 18)
    _note(sheet, TABLE, 406, line-6, area(plan["area"], lang), 2.4, RIGHT, 18, 14)
    if plan.get("courtyard"):
        _note(sheet, TABLE, 310, line-12, "Intérieur hors patio" if fr else "Indoor area", 2.2)
        _note(sheet, TABLE, 406, line-12, area(plan["indoor_area"], lang), 2.2, RIGHT, 18, 14)


def _markers(sheet, xs, ys, width, depth, scale):
    for is_x, positions, span in ((True, xs, width), (False, ys, depth)):
        prev = -1e9
        for i, coordinate in enumerate(positions):
            at = (158 if is_x else 148)+(coordinate-span/2)/scale
            offset = max(at, prev+6.4)
            prev = offset
            if is_x:
                y = 148+depth/(2*scale)
                start, end, centre = (at, y), (offset, y+3), (offset, y+5.8)
                label = str(i+1)
            else:
                x = 158-width/(2*scale)
                start, end, centre = (x, at), (x-2.2, offset), (x-5, offset)
                label = chr(65+i)
            sheet.add_line(start, end, dxfattribs={"layer": FRAME, "color": 8})
            sheet.add_circle(centre, radius=2.8, dxfattribs={"layer": FRAME, "color": 8})
            _note(sheet, FRAME, *centre, label, 1.9, CENTRE, 4.1)


def layout(doc, plan, lang, area):
    width, depth = (round(plan[k]*1000) for k in ("width", "depth"))
    scale = denominator(width, depth)
    doc.layers.add(VIEW, plot=False, color=253)
    doc.layers.add(FRAME, color=7, lineweight=18)
    doc.layers.add(TABLE, color=7, lineweight=13)
    doc.layouts.rename("Layout1", SHEET)
    sheet = doc.layouts.get(SHEET)
    sheet.page_setup(size=(420, 297), units="mm", scale=(1, 1), name="SMK-A3")
    sheet.dxf.extmin, sheet.dxf.extmax = (0, 0, 0), (420, 297, 0)
    vp = sheet.add_viewport((158, 148), (284, 204), (width/2, depth/2), 204*scale,
                            dxfattribs={"layer": VIEW})
    vp.dxf.flags |= VSF_LOCK_ZOOM
    guide = plan.get("_guide", {})
    if guide.get("street"):
        # The street is known for stepped studies, the true north is not.
        _note(sheet, FRAME, 158, 42, guide["street"], 2.2, CENTRE, 100, 94)
    else:
        vp.freeze(NORTH)
        sheet.add_blockref(NORTH, (294, 274), dxfattribs={"layer": FRAME})
    for i, line in enumerate(guide.get("notes", ())):
        _note(sheet, FRAME, 190, 281-5*i, line, 2.2, limit=107)
    _path(sheet, FRAME, [(9, 9), (411, 9), (411, 288), (9, 288)], closed=True)
    for a, b in (((9, 260), (411, 260)), ((305, 9), (305, 288)), ((9, 38), (305, 38))):
        sheet.add_line(a, b, dxfattribs={"layer": FRAME, "color": 14})
    fr = lang == "fr"
    _note(sheet, FRAME, 16, 277, "SMK   /   STUDIO MADAJI KHAOULA", 2.3, color=32)
    _note(sheet, FRAME, 16, 268, title(plan, lang), 4.9, color=14)
    _note(sheet, FRAME, 310, 277, ("AVEC PATIO" if fr else "WITH PATIO") if plan.get("courtyard") else ("SURFACE UTILE" if fr else "NET AREA"), 2.3, color=32)
    _note(sheet, FRAME, 310, 268, area(plan.get("usable_area", plan["area"]), lang)+" m²", 4.9, color=14)
    _note(sheet, FRAME, 16, 28, "Esquisse préliminaire • Hors exécution" if fr
          else "Preliminary sketch • Not for construction", 3.1, color=14)
    _note(sheet, FRAME, 16, 18, "Axes des parois à titre indicatif. Structure et réseaux à étudier." if fr
          else "Indicative wall axes. Structure and services require further design.", 2.2, limit=163)
    _note(sheet, FRAME, 310, 95, "Modèle en millimètres · 1/1" if fr else "Model in millimetres · 1/1", 2.4)
    _note(sheet, FRAME, 310, 87, "Imprimer la présentation A3 à 100 %." if fr else "Print the A3 layout at 100%.")
    _note(sheet, FRAME, 310, 79, "Contours sur SMK-SURFACES." if fr else "Outlines on SMK-SURFACES.")
    for i in range(3):
        x = 245+(i-1)*1000/scale
        _note(sheet, FRAME, x, 18, str(i) if i < 2 else "2 m", 2, CENTRE)
        sheet.add_line((x, 23), (x, 27), dxfattribs={"layer": FRAME})
    sheet.add_line((245-1000/scale, 25), (245+1000/scale, 25), dxfattribs={"layer": FRAME})
    for i, note in enumerate(fitting_notes(plan, lang)):
        _note(sheet, FRAME, 310, 71-7*i, note, 2.1, limit=95)
    _markers(sheet, *_axes(plan, width, depth), width, depth, scale)
    _schedule(sheet, plan, lang, area)
    _cartouche(doc, sheet, plan, fr, scale)


def _strokes(entities):
    """Expand editable block references before comparing world coordinates."""
    for item in entities:
        if item.dxftype() == "INSERT":
            yield from _strokes(item.virtual_entities())
        elif item.dxftype() == "LINE":
            yield tuple(item.dxf.start)[:2], tuple(item.dxf.end)[:2]
        elif item.dxftype() == "LWPOLYLINE" and not item.has_arc:
            points = item.get_points("xy")
            yield tuple(points + points[:1] if item.closed else points)
        else:
            raise ValueError("Unexpected DXF symbol")


def _matches(doc, plan):
    width, depth = (round(plan[k]*1000) for k in ("width", "depth"))
    model = doc.modelspace()
    layers = model.groupby("layer")
    if (doc.header.get("$INSUNITS") != units.MM or not layers.get(AXES)
            or not layers.get(HATCH) or not doc.layers.get("SMK-SURFACES").is_off()):
        return False
    for layer in doc.layers:
        if (layer.dxf.name in layers and layer.dxf.name != "SMK-SURFACES"
                and (layer.is_off() or layer.is_frozen())):
            return False
    for key, layer in (("doors", "SMK-PORTES"), ("windows", "SMK-FENETRES"),
                       ("fixtures", "SMK-MOBILIER"), ("sanitary", "SMK-SANITAIRES")):
        expected = Counter(tuple(map(tuple, path)) for path in plan["geometry"].get(key, ()))
        if Counter(_strokes(layers.get(layer, ()))) != expected:
            return False
    for key, suffix, _, _ in STAIR_LAYERS:
        expected = Counter(tuple(map(tuple, path)) for path in plan["geometry"].get(key, ()))
        if Counter(_strokes(layers.get("SMK-"+suffix, ()))) != expected:
            return False
    marks = [p for p in plan["geometry"].get("stair_route", ()) if p[0] == p[-1]]
    fills = layers.get(STAIR_FILL, ())
    if len(fills) != len(marks):
        return False
    for entity, path in zip(fills, marks):
        if entity.dxftype() != "HATCH" or not entity.dxf.solid_fill or len(entity.paths) != 1:
            return False
        boundary, = entity.paths
        if not boundary.is_closed or not Polygon([p[:2] for p in boundary.vertices]).equals(Polygon(path)):
            return False
    regions = plan["geometry"]["walls"] + plan["geometry"]["partitions"]
    if len(layers[HATCH]) != len(regions):
        return False
    for entity, region in zip(layers[HATCH], regions):
        boundary, = entity.paths
        if (not boundary.is_closed or not Polygon([p[:2] for p in boundary.vertices]).equals(Polygon(region))):
            return False
    for key, layer in (("walls", "SMK-MURS"), ("partitions", "SMK-CLOISONS")):
        source = plan["geometry"][key]
        actual = layers.get(layer, [])
        if len(actual) != len(source):
            return False
        for path, entity in zip(source, actual):
            if (entity.dxftype() != "LWPOLYLINE" or not entity.closed or entity.has_arc
                    or not Polygon(entity.get_points("xy")).equals(Polygon(path))):
                return False
    if union_all([Polygon(e.get_points("xy")) for e in layers["SMK-MURS"]]).bounds != (0, 0, width, depth):
        return False
    surfaces = layers.get("SMK-SURFACES", [])
    if len(surfaces) != len(plan["cells"]):
        return False
    for entity, cell in zip(surfaces, plan["cells"]):
        if entity.dxftype() != "LWPOLYLINE" or not entity.closed or entity.has_arc:
            return False
        name, area, unit = entity.get_xdata("SMK")
        shape = Polygon(entity.get_points("xy"))
        if (name.value != cell["name"] or unit.value != "m²" or not shape.is_valid
                or not shape.equals(Polygon(cell["polygon"])) or abs(area.value*1e6-shape.area) > .001):
            return False
    dims = layers.get("SMK-COTES", [])
    if len(dims) != len(plan["dimensions"]):
        return False
    for dim, (vertical, start, end, _, ref) in zip(dims, plan["dimensions"]):
        if (dim.dxftype() != "DIMENSION" or dim.dxf.geometry not in doc.blocks
                or dim.dxf.text != "<>" or not isclose(dim.get_measurement(), abs(end-start), abs_tol=.001)):
            return False
        witness = ((ref, start), (ref, end)) if vertical else ((start, ref), (end, ref))
        if (tuple(dim.dxf.defpoint2)[:2], tuple(dim.dxf.defpoint3)[:2]) != witness:
            return False
    sheet = doc.layouts.get(SHEET)
    views = [v for v in sheet.query("VIEWPORT") if v.dxf.id != 1]
    blocks = {e.dxf.name for e in sheet.query("INSERT")}
    guide = plan.get("_guide", {})
    frame = {e.dxf.text for e in sheet.query('TEXT[layer=="SMK-CARTOUCHE"]')}
    if set(guide.get("notes", ())) - frame:
        return False
    if guide.get("street"):
        if NORTH in blocks or layers.get(NORTH) or guide["street"] not in frame:
            return False
    elif NORTH not in blocks:
        return False
    court = guide.get("court")
    if court:
        outline, = model.query('LWPOLYLINE[layer=="SMK-COUR"]')
        if not outline.closed or not Polygon(outline.get_points("xy")).equals(Polygon(court["outline"])):
            return False
    return (len(views) == 1 and isclose(views[0].get_scale(), 1/denominator(width, depth))
            and tuple(views[0].dxf.view_center_point)[:2] == (width/2, depth/2)
            and views[0].dxf.flags & VSF_LOCK_ZOOM and FRAME in blocks
            and sheet.dxf.paper_width == 420 and sheet.dxf.paper_height == 297)


def checked_bytes(doc, plan, lang="fr"):
    """Only return the bytes we re-read. Never return a repaired substitute."""
    from export_validator import require_valid

    stream = StringIO()
    doc.write(stream)
    return require_valid(plan, doc.encode(stream.getvalue()), "dxf", lang)
