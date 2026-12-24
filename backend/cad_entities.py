"""Passive, bounded DXF details. Reconstruct only known primitives from numbers.

No source DXF objects, fields, attributes, dimension overrides, links or file
names reach the writer. Blocks are flat lists of simple layer-zero primitives.
"""
from math import atan2, cos, degrees, radians, sin, hypot, isfinite
import re

from studio_dxf import _path

SAFE = re.compile(r"[\w][\w -]{0,79}")
MAX_DIMENSIONS = 96


def layer(name, fallback):
    return name if SAFE.fullmatch(name) and name.lower() != "defpoints" else fallback


def number(p, code, default=None):
    values = p.get(code, (default,))
    if len(values) != 1 or values[0] is None:
        raise ValueError("DXF value")
    n = float(values[0])
    if not isfinite(n) or abs(n) > 1e10:
        raise ValueError("DXF number")
    return n


def point(x, y):
    if not isfinite(x) or not isfinite(y) or max(abs(x), abs(y)) > 1e10:
        raise ValueError("DXF coordinate")
    return (round(x, 6), round(y, 6))


def xy(p, code, scale):
    return point(number(p, code)*scale, number(p, code+10)*scale)


def planar(p):
    if any(number(p, k, 0) for k in (30,31,32,33,34,38,39,210,220)) or number(p,230,1) != 1:
        raise ValueError("3D entity")


def curve(kind, p, scale):
    radius = round(number(p,40)*scale, 6)
    if not 0 < radius <= 1e10:
        raise ValueError("radius")
    record = dict(kind=kind, center=xy(p,10,scale), radius=radius)
    if kind == "ARC":
        start, end = number(p,50) % 360, number(p,51) % 360
        if (end-start) % 360 < .000001:
            raise ValueError("empty arc")
        record.update(start=start,end=end)
    return record


def preview(item):
    if "points" in item:
        return item["points"]
    x,y = item["center"]
    a = item.get("start",0)
    span = 360 if item["kind"] == "CIRCLE" else (item["end"]-a) % 360
    pts = [point(x+item["radius"]*cos(v), y+item["radius"]*sin(v))
           for v in (radians(a+span*j/36) for j in range(37))]
    if item["kind"] == "CIRCLE":
        pts[-1] = pts[0]
    return pts


def primitive(kind, p, scale, *, block=True):
    planar(p)
    if (block and p.get(8, ["0"]) != ["0"]) or number(p,67,0):
        raise ValueError("block layer")
    if kind in ("ARC","CIRCLE"):
        return curve(kind,p,scale)
    if kind == "LINE":
        return dict(points=[xy(p,k,scale) for k in (10,11)])
    if (kind != "LWPOLYLINE" or not 2 <= len(p[10]) <= 512 or len(p[10]) != number(p,90)
            or any(float(v) != 0 for k in (40,41,42,43) for v in p[k])):
        raise ValueError("unsupported block element")
    pts = [point(float(x)*scale,float(y)*scale) for x,y in zip(p[10],p[20],strict=True)]
    if int(number(p,70,0)) & 1 and pts[0] != pts[-1]:
        pts.append(pts[0])
    if pts[0] == pts[-1] and len(pts) < 4:
        raise ValueError("empty shape")
    return dict(points=pts)


class Symbols:
    """Collect inert group lists and expand only referenced, flat 2D symbols."""
    def __init__(self):
        self.raw = {}
        self.cache = {}
        self.current = None

    def feed(self, kind, p):
        if kind == "BLOCK":
            self.current = None
            name = p.get(2, [""])[0]
            if not SAFE.fullmatch(name) or name.startswith("_"):
                return
            key = name.casefold()
            if key in self.raw:
                self.raw[key] = None
                return
            if len(self.raw) >= 256:
                return
            self.current = [p, []]
            self.raw[key] = None
        elif kind == "ENDBLK":
            if self.current:
                self.raw[self.current[0][2][0].casefold()] = self.current
            self.current = None
        elif self.current:
            items = self.current[1]
            if len(items) < 129:
                items.append((kind,p))

    def definition(self, key, scale):
        if key in self.cache:
            return self.cache[key]
        self.cache[key] = None
        block = self.raw.get(key)
        if not block:
            return None
        header,items = block
        # Any reference/overlay flag or path, nested INSERT, attribute or
        # unknown object invalidates the entire symbol, not just one stroke.
        if (number(header,70,0) or any(header[1]) or not 1 <= len(items) <= 128):
            return None
        planar(header)
        obj = dict(name=header[2][0], origin=xy(header,10,scale),
                   content=[primitive(kind,p,scale) for kind,p in items])
        if sum(len(element.get("points",())) or 37 for element in obj["content"]) > 1024:
            raise ValueError("large block")
        self.cache[key] = obj
        return obj

    def expand(self, p, scale):
        planar(p)
        key = p[2][0].casefold()
        block = self.definition(key,scale)
        sx, sy = number(p,41,1), number(p,42,1)
        if (not block or not .00001 <= sx == sy <= 10000 or number(p,66,0)
                or number(p,70,1) != 1 or number(p,71,1) != 1):
            raise ValueError("unsupported block reference")
        angle = number(p,50,0) % 360
        at = xy(p,10,scale)
        ox,oy = block["origin"]
        ca,sa = cos(radians(angle))*sx, sin(radians(angle))*sx

        def world(x,y):
            return point(at[0]+(x-ox)*ca-(y-oy)*sa,at[1]+(y-oy)*ca+(x-ox)*sa)

        paths = [[world(x,y) for x,y in preview(item)] for item in block["content"]]
        return block, dict(name=block["name"], at=at, scale=sx, angle=angle), paths


def dimension(p,scale,name):
    planar(p)
    kind = number(p,70)
    if kind not in (0,1,32,33,128,129,160,161) or number(p,52,0):
        raise ValueError("dimension type")
    if p.get(1,["<>"]) not in (["<>"],[""]):
        raise ValueError("custom dimension label")
    base,a,b = (xy(p,k,scale) for k in (10,13,14))
    dx,dy = b[0]-a[0], b[1]-a[1]
    angle = (degrees(atan2(dy,dx)) if int(kind)&1 else number(p,50,0)) % 360
    if hypot(dx,dy) < .001 or abs(dx*cos(radians(angle)) + dy*sin(radians(angle))) < .001:
        raise ValueError("empty dimension")
    return dict(layer=layer(name,"SMK-COTES"),base=base,p1=a,p2=b,angle=angle)


def _draw(model,item,name):
    attr = {"layer":name}
    if "points" in item:
        _path(model,name,item["points"])
    elif item["kind"] == "ARC":
        model.add_arc(item["center"],item["radius"],item["start"],item["end"],dxfattribs=attr)
    else:
        model.add_circle(item["center"],item["radius"],dxfattribs=attr)


def draw(doc, data, layers):
    """Write only primitives rebuilt here, never foreign styles or raw handles."""
    model = doc.modelspace()
    extras = data.get("extras",{})
    for definition in extras.get("blocks",[]):
        block = doc.blocks.new(definition["name"],base_point=definition["origin"])
        block.units = 4
        for entity in definition["content"]:
            _draw(block,entity,"0")
    for group, fallback in layers.items():
        sources = extras.get("strokes",{}).get(group,[])
        for index, pts in enumerate(data["geometry"].get(group,())):
            record = sources[index] if sources else {"layer":"SMK-"+fallback}
            if record is None:
                continue
            name = record["layer"]
            if name not in doc.layers:
                doc.layers.add(name)
            if "symbol" in record:
                ref = record["symbol"]
                model.add_blockref(ref["name"],ref["at"],dxfattribs={
                    "layer":name,"rotation":ref["angle"],"xscale":ref["scale"],"yscale":ref["scale"]})
            elif "curve" in record:
                _draw(model,record["curve"],name)
            else:
                _path(model,name,pts)
    dims = extras.get("dimensions",[])
    if dims:
        doc.dimstyles.new("SMK-COPY",dxfattribs={"dimtxt":67,"dimasz":40,"dimdec":2,
                          "dimexe":30,"dimgap":16,"dimtxsty":"SMK-Arial"})
    for dim in dims:
        if dim["layer"] not in doc.layers:
            doc.layers.add(dim["layer"])
        model.add_linear_dim(base=dim["base"],p1=dim["p1"],p2=dim["p2"],angle=dim["angle"],
                             dimstyle="SMK-COPY",dxfattribs={"layer":dim["layer"]}).render()


def compare(before, after):
    """Fail closed if native entities became linework or dimensions changed."""
    from architecture_engine import digest

    def blocks(data):
        return sorted(data["blocks"],key=lambda b:b["name"])

    for key in ("strokes","surfaces"):
        if digest(before[key]) != digest(after[key]):
            raise ValueError("DXF entity mismatch")
    if digest(blocks(before)) != digest(blocks(after)):
        raise ValueError("DXF block mismatch")
    for old,new in zip(before["dimensions"],after["dimensions"],strict=True):
        if (old["layer"]!=new["layer"] or tuple(old["p1"])!=tuple(new["p1"]) or
                tuple(old["p2"])!=tuple(new["p2"]) or abs(old["angle"]-new["angle"]) > .000001):
            raise ValueError("DXF dimension mismatch")
