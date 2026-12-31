"""Editable A3 drawings of a signed P21 study, sharing its P22 vector scene.

The original model is kept in situ on the P21 reference layers. Ornament and
lettering are separate, so they cannot silently redefine the measured rooms.
DIMENSION definition points always stay on the original objects, even when
the witness strokes are shortened and the baseline moves outside the plan.
"""
from io import StringIO
from math import isclose

import ezdxf
from ezdxf.colors import RGB
from ezdxf.enums import TextEntityAlignment as Align
from ezdxf.lldxf.const import VSF_LOCK_ZOOM
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely import Polygon

import architecture_cad as cad
from audit_openings import mark_dxf
from architecture_files import _area, _measured
from building_readback import signature
from studio_dxf import _path

PREFIX = "SMK-P22-"
DIMS = "SMK-COTES"
TINT, WINE, INK, FAINT = "#FAF7F2", "#772539", "#292321", "#CEC2B3"
WEIGHTS = (5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100)


def _rgb(value):
    return RGB.from_hex(value)


def _layer(doc, suffix, weight=.15, color=INK):
    key = PREFIX+suffix
    if key not in doc.layers:
        layer = doc.layers.add(key, lineweight=_weight(weight))
        layer.rgb = _rgb(color)
    return key


def _weight(mm_value):
    return min(WEIGHTS, key=lambda n: abs(n-mm_value*100))


def _fill(space, layer, points, color):
    hatch = space.add_hatch(dxfattribs={"layer":layer})
    hatch.set_solid_fill(rgb=_rgb(color))
    hatch.paths.add_polyline_path(points, is_closed=True)


def _rectangle(space, layer, x, y, width, height, color):
    _fill(space,layer,[(x,y),(x+width,y),(x+width,y+height),(x,y+height)],color)


def _label(space, layer, xy, name, h, color, bold=False, align=Align.MIDDLE_CENTER,
           rotation=0, limit=None):
    value = str(name)
    font = "Helvetica-Bold" if bold else "Helvetica"
    if limit:
        h = min(h,limit*.66/max(.01,stringWidth(value,font,1)))
    item = space.add_text(value,height=h,rotation=rotation,dxfattribs={
        "layer":layer,"style":"SMK-Bold" if bold else "SMK-Arial"})
    item.set_placement(xy,align=align)
    item.rgb = _rgb(color)


def _illustration(doc, drawing, scale):
    model = doc.modelspace()
    doc.styles.new("SMK-Bold",dxfattribs={"font":"arialbd.ttf"})
    doc.linetypes.add("SMK-P22-TIRETS",pattern=[2*scale,1.2*scale,-.8*scale])
    for points, suffix, color, weight, fill, dashed in drawing.paths:
        layer = _layer(doc,suffix,weight,color or fill or INK)
        coords = list(points)
        if len(coords)<2:
            continue
        closed = coords[0]==coords[-1]
        if closed:
            coords = coords[:-1]
        if fill and len(coords)>=3:
            _fill(model,layer,coords,fill)
        if color and weight>0 and len(coords)>=2:
            stroke = _path(model,layer,coords,closed=closed or bool(fill))
            stroke.rgb = _rgb(color)
            stroke.dxf.lineweight = _weight(weight)
            if dashed:
                stroke.dxf.linetype = "SMK-P22-TIRETS"
    layer = _layer(doc,"ANNOTATIONS")
    for rows,angle in ((drawing.texts,0),(drawing.vertical,90)):
        for at, value, size, color, bold in rows:
            _label(model,layer,at,value,.695*size*scale/mm,color,bold,rotation=angle)


def _dimensions(doc, drawing, plan, scale, technical):
    """Move only baselines. Keep exact witness coordinates and native mm."""
    model = doc.modelspace()
    w, h = plan["width"]*1000, plan["depth"]*1000
    old = list(model.query('DIMENSION[layer=="SMK-COTES"]'))
    if len(old)!=len(plan["dimensions"]):
        raise ValueError("Incomplete source dimensions")
    for item in old if technical else ():
        name = item.dxf.geometry
        model.delete_entity(item)
        # In SMK each dimension owns one unique anonymous block.
        doc.blocks.delete_block(name,safe=False)
    key = "SMK-EXTERIEUR"
    doc.dimstyles.new(key,dxfattribs=dict(dimtxt=1.77*scale,dimdec=0,dimtsz=.63*scale,
        dimtad=0,dimexe=.72*scale,dimgap=.43*scale,dimasz=.8*scale,dimtih=0,dimtoh=0,
        dimlfac=1,dimscale=1,dimlunit=2,dimtxsty="SMK-Arial",dimtfill=1,
        dimfxlon=1,dimfxl=1.6*scale,dimlwd=13,dimlwe=9))
    name = DIMS if technical else _layer(doc,"ENVELOPPE",.13)
    layer = doc.layers.get(name)
    layer.rgb = _rgb("#423B38")
    for i,(rec, shift, source) in enumerate(zip(drawing.dims,drawing.offsets,plan["dimensions"],strict=True)):
        if not technical and i not in drawing.visible_dims:
            continue
        vertical,lo,hi,axis,ref = rec
        if (vertical,lo,hi,ref)!=(source[0],source[1],source[2],source[4]):
            raise ValueError("Dimension witness moved")
        gap = max(-axis,axis-(w if vertical else h))
        if gap<=0:
            raise ValueError("Expected an exterior dimension")
        p1,p2,base = (((ref,lo),(ref,hi),(axis,lo)) if vertical else
                      ((lo,ref),(hi,ref),(lo,axis)))
        dim = model.add_linear_dim(base,p1,p2,angle=90 if vertical else 0,
                    dimstyle=key,override={"dimfxl":min(1.6*scale,gap*.8)},
                    dxfattribs={"layer":name})
        if shift:
            dim.shift_text(float(shift),0)
        dim.render()


def _sheet(doc, plan, lang, style, scale, center):
    """Paper space uses mm and one locked true-scale model viewport."""
    sheet = doc.layouts.get(cad.SHEET)
    for entity in list(sheet):
        if entity.dxftype()=="VIEWPORT" and entity.dxf.id==1:
            continue
        if entity.dxftype()=="INSERT" and entity.dxf.name==cad.FRAME:
            entity.dxf.layer = cad.FRAME
            entity.get_attrib("ECHELLE").dxf.text = f"1/{scale}"
            continue
        sheet.delete_entity(entity)
    vp = sheet.add_viewport((145,150),(274,276),center,276*scale,
                            dxfattribs={"layer":cad.VIEW})
    vp.dxf.flags |= VSF_LOCK_ZOOM
    fr = lang=="fr"
    def tr(f,e):
        return f if fr else e

    def note(x,y,value,h=2.25,color=INK,bold=False,right=False,limit=104):
        _label(sheet,cad.TABLE,(x,y),value,h,color,bold,
               Align.MIDDLE_RIGHT if right else Align.MIDDLE_LEFT,limit=limit)

    def divider(y,color=FAINT):
        line = sheet.add_line((297,y),(406,y),dxfattribs={"layer":cad.TABLE})
        line.rgb = _rgb(color)

    # The editable P21 title block occupies (310,16) to (406,72).
    _rectangle(sheet,cad.TABLE,290,76,123,214,TINT)
    note(297,281,"SMK  /  STUDIO MADAJI KHAOULA",2.15,WINE,True)
    from section_height import heading
    if plan.get("height_check"):
        note(406,281,heading(plan,lang),2.15,WINE,True,True,47)
    note(297,269,cad.title(plan,lang),5.4,INK,True)
    caption = (tr("Plan meublé","Furnished plan") if style=="presentation" else
               tr("Plan coté","Dimensioned plan"))
    note(297,259,caption+f"    /    A3    /    1:{scale}    /    mm")
    divider(253,INK)
    note(297,245,tr("SURFACES","AREAS"),2.15,WINE,True)
    note(406,245,"m²",right=True)
    y = 239
    step = min(7.3,76/len(plan["cells"]))
    for cell in plan["cells"]:
        divider(y)
        note(297,y-step/2,cell["name"],min(2.25,.42*step),limit=86)
        note(406,y-step/2,_area(_measured(cell),lang),min(2.25,.42*step),right=True)
        y -= step
    divider(y,INK)
    y -= 5
    guide = plan.get("_guide") or {}
    note(297,y,guide.get("total_label",tr("Total avec escalier","Total with stairs")
                       if plan.get("level") else "Total"),2.4,bold=True,limit=86)
    note(406,y,_area(plan["area"],lang),2.4,bold=True,right=True)
    lines = [*guide.get("notes",()),*cad.fitting_notes(plan,lang)]
    if plan.get("level",{}).get("stairs"):
        lines += list(cad.stairs_note(plan["level"],lang))
    lines += [tr("Modèle 1:1 en mm. Calques illustrés SMK-P22-*.",
                 "1:1 model in mm. SMK-P22-* illustration layers."),
              tr("Les calques d’origine restent disponibles, masqués.",
                 "Original reference layers are available, switched off."),
              tr("Esquisse provisoire, hors exécution.","Preliminary study, not for construction.")]
    y -= 10
    note(297,y,tr("LECTURE ET LIMITES","READING AND LIMITS"),2.1,WINE,True)
    step = min(6,(y-82)/len(lines))
    for line in lines:
        y -= step
        note(297,y,line,min(2,.42*step),limit=107)
    if guide.get("street"):
        note(108,7,guide["street"],2.1,WINE,True,limit=76)
    elif cad.NORTH in doc.blocks:
        sheet.add_blockref(cad.NORTH,(280,281),dxfattribs={"layer":cad.FRAME})


def _check(raw, reference, plan, drawing, center):
    scale = drawing.scale
    technical = drawing.style=="technique"
    doc = ezdxf.read(StringIO(raw.decode("utf-8")))
    mark_dxf(plan, doc, verify=True)
    audit = doc.audit()
    if audit.errors or audit.fixes or doc.units!=4:
        raise ValueError("Invalid studio drawing")
    model = doc.modelspace()
    sheet = doc.layouts.get(cad.SHEET)
    vp, = (v for v in sheet.query("VIEWPORT") if v.dxf.id!=1)
    if (not vp.dxf.flags & VSF_LOCK_ZOOM or not isclose(vp.get_scale(),1/scale) or
            tuple(vp.dxf.view_center_point)[:2]!=center or
            (sheet.dxf.paper_width,sheet.dxf.paper_height)!=(420,297)):
        raise ValueError("Invalid studio viewport")
    for poly,cell in zip(model.query('LWPOLYLINE[layer=="SMK-SURFACES"]'),plan["cells"],strict=True):
        name,area,unit = poly.get_xdata("SMK")
        if (not poly.closed or name.value != cell["name"] or unit.value!="m²" or
            abs(area.value-_measured(cell))>1e-8 or
            not Polygon(poly.get_points("xy")).equals(Polygon(cell["polygon"]))):
            raise ValueError("Room changed during plotting")
    if technical==doc.layers.get(DIMS).is_off():
        raise ValueError("Unexpected dimension visibility")
    layer = DIMS if technical else PREFIX+"ENVELOPPE"
    dims = model.query(f'DIMENSION[layer=="{layer}"]')
    wanted = range(len(plan["dimensions"])) if technical else sorted(drawing.visible_dims)
    for dim,i in zip(dims,wanted,strict=True):
        v,a,b,_,ref = plan["dimensions"][i]
        edge = plan["width" if v else "depth"]*1000
        axis = dim.dxf.defpoint[0 if v else 1]
        p1,p2 = ((ref,a),(ref,b)) if v else ((a,ref),(b,ref))
        if (0<=axis<=edge or not isclose(axis,drawing.dims[i][3],abs_tol=.001)
                or not isclose(dim.get_measurement(),b-a,abs_tol=.001)
                or tuple(dim.dxf.defpoint2)[:2]!=p1 or tuple(dim.dxf.defpoint3)[:2]!=p2):
            raise ValueError("Invalid exterior dimension")
    for key,suffix in (("walls","MURS"),("partitions","CLOISONS")):
        strokes = model.query(f'LWPOLYLINE[layer=="SMK-P22-{suffix}"]')
        for stroke, ring in zip(strokes,plan["geometry"][key],strict=True):
            if not stroke.closed or not Polygon(stroke.get_points("xy")).equals(Polygon(ring)):
                raise ValueError("Visible wall differs from model")
    expected = [(at, text, rot) for items,rot in ((drawing.texts,0),(drawing.vertical,90))
                for at,text,*_ in items]
    for label,(at,text,rot) in zip(model.query('TEXT[layer=="SMK-P22-ANNOTATIONS"]'),expected,strict=True):
        if (tuple(label.dxf.align_point)[:2]!=tuple(at) or label.dxf.rotation!=rot or
                label.dxf.text!=str(text)):
            raise ValueError("Changed room or stair annotation")
    if signature(raw)!=signature(reference):
        raise ValueError("Changed reference geometry")
    return raw


def dxf(plan, lang="fr", style="technique", *, drawing=None, source=None):
    from guide_files import _model
    import architecture_files
    if style not in ("technique","presentation"):
        raise ValueError("Unsupported CAD view")
    from studio_sheets import scene, view_box
    if drawing is None:
        drawing = scene(plan,lang,style)
    if drawing.style!=style or drawing.lang!=lang:
        raise ValueError("Mismatched scene")
    prepared = _model(plan,lang)
    reference = source if source is not None else architecture_files.dxf(prepared,lang)
    doc = ezdxf.read(StringIO(reference.decode("utf-8")))
    for name in doc.modelspace().groupby("layer"):
        if name != DIMS or style!="technique":
            layer = doc.layers.get(name)
            layer.off()
            layer.dxf.plot = 0
    doc.header["$LWDISPLAY"]=1
    doc.header["$PSLTSCALE"]=0
    k = drawing.scale
    left,bottom,right,top = view_box(drawing)
    center = ((left+right)*k/2,(bottom+top)*k/2)
    if right-left>264 or top-bottom>266:
        raise ValueError("Exterior dimensions exceed A3")
    # Non-printing underlay for model-space viewers using a dark theme.
    back = _layer(doc,"FOND-ECRAN")
    doc.layers.get(back).dxf.plot = 0
    _rectangle(doc.modelspace(),back,(left-5)*k,(bottom-5)*k,
               (right-left+10)*k,(top-bottom+10)*k,"#FFFFFF")
    _illustration(doc,drawing,k)
    mark_dxf(plan, doc)
    _dimensions(doc,drawing,plan,k,style=="technique")
    _sheet(doc,prepared,lang,style,k,center)
    doc.set_modelspace_vport(height=max(top-bottom+18,right-left+18)*k,center=center)
    stream=StringIO()
    doc.write(stream)
    return _check(doc.encode(stream.getvalue()),reference,plan,drawing,center)
