"""Bounded, text-only DXF readback for the selected SMK plan layers.

No returned block, image, layout, external reference or executable code is
loaded. As in the workstation reader, scale, orientation and origin must be
unchanged. Collinear subdivision of an open stroke is immaterial.
"""
from collections import Counter, defaultdict
from math import gcd, isfinite
from unicodedata import normalize


CLOSED = {"SMK-MURS", "SMK-CLOISONS", "SMK-COUR", "SMK-SURFACES", "SMK-TREMIE"}
TEXT = {"SMK-COUR", "SMK-TEXTES", "SMK-NUMEROS-ESCALIER"}
LAYERS = CLOSED | TEXT | {"SMK-PORTES", "SMK-FENETRES", "SMK-LIMITES",
                          "SMK-MARCHES", "SMK-GARDE-CORPS", "SMK-SENS-ESCALIER", "SMK-COTES"}


def _number(value):
    n = float(value)
    if not isfinite(n) or abs(n) > 1e9:
        raise ValueError("Invalid DXF number")
    return round(n*1000)


def _direction(a, b):
    x, y = b[0]-a[0], b[1]-a[1]
    d = gcd(x, y)
    if not d:
        raise ValueError("Duplicate vertex")
    return x//d, y//d


def _geometry(counts, pts, closed):
    if len(pts) < 2 or len(set(pts)) != len(pts):
        raise ValueError("Invalid vertices")
    if closed:
        n = len(pts)
        points = [v for i, v in enumerate(pts)
                  if _direction(pts[i-1], v) != _direction(v, pts[(i+1) % n])]
        if len(points) < 3:
            raise ValueError("Empty boundary")
        i = points.index(min(points))
        ring = points[i:]+points[:i]
        counts["ring", min(tuple(ring), (ring[0], *reversed(ring[1:])))] += 1
        return
    for start, end in zip(pts, pts[1:]):
        a, b = sorted([start, end])
        axis = _direction(a, b)
        counts[a, axis] += 1
        counts[b, axis] -= 1


ART = {"SMK-P22-"+n for n in ("MURS","CLOISONS","PORTES","FENETRES","ESCALIER","COUPE-ESCALIER",
                              "MOBILIER-DETAIL","SANITAIRES-DETAIL","ANNOTATIONS","COUR","LIMITES")}


def _collect(entity, result, visible=False):
    if not entity:
        return
    kind = entity[0][1]
    args = defaultdict(list)
    for k, v in entity[1:]:
        args[k].append(v)

    def one(k, default=None):
        val = args.get(k)
        if not val:
            if default is None:
                raise ValueError("Incomplete entity")
            return default
        if len(val) != 1:
            raise ValueError("Repeated group")
        return val[0]

    def point(k):
        return _number(one(k)), _number(one(k+10))

    layer = one(8, "0")
    # Hatches are graphic fills only. Compare their editable outlines and
    # the original P21 geometry independently, never rely on hidden layers alone.
    artwork = visible and layer in ART
    if (layer not in LAYERS and not artwork) or one(67, "0") == "1" or (artwork and kind=="HATCH"):
        return
    if (one(67,"0") != "0" or any(float(v) != 0 for k in (30,31,32,33,34,38,39,210,220)
                                  for v in args[k]) or float(one(230,"1")) != 1):
        raise ValueError("Invalid elevation")
    counts = result[layer]
    # Attach the SMK tag to its actual leaf / centreline. A tag moved onto a
    # different entity is not a match even if both linework sets are unchanged.
    if (visible and layer in ("SMK-PORTES", "SMK-FENETRES", "SMK-P22-PORTES", "SMK-P22-FENETRES")
            and "SMK" in args[1001]):
        start = entity.index((1001,"SMK")) + 1
        values = entity[start:start+2]
        if (kind != "LINE" or args[1001].count("SMK") != 1
                or [k for k,_ in values] != [1000,1000]
                or (len(entity)>start+2 and entity[start+2][0]!=1001)):
            raise ValueError("Invalid SMK opening")
        counts["opening", values[0][1], values[1][1], point(10), point(11)] += 1
    if kind == "TEXT" and (layer in TEXT or layer=="SMK-P22-ANNOTATIONS"):
        h, v = int(one(72, "0")), int(one(73, "0"))
        anchor = point(11 if h or v else 10)
        counts["label", normalize("NFC", one(1)), anchor, h, v, _number(one(50, "0")) % 360000] += 1
    elif kind == "DIMENSION" and layer == "SMK-COTES":
        counts["dim", *sorted((point(13), point(14))), int(one(70)) & 7,
               _number(one(50, "0")) % 180000, one(1, "<>")] += 1
    elif kind == "CIRCLE" and layer == "SMK-TEXTES":
        counts["circle", point(10), _number(one(40))] += 1
    elif kind == "LINE" and layer not in CLOSED:
        _geometry(counts, [point(10), point(11)], False)
    elif kind == "LWPOLYLINE":
        n, flags = int(one(90)), int(one(70, "0"))
        closed = bool(flags & 1)
        if (len(args[10]) != n or len(args[20]) != n or flags not in (0,1,128,129)
                or (layer in CLOSED and not closed)
                or [k for k, _ in entity if k in (10,20)] != [10,20]*n
                or any(float(v) != 0 for k in (40,41,42,43) for v in args[k])):
            raise ValueError("Unsupported polyline")
        _geometry(counts, [(_number(x), _number(y)) for x, y in zip(args[10], args[20])], closed)
    else:
        raise ValueError("Unsupported entity on compared layer")


def signature(data, *, visible=False):
    if not data or len(data) > 2_000_000 or b"\x00" in data or data.count(b"\n") > 120000:
        raise ValueError("DXF size")
    lines = data.decode("utf-8-sig").splitlines()
    if len(lines) % 2 or len(lines) > 120000:
        raise ValueError("DXF pairs")
    pairs = [(int(k), v.strip()) for k, v in zip(lines[::2], lines[1::2])]
    result = defaultdict(Counter)
    section, unit, eof, entity, seen = "", False, False, [], set()
    for i, (k, v) in enumerate(pairs):
        if eof:
            raise ValueError("Extra data after EOF")
        if k == 0:
            _collect(entity, result, visible)
            entity = []
            if v == "SECTION":
                if section or i+1 >= len(pairs) or pairs[i+1][0] != 2:
                    raise ValueError("Invalid section")
                section = pairs[i+1][1]
                if not section or section in seen:
                    raise ValueError("Duplicate section")
                seen.add(section)
            elif v == "ENDSEC":
                section = ""
            elif v == "EOF" and not section:
                eof = True
            elif section == "ENTITIES":
                entity.append((k, v))
        elif section == "HEADER" and k == 9:
            if v == "$INSUNITS":
                if unit or pairs[i+1:i+2] != [(70, "4")]:
                    raise ValueError("units")
                unit = True
            elif v == "$INSBASE":
                base = pairs[i+1:i+4]
                if [k for k, _ in base] != [10,20,30] or any(_number(x) for _, x in base):
                    raise ValueError("origin")
        elif entity:
            entity.append((k, v))
    if not unit:
        raise ValueError("units")
    if not eof or not result.get("SMK-MURS") or not result.get("SMK-SURFACES"):
        raise ValueError("Missing layers")
    return result


def compare(original, data, fr, *, visible=False):
    try:
        returned = signature(data,visible=visible)
    except ValueError as err:
        if str(err) == "units":
            return ["Unité millimètre absente." if fr else "Missing millimetre unit."]
        if str(err) == "origin":
            return ["Origine décalée." if fr else "Shifted origin."]
        return ["DXF illisible, incomplet ou entités non prises en charge." if fr
                else "Unreadable, incomplete or unsupported DXF."]
    changed = sorted(k for k in (LAYERS | ART if visible else LAYERS) if original.get(k) != returned.get(k))
    return [("Écart sur " if fr else "Changed layer ")+name for name in changed]
