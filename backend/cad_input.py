"""Read bounded 2D DXF group pairs. Never execute blocks or dereference external resources.

All retained coordinates are model-space millimetres. The original bytes stay
out of the database, logs and exported files. No inferred scale or guessed zone.
"""
from collections import Counter, defaultdict
from itertools import combinations
from math import isfinite
import re
import unicodedata

from shapely import Polygon, Point

import cad_entities

LIMIT = 2 * 1024**2
UNITS = {4: ("mm", 1), 5: ("cm", 10), 6: ("m", 1000)}
STROKES = ("walls", "partitions", "doors", "windows", "fixtures")
FALLBACK = {"walls":"MURS","partitions":"CLOISONS","doors":"PORTES","windows":"FENETRES","fixtures":"MOBILIER"}
NAMES = {
    "dimensions": "cotes? | cotations? | dims? | dimensions?",
    "fixtures": "mobiliers? | furn | furniture | fixtures? | equipements? | sanitaires? | sanitary | equipment | meubles?",
    "surfaces": "surfaces? | superficies? | rooms? | zones? | espaces? | areas? | pieces? | locaux | spce",
    "partitions": "cloisons? | partitions? | wall int | murs? int | wall intr | clsn",
    "walls": "murs? | walls? | maconnerie | voiles?",
    "doors": "portes? | doors?",
    "windows": "fenetres? | windows? | vitrages? | glaz",
    "labels": "textes? | textes? pieces | texts? | annotations? | labels? | noms?",
}


def _group(layer):
    key = unicodedata.normalize("NFKD", layer.casefold()).encode("ascii", "ignore").decode()
    key = " ".join(re.findall("[a-z0-9]+", key))
    if "texte" in key or "text" in key.split():
        return "labels"
    for group, pattern in NAMES.items():
        if re.search(r"\b(?:" + pattern.replace(" | ", "|") + r")\b", key):
            return group
    return "other"


def scalar(raw):
    value = float(raw)
    if not isfinite(value) or abs(value) > 1e10:
        raise ValueError("number")
    return value


def _records(lines):
    current = None
    props = defaultdict(list)
    for i in range(0, len(lines), 2):
        code, value = int(lines[i]), lines[i+1].strip()
        if code == 0:
            if current:
                yield current, props
            current, props = value, defaultdict(list)
        elif current is not None:
            props[code].append(value)
    if current:
        yield current, props


def label(text):
    # Exclude control sequences understood by some CAD text engines.
    if not (0 < len(text) <= 64 and text.isprintable()) or "\\" in text or "%%" in text or "%<" in text:
        raise ValueError("label")
    return text


def _parse(raw, tr):
    if not 0 < len(raw) <= LIMIT or b"\0" in raw:
        raise ValueError("binary")
    try:
        data = raw.decode("utf-8-sig")
    except UnicodeError:
        if b"ANSI_1252" not in raw:
            raise
        data = raw.decode("cp1252")
    lines = data.strip().splitlines()
    if len(lines) % 2 or len(lines) > 260000 or any(len(s) > 4096 for s in lines):
        raise ValueError("pair")
    rows = iter(_records(lines))
    section = None
    units = None
    layers = Counter()
    counts = Counter()
    cells, tags = [], []
    geometry = {k: [] for k in STROKES}
    extras = dict(strokes={k: [] for k in STROKES}, surfaces=[], blocks=[], dimensions=[])
    symbols, used = cad_entities.Symbols(), set()
    closed, ended = False, False
    for kind, props in rows:
        if ended:
            raise ValueError("trailing")
        if kind == "EOF":
            ended = True
            continue
        if kind == "SECTION":
            if section:
                raise ValueError("nested")
            section = props[2][0]
            if section == "HEADER":
                # Header variables must be paired with their own group codes.
                found = [i for i in range(0, len(lines)-3, 2)
                         if lines[i].strip()=="9" and lines[i+1].strip()=="$INSUNITS"]
                if len(found) != 1 or lines[found[0]+2].strip() != "70":
                    raise KeyError("units")
                units, scale = UNITS[int(lines[found[0]+3])]
            elif section == "ENTITIES" and (closed or not units):
                raise KeyError("units")
            continue
        if kind == "ENDSEC":
            closed |= section == "ENTITIES"
            section = None
            continue
        if section == "BLOCKS":
            symbols.feed(kind,props)
            continue
        if section != "ENTITIES" or props.get(67, ["0"])[0] != "0":
            continue
        layer = props.get(8, ["0"])[0]
        if not layer.isprintable() or len(layer) > 128:
            raise ValueError("layer")
        layers[layer] += 1
        counts["entities"] += 1
        if counts["entities"] > 6000 or len(layers) > 160:
            raise ValueError("entity limit")
        group = _group(layer)
        if kind == "DIMENSION" and group not in ("surfaces","labels"):
            try:
                if len(extras["dimensions"]) >= cad_entities.MAX_DIMENSIONS:
                    raise ValueError("dimension limit")
                extras["dimensions"].append(cad_entities.dimension(props,scale,layer))
            except (ValueError,IndexError,OverflowError):
                counts["ignored"] += 1
            continue
        if group == "dimensions":
            counts["ignored"] += 1
            continue
        if group in STROKES:
            stroke = dict(layer=cad_entities.layer(layer,"SMK-"+FALLBACK[group]))
            if stroke["layer"] != layer:
                counts["normalised"] += 1
            if kind == "INSERT":
                try:
                    definition, symbol, paths = symbols.expand(props,scale)
                except (ValueError,IndexError,OverflowError):
                    counts["ignored"] += 1
                    continue
                counts["points"] += sum(map(len,paths))
                if counts["points"] > 18000:
                    raise ValueError("vertices")
                if definition["name"] not in used:
                    extras["blocks"].append(definition)
                    used.add(definition["name"])
                stroke["symbol"] = symbol
                extras["strokes"][group].extend([stroke]+[None]*(len(paths)-1))
                geometry[group].extend(paths)
                counts["inserts"] += 1
                continue

        if group == "fixtures":
            # Furniture is optional. Do not reject a measurable floor plan
            # merely because one of its furniture symbols isn't a 2D primitive.
            try:
                item = cad_entities.primitive(kind,props,scale,block=False)
                path = cad_entities.preview(item)
            except (ValueError,IndexError,OverflowError):
                counts["ignored"] += 1
                continue
            counts["points"] += len(path)
            if counts["points"] > 18000:
                raise ValueError("vertices")
            if "kind" in item:
                stroke["curve"] = item
                counts["arcs"] += 1
            extras["strokes"][group].append(stroke)
            geometry[group].append(path)
            continue

        def single(code, default=0):
            return scalar(props.get(code, [default])[0])

        def point(x, y):
            pair = (round(scalar(x)*scale, 6), round(scalar(y)*scale, 6))
            if max(map(abs, pair)) > 1e10:
                raise ValueError("coordinates")
            return pair

        if group == "other" or kind not in ("LINE", "LWPOLYLINE", "ARC", "CIRCLE", "TEXT", "MTEXT"):
            counts["ignored"] += 1
            if group == "surfaces" and kind in ("POLYLINE", "SPLINE", "CIRCLE", "INSERT"):
                raise ValueError("unsupported zone")
            continue
        if any(single(k) for k in (30, 31, 38, 39, 210, 220)) or single(230, 1) != 1:
            raise ValueError("3D")
        if kind in ("TEXT", "MTEXT"):
            if group in ("labels", "surfaces") and props[1]:
                value = props[1][0]
                if value and not re.search(r"\d\s*m[²2]", value, re.I) and value.isprintable() and len(value) <= 64:
                    tags.append((Point(point(props[10][0], props[20][0])), value))
            if len(tags) > 400:
                raise ValueError("labels")
            continue
        if group == "labels":
            continue
        if kind == "LINE":
            pts = [point(props[k][0], props[k+10][0]) for k in (10, 11)]
        elif kind in ("ARC","CIRCLE"):
            if group == "surfaces":
                raise ValueError("unsupported zone")
            stroke["curve"] = cad_entities.curve(kind,props,scale)
            pts = cad_entities.preview(stroke["curve"])
            counts["arcs"] += 1
        else:
            if (not 2 <= len(props[10]) <= 512 or len(props[10]) != single(90)
                    or any(scalar(v) for k in (40, 41, 42, 43) for v in props[k])):
                raise ValueError("nonlinear or missing vertex")
            pts = [point(x, y) for x, y in zip(props[10], props[20], strict=True)]
            if int(single(70)) & 1 and pts[-1] != pts[0]:
                pts.append(pts[0])
        counts["points"] += len(pts)
        if counts["points"] > 18000:
            raise ValueError("vertices")
        if group == "surfaces":
            if len(cells) >= 80 or len(pts) < 4 or pts[0] != pts[-1]:
                raise ValueError("open zone")
            polygon = Polygon(pts)
            if not polygon.is_valid or not 10000 <= polygon.area <= 1e10:
                raise ValueError("area")
            number = len(cells)+1
            name = props[1000][0] if "SMK" in props[1001] and props[1000] else None
            cells.append(dict(number=number, name=label(name) if name else None, shape=polygon))
            extras["surfaces"].append(cad_entities.layer(layer,"SMK-SURFACES"))
        else:
            geometry[group].append(pts)
            extras["strokes"][group].append(stroke)
    if not ended or not closed or section or not layers:
        raise ValueError("no entities")
    for cell in cells:
        if not cell["name"]:
            candidates = {value for p, value in tags if cell["shape"].contains(p)}
            cell["name"] = (label(candidates.pop()) if len(candidates) == 1 else
                            tr("Espace ", "Space ")+str(cell["number"]))
        cell["original_name"] = cell["name"]
        cell["original_area"] = cell["shape"].area/1e6
    if any(a["shape"].intersection(b["shape"]).area > .001 for a,b in combinations(cells, 2)):
        raise ValueError("overlap")
    return dict(units=units, cells=cells, counts=counts, geometry=geometry, extras=extras,
                layers=[dict(name=n, count=count, kind=_group(n)) for n,count in sorted(layers.items())])


def read(raw, lang):
    from shapely.errors import GEOSException
    from fastapi import HTTPException
    def tr(fr, en):
        return fr if lang == "fr" else en
    try:
        return _parse(raw, tr)
    except KeyError as exc:
        raise HTTPException(422, tr("Unité DXF absente ou ambiguë. Déclarer mm, cm ou m ($INSUNITS).",
                                    "Missing or ambiguous DXF unit. Declare mm, cm or m ($INSUNITS).")) from exc
    except (ValueError, IndexError, OverflowError, GEOSException) as exc:
        reason = str(exc)
        if reason == "overlap":
            msg = tr("Des contours de pièces se chevauchent.", "Room boundaries overlap.")
        elif reason in ("open zone", "unsupported zone", "area", "nonlinear or missing vertex"):
            msg = tr("Vérifier les contours de surfaces. Utiliser des polylignes légères fermées sans arc ni largeur.",
                     "Check room outlines. Use closed lightweight polylines without bulges or widths.")
        else:
            msg = tr("DXF incompatible. Utiliser un DXF texte 2D, en plan, de 2 Mio au plus.",
                     "Incompatible DXF. Use a 2D, plan-view text DXF up to 2 MiB.")
        raise HTTPException(422, msg) from exc
