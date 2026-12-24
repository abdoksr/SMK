"""Project-bound, memory-only DXF review and non-destructive copy-on-export."""
import base64
from hashlib import sha256
from io import StringIO
from threading import BoundedSemaphore

import ezdxf
from fastapi import HTTPException
from shapely import LineString, Polygon, box
from shapely.errors import GEOSException

from architecture_engine import digest
import cad_input
import cad_entities
from studio_dxf import _path, _text

_GATE = BoundedSemaphore(2)
LAYERS = cad_input.FALLBACK


def _rectangle(shape):
    return len(shape.exterior.coords) == 5 and shape.equals(box(*shape.bounds))


def _join(row, cells, geometry, axis):
    """Exact two-sided join. No inference across gaps, offsets, arcs or openings."""
    if not _rectangle(row["shape"]):
        return None
    d, q = axis, 1-axis
    a = row["shape"].bounds
    for other in cells:
        b = other["shape"].bounds
        gap = b[d]-a[d+2]
        if (other is row or not 0 <= gap <= 450 or not _rectangle(other["shape"])
                or (a[q], a[q+2]) != (b[q], b[q+2])):
            continue
        lo, hi = list(a[:2]), list(a[2:])
        lo[d], hi[d] = a[d+2], b[d]
        wall = None
        if gap:
            target = box(*lo, *hi)
            wall = next((k for k, path in enumerate(geometry["partitions"])
                         if len(path) == 5 and path[0] == path[-1] and Polygon(path).equals(target)), None)
            if wall is None:
                continue
        return other, wall
    return None


def _move(row, data, edge, delta, locked, tr):
    axis = 0 if edge == "east" else 1
    geometry = data["geometry"]
    pair = _join(row, data["cells"], geometry, axis)
    if not pair or not delta:
        raise HTTPException(422, tr("Choisir une limite commune rectangulaire et un déplacement non nul.",
                                    "Select a rectangular shared boundary and a non-zero offset."))
    neighbour, wall = pair
    if wall is not None:
        record = data["extras"]["strokes"]["partitions"][wall]
        if not record or "symbol" in record:
            raise HTTPException(422, tr("Une cloison dans un bloc doit être modifiée dans le logiciel de dessin.",
                                        "Edit a partition inside a block in the CAD application."))
    if neighbour["number"] in locked:
        raise HTTPException(422, tr("La pièce voisine est verrouillée.", "Neighbouring space is locked."))
    a, b = list(row["shape"].bounds), list(neighbour["shape"].bounds)
    low, high = list(a[:2]), list(a[2:])
    low[axis], high[axis] = a[axis+2]+min(0,delta), b[axis]+max(0,delta)
    swept = box(*low, *high)
    for kind, paths in geometry.items():
        for i, path in enumerate(paths):
            if kind == "partitions" and i == wall:
                continue
            shape = Polygon(path) if len(path) >= 4 and path[0] == path[-1] else LineString(path)
            if (not shape.is_valid or shape.intersects(swept.buffer(-.001))
                    or kind in ("doors","windows") and shape.distance(swept) < 100):
                raise HTTPException(422, tr("Une paroi ou une ouverture empêche ce déplacement.",
                                            "A wall or an opening blocks this move."))
    a[axis+2] += delta
    b[axis] += delta
    for cell, bounds in ((row,a),(neighbour,b)):
        shape = box(*bounds)
        if (bounds[axis+2]-bounds[axis] < 800
                or abs(shape.area-cell["original_area"]*1e6) > cell["original_area"]*50000+.001):
            raise HTTPException(422, tr("Conserver au moins 800 mm et rester à ±5 % des deux surfaces initiales.",
                                        "Keep 800 mm or more and stay within 5% of both original areas."))
        cell["shape"] = shape
    if wall is not None:
        geometry["partitions"][wall] = [(x+(0 if axis else delta), y+(delta if axis else 0))
                                         for x, y in geometry["partitions"][wall]]


def _body(raw, data, request, scope):
    def tr(fr,en):
        return fr if request.lang == "fr" else en
    rows, geometry = data["cells"], data["geometry"]
    ids = {c["number"]: c for c in rows}
    locked = set(request.locked_rooms)
    touched = set()
    if not locked.issubset(ids):
        raise HTTPException(422, tr("Pièce verrouillée inconnue.", "Unknown locked room."))
    for change in request.changes:
        n = change.number
        if n not in ids or n in touched or n in locked:
            raise HTTPException(422, tr("Pièce verrouillée, inconnue ou modifiée deux fois.",
                                        "Locked, unknown or duplicate room."))
        touched.add(n)
        if change.name is not None:
            ids[n]["name"] = cad_input.label(change.name)
        if change.edge:
            _move(ids[n], data, change.edge, change.offset_mm, locked, tr)
    cells = []
    for row in rows:
        shape = row["shape"]
        pt = shape.representative_point()
        edges = [edge for i, edge in enumerate(("east","north")) if _join(row, rows, geometry, i)]
        cells.append(dict(number=row["number"], name=row["name"], original_name=row["original_name"],
                          original_area=row["original_area"], area=round(shape.area/1e6, 6),
                          polygon=list(shape.exterior.coords)[:-1], label=[pt.x, pt.y], edges=edges))
    points = [pt for paths in geometry.values() for path in paths for pt in path]
    points += [pt for c in cells for pt in c["polygon"]]
    if points:
        xs, ys = zip(*points)
        bounds = [min(xs), min(ys), max(xs), max(ys)]
    else:
        bounds = [0, 0, 1, 1]
    checks = [tr("Copie 2D en mm. Calques compatibles et tracés reconnus conservés. Libellés de pièces recalculés.",
                 "2D copy in mm. Compatible layers and recognised strokes retained. Room labels regenerated."),
              tr("Vérifier le dessin original et les passages. Aucune validation architecturale d’un import.",
                 "Review original drawing and clearances. No architectural validation of imported files.")]
    counts = data["counts"]
    if counts["ignored"]:
        checks.append(tr("Entités non reprises (blocs, cotes ou autres) · ", "Omitted entities (blocks, dimensions or other) · ")
                      + str(counts["ignored"]))
    extras = data["extras"]
    if counts["normalised"]:
        checks.append(tr("Noms de calques incompatibles remplacés par les noms SMK.",
                         "Unsupported layer names replaced with SMK names."))
    if counts["arcs"]:
        checks.append(tr("Arcs et cercles natifs conservés, aperçu segmenté.", "Native arcs and circles retained, segmented preview."))
    if counts["inserts"]:
        checks.append(tr("Blocs 2D simples recréés · ", "Simple 2D inserts rebuilt · ")+str(counts["inserts"]))
    if request.dimension_rooms:
        if not any(c.edge for c in request.changes):
            raise HTTPException(422, tr("Déplacer une séparation avant de recoter.",
                                         "Move a partition before re-dimensioning."))
        # Do not infer associativity for external CAD dimensions. Only two
        # orthogonal net dimensions per edited rectangle have verified endpoints.
        dims = []
        for row in rows:
            shape = row["shape"]
            if abs(shape.area-row["original_area"]*1e6)<.001:
                continue
            if not _rectangle(shape) or len(dims)+2>cad_entities.MAX_DIMENSIONS:
                raise HTTPException(422, tr("Recotation impossible pour cette sélection.",
                                             "Cannot dimension this selection."))
            x,y,r,t = shape.bounds
            dims.extend([
                dict(layer="SMK-COTES-NETTES",angle=0,base=[x,y+130],p1=[x,y],p2=[r,y]),
                dict(layer="SMK-COTES-NETTES",angle=90,base=[r-130,y],p1=[r,y],p2=[r,t]),
            ])
        extras["dimensions"]=dims
        checks.append(tr("Anciennes cotes remplacées par les largeurs et profondeurs des pièces modifiées uniquement. Nouvelles cotes en mm · ",
                         "Original dimensions replaced with widths and depths of edited rooms only. New dimensions in mm · ")+str(len(dims)))
    elif extras["dimensions"]:
        if any(c.edge for c in request.changes):
            extras["dimensions"] = []
            checks.append(tr("Cotes d’origine écartées après déplacement. Refaire la cotation sur la copie.",
                             "Original dimensions omitted after moving a partition. Dimension the copy again."))
        else:
            checks.append(tr("Cotes linéaires recalculées en mm · ", "Linear dimensions recalculated in mm · ")
                          + str(len(extras["dimensions"])))
    issues = []
    if not cells:
        msg = tr("Fournir une polyligne fermée par espace sur le calque SURFACES.",
                 "Add one closed polyline for each room on the SURFACES layer.")
        issues = [dict(id="CONTOURS", message=msg, severity="critical", location="DXF", suggestion=tr("Calque SURFACES", "SURFACES layer"))]
    source_id = sha256(raw).hexdigest()
    token = digest(["cad-2.11",scope,source_id,request.lang,cells,geometry,extras,request.dimension_rooms,sorted(locked),
                    [ch.model_dump() for ch in request.changes]]) if cells else None
    return dict(feasible=bool(cells), source_id=source_id, units=data["units"], layers=data["layers"],
                cells=cells, geometry=geometry, extras=extras, checks=checks, bounds=bounds, issues=issues, token=token)


def review(scope, request, *, export=False, snapshot=False):
    if not _GATE.acquire(timeout=8):
        raise HTTPException(503, "DXF occupé." if request.lang == "fr" else "DXF busy.")
    try:
        raw = base64.b64decode(request.file_b64, validate=True)
        result = _body(raw, cad_input.read(raw, request.lang), request, scope)
        if not export:
            return result
        if not request.confirmed:
            raise HTTPException(422, "Confirmez la copie." if request.lang == "fr" else "Confirm this copy.")
        if not result["token"] or result["token"] != request.token:
            raise HTTPException(409, "Relancez la vérification." if request.lang == "fr" else "Review the file again.")
        drawing = write(result)
        if snapshot:
            if len(drawing) > cad_input.LIMIT:
                raise HTTPException(422, "Copie supérieure à 2 Mio. / Copy exceeds 2 MiB.")
            return result
        return drawing
    except (ValueError, GEOSException, OverflowError) as exc:
        raise HTTPException(422, "Dessin ou libellé DXF invalide." if request.lang == "fr"
                            else "Invalid DXF drawing or label.") from exc
    finally:
        _GATE.release()


def write(data):
    """Write an allow-listed document only. Reopen and remeasure before delivery."""
    doc = ezdxf.new("R2010", units=4)
    doc.appids.new("SMK")
    doc.styles.new("SMK-Arial", dxfattribs={"font":"arial.ttf"})
    model = doc.modelspace()
    doc.layers.add("SMK-TEXTES", color=7)
    doc.layers.add("SMK-SURFACES", color=3)
    cad_entities.draw(doc, data, LAYERS)
    zones = data.get("extras",{}).get("surfaces",[])
    for index, cell in enumerate(data["cells"]):
        name, area = cell["name"], cell["area"]
        layer = zones[index] if zones else "SMK-SURFACES"
        if layer not in doc.layers:
            doc.layers.add(layer)
        _path(model, layer, cell["polygon"], closed=True).set_xdata(
            "SMK", [(1000, name), (1040, area), (1000, "m²")])
        x,y = cell["label"]
        _text(model,x,y+65,name,95,1700)
        _text(model,x,y-65,f"{area:.2f} m²",80,1400)
    x,y,r,u = data["bounds"]
    doc.set_modelspace_vport(height=max(u-y,r-x,1)*1.2, center=((x+r)/2,(y+u)/2))
    out = StringIO()
    doc.write(out)
    raw = out.getvalue().encode("utf-8")
    loaded = ezdxf.read(StringIO(out.getvalue()))
    audit = loaded.audit()
    if audit.errors or audit.fixes or loaded.units != 4:
        raise ValueError("DXF audit")
    reopened = cad_input.read(raw, "fr")
    for old,new in zip(data["cells"],reopened["cells"],strict=True):
        if (old["name"] != new["name"] or not Polygon(old["polygon"]).equals(new["shape"])
                or abs(old["area"]-new["original_area"]) > .000001):
            raise ValueError("DXF mismatch")
    # MongoDB stores coordinate tuples as arrays. Normalise only the container,
    # keeping all stroke coordinates, layer membership and ordering exact.
    expected = {k: [[tuple(p) for p in line] for line in data["geometry"].get(k,())] for k in LAYERS}
    if reopened["geometry"] != expected:
        raise ValueError("DXF strokes changed")
    if "extras" in data:
        cad_entities.compare(data["extras"],reopened["extras"])
    return raw


def example(lang):
    """Two measured zones, one shared partition and existing entrance/window marks."""
    def rect(x,y,r,u):
        return list(box(x,y,r,u).exterior.coords)
    cells = [dict(name=name, area=15.6, label=[x+1950,2000], polygon=rect(x,0,x+3900,4000))
             for x,name in [(0,"Atelier" if lang=="fr" else "Studio"), (4000,"Bureau" if lang=="fr" else "Office")]]
    strokes = dict(walls=[rect(-200,0,0,4000),rect(7900,0,8100,4000),rect(-200,4000,8000,4200),
                          rect(-200,-200,700,0),rect(1700,-200,5000,0),rect(6500,-200,8100,0)],
                   partitions=[rect(3900,0,4000,4000)], doors=[[(700,0),(700,1000)]],
                   windows=[[(5000,-100),(6500,-100)]])
    return write(dict(cells=cells,geometry=strokes,bounds=[-200,-200,8100,4200]))
