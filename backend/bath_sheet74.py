"""Interior concept sheets, in model millimetres. No changes to the floor or IFC.

The two elevations show different finishes on selected wall sections. Heights
of fittings are illustrations from the SMK Cycles template, not site data.
"""
from io import BytesIO
from math import ceil, cos, pi, sin

from shapely import Polygon, box

from architecture_engine import digest
from architecture_files import _Vector, BOLD, REG, TITLE
from bim_geometry import SLAB
from studio_cartouche import INK, RULE, SOFT, TEAL
from paper84 import Sheet
import studio_symbols


JADE, WINE, GOLD = "#214B3B", "#682439", "#B7803B"
CLAY, IVORY, SAND = "#A14B33", "#FFFEF9", "#F5F1E9"
COLORS = {
    "basin": ["#305543", "#345D47", "#28513D", "#26523F", "#345A42", "#234B39"],
    "shower": ["#642B38", "#6A2737", "#742F40", "#632834", "#703341", "#693040"],
}


def mounting(room, item, openings):
    """Match the Cycles backing and project onto the view's left-to-right axis.

    Only show a wall when it meets the fixture. The shower favours the north
    or south wall at a corner. An opening clips the available face on either
    side and excludes the face entirely if it crosses the fixture footprint.
    """
    x, y, u, v = Polygon(item["polygon"]).bounds
    w, d = u-x, v-y
    # Use one real wall segment also on an L-shaped floor. Its direction is
    # defined by the winding, so an inside corner cannot act as a false back.
    available = {}
    coords = list(room.exterior.coords)
    if not room.exterior.is_ccw:
        coords.reverse()
    for (a, c), (e, f) in zip(coords, coords[1:]):
        if c == f:
            face = "N" if e < a else "S"
            lo, hi, mid = min(a, e), max(a, e), (x+u)/2
            distance = c-v if face == "N" else y-c
            width, depth = w, d
        elif a == e:
            face = "W" if f < c else "E"
            lo, hi, mid = min(c, f), max(c, f), (y+v)/2
            distance = x-a if face == "W" else a-u
            width, depth = d, w
        else:
            continue
        if 0 <= distance < 40 and lo <= mid-width/2 and hi >= mid+width/2:
            available[face] = (lo, hi, mid, width, depth)
    priority = "NSWE" if item["kind"] == "shower" else ("SN" if w >= d else "WE")
    cardinal = next((f for f in priority if f in available), None)
    if not cardinal:
        return None
    along = cardinal in "NS"
    lo, hi, mid, width, depth = available[cardinal]
    axis = mid-lo if cardinal in "NW" else hi-mid
    edge = {"N": v, "S": y, "W": x, "E": u}[cardinal]
    for op in openings:
        a, c, e, f = op["box"]
        if abs(((c+f) if along else (a+e))/2-edge) > 220:
            continue
        left, right = (a, e) if along else (c, f)
        if right <= mid:
            lo = max(lo, right+45)
        elif left >= mid:
            hi = min(hi, left-45)
        else:
            return None
    # Fittings must fit on both sides of their axis, including the edge margin.
    free = min(mid-lo, hi-mid, 1900)
    if free < width/2:
        return None
    left, right = (mid-lo, hi-mid) if cardinal in "NW" else (hi-mid, mid-lo)
    # Keep the crop centred on the fixture where the backing permits it.
    span = min(max(1660, width), hi-lo)
    offset = min(max(span/2, span-right), left)
    return dict(face=cardinal, width=round(width), depth=round(depth),
                span=span, offset=offset, free=free, axis=axis, kind=item["kind"])



def measured_gap(room, items, openings):
    """Dimension a physical interval only at a shared, unobstructed section.

    The check is confined to the facing strip of the two approved footprints.
    It cannot certify a route, wheelchair access, or a finished clearance.
    """
    objects = {o["kind"]: Polygon(o["polygon"]) for o in items}
    if not {"basin", "toilet"} <= objects.keys():
        return None
    a, b = sorted([objects["basin"], objects["toilet"]], key=lambda p:p.centroid.x)
    if a.bounds[2] >= b.bounds[0]:
        return None
    lo = max(a.bounds[1], b.bounds[1])
    hi = min(a.bounds[3], b.bounds[3])
    if hi-lo < 240 or b.bounds[0]-a.bounds[2] < 550:
        return None
    strip = box(a.bounds[2], lo, b.bounds[0], hi)
    if not room.covers(strip):
        return None
    masks = [Polygon(o["swing"]) for o in openings if o.get("swing")]
    masks += [Polygon(o["polygon"]) for o in items if o["kind"] not in ("basin", "toilet")]
    if any(strip.intersects(m) for m in masks):
        return None
    return (a.bounds[2], b.bounds[0], (lo+hi)/2)


def details(floors, access):
    for p in floors:
        level = p["level"]
        idx = level["index"]
        for cell in p["cells"]:
            if cell["role"] != "bath":
                continue
            room = Polygon(cell["polygon"])
            num = cell["number"]
            if not room.is_valid or room.interiors:
                continue
            ops = [a for a in p["openings"] if num in (a.get("a"), a.get("b"))]
            fixtures = [o for o in p["objects"] if o["cell"] == num]
            items = [o for o in fixtures if o["kind"] in studio_symbols.WET]
            faces = {}
            for o in items:
                if o["kind"] in ("shower", "basin") and room.covers(Polygon(o["polygon"])):
                    faces[o["kind"]] = mounting(room, o, ops)
            tags = {tuple(o["box"]): o["tag"] for o in access["openings"] if o["level"] == idx}
            screens = any(o["kind"] == "shower" and studio_symbols.shower_screens(room, Polygon(o["polygon"]))
                          for o in items)
            yield dict(level=level, cell=cell, items=items, faces=faces, openings=ops, screens=screens,
                       tags=tags, bounds=room.bounds, gap=measured_gap(room, fixtures, ops),
                       height=level["stairs"]["floor_height_mm"]-SLAB)


class _Sheet(Sheet):
    def plan(self, data, k):
        l, b, r, t = data["bounds"]
        w, d = r-l, t-b
        cx, cy = 77, 146
        ox, oy = cx-w/(2*k), cy-d/(2*k)
        xy = lambda x, y: (ox+(x-l)/k, oy+(y-b)/k)
        room = Polygon(data["cell"]["polygon"])
        outline = [xy(*pt) for pt in room.exterior.coords]
        # Draw the approved footprint, even if a separate WC cuts a notch.
        self.path(outline, INK, .95, SAND)
        ids = []
        for o in data["openings"]:
            x, y, u, v = o["box"]
            section = room.boundary.intersection(box(x, y, u, v))
            if section.geom_type == "LineString" and not section.is_empty:
                ends = [xy(*pt) for pt in section.coords]
                self.path(ends, IVORY, 1.15)
                if o["kind"] == "window":
                    self.path(ends, TEAL, .34)
            if o.get("swing") and room.covers(Polygon(o["swing"])):
                arc = [xy(*p) for p in o["swing"]]
                self.path([arc[0], arc[-1]], CLAY, .33)
                self.path(arc[1:], CLAY, .19, dash=True)
            tag = data["tags"].get(tuple(o["box"]))
            if tag:
                ids.append(tag)
        def draw(pts, layer, color, weight, fill, dashed):
            self.path([xy(*pt) for pt in pts], color, 1.4*weight, fill, dashed)
        studio_symbols.draw(dict(cells=[data["cell"]], objects=data["items"]), draw, None)
        if data["gap"]:
            left, right, y = data["gap"]
            a, z = xy(left, y)
            e, _ = xy(right, y)
            self.path([(a, z), (e, z)], TEAL, .21)
            for x in (a, e):
                self.path([(x-.9, z-.9), (x+.9, z+.9)], INK, .28)
            self.tx((a+e)/2, z+2.6, str(round(right-left)), 10, BOLD, INK, "center")
            self.tx((a+e)/2, z-2.7, self.tr("Entre emprises", "Between fixtures"), 8.6, REG, TEAL, "center")
        # On the mirrored study the rear shower axis occupies the centre
        # of the south edge. Move the width dimension to the opposite side.
        if data["screens"] and (data["faces"].get("shower") or {}).get("face") == "S":
            self.dim(ox, ox+w/k, oy+d/k+10, oy+d/k, w)
        else:
            self.dim(ox, ox+w/k, oy-11, oy, w)
        self.dim(oy, oy+d/k, ox-10, ox, d, True)
        for o in data["items"]:
            kind = o["kind"]
            face = data["faces"].get(kind)
            if not face:
                continue
            x, y, u, v = Polygon(o["polygon"]).bounds
            edge = face["face"]
            col, name = (JADE, "A") if kind == "basin" else (WINE, "B")
            # Mark the wall outside the plan. Match the position of the axis.
            if edge in "NS":
                wx, wy = xy((x+u)/2, v if edge == "N" else y)
                sign = 1 if edge == "N" else -1
                self.path([(wx-1.6, wy+1.5*sign), (wx+1.6, wy+1.5*sign),
                           (wx, wy+4.4*sign)], None, 0, col)
                self.tx(wx, wy+6.6*sign, name, 10.1, BOLD, col, "center")
            else:
                wx, wy = xy(x if edge == "W" else u, (y+v)/2)
                sign = -1 if edge == "W" else 1
                self.path([(wx+sign*1.1, wy-1.6), (wx+sign*1.1, wy+1.6),
                           (wx+sign*3.8, wy)], None, 0, col)
                self.tx(wx+sign*5.4, wy, name, 10.1, BOLD, col, "center")
        area = f"{data['cell']['area_mm2']/1e6:.2f}"
        self.tx(14, 226, self.tr("Surface nette", "Net area")+"   /   "+
                self.tr(area.replace(".",","), area)+" m²", 9.5, BOLD, TEAL)
        self.tx(14, 53, self.tr("Baie", "Opening")+"   /   "+", ".join(ids), 10, BOLD, TEAL)
        self.tx(135, 53, self.tr("Nord en haut", "North up"), 9.7, REG, TEAL, "right")

    def front(self, data, key, center, k):
        face = data["faces"].get(key)
        if not face:
            self.tx(center, 145, self.tr("Appui mural à vérifier", "Check wall support"), 12, BOLD, CLAY, "center")
            return
        h = data["height"]
        w, span, offset = face["width"], face["span"], face["offset"]
        vanity = key == "basin"
        shade = JADE if vanity else WINE
        x0, y0 = center-span/(2*k)-5.5, 144-h/(2*k)
        x1 = x0+span/k
        x = lambda u: x0+(offset+u)/k
        y = lambda v: y0+v/k
        def block(u, z, width, height, ink, edge=None, wt=.16):
            self.box(x(u-width/2), y(z), width/k, height/k, ink, edge, wt)
        def trace(pts, color=INK, wt=.22, fill=None):
            self.path([(x(a), y(b)) for a,b in pts], color, wt, fill)
        def disk(a, b, radius, fill, col):
            trace([(a+radius*cos(i*pi/18), b+radius*sin(i*pi/18)) for i in range(37)], col, .23, fill)
        # Self-contained tile motif for the cropped study, not a setting-out grid.
        cols, rows = max(1, round(span/65)), ceil(h/199)
        self.box(x0, y0, span/k, h/k, "#C2B5A1")
        for i in range(cols):
            for j in range(rows):
                paint = COLORS[key][((i*71+j*53+i*j*17) % 521) % len(COLORS[key])]
                self.box(x0+(i*span/cols+1.2)/k, y0+(j*h/rows+1.2)/k,
                         (span/cols-2.4)/k, (h/rows-2.4)/k, paint)
        for i in range(cols+1):
            u = x0+i*span/(cols*k)
            self.path([(u, y0), (u, y(h))], "#B1A38B", .12)
        for j in range(1, rows):
            self.path([(x0, y(j*h/rows)), (x1, y(j*h/rows))], "#B1A38B", .12)
        self.path([(x0, y(h)), (x1, y(h))], INK, .25)
        self.path([(x0-.7, y0), (x1+.7, y0)], INK, .55)
        self.dim(y0, y(h), x0-6, x0, h, True)
        self.dim(x(-w/2), x(w/2), y0-(15 if not vanity and data["screens"] else 7), y0, w)
        levels = [(0, self.tr("Sol", "Floor"))]
        if vanity:
            block(0, 235, w-12, 450, "#9E6946", INK)
            for s in (-1, 1):
                block(w*.242*s, 243, w*.476, 426, "#AF7957", INK)
                block(s*23, 472, 8, 123, GOLD, GOLD)
            block(0, 686, w, 399, "#C3BCA1", INK)
            for i in range(5):
                a = w*(-.375+i*.183)
                trace([(a+18*sin(i+j*1.1)+16*cos(j*.44)+j*1.5, 686+21*j)
                       for j in range(20)], JADE, .6 if i%2 else .29)
            trace([(-w*.5,798), (w*.5,798)])
            trace([(-185, 921), (-193, 876), (-156, 818), (-112, 798),
                   (112, 798), (156, 818), (193, 876), (185, 921), (-185, 921)], INK, .23, IVORY)
            for u in (-127, 0, 127):
                disk(u, 1057, 36, GOLD, "#785337")
            block(0, 1002, 24, 55, GOLD, INK)
            levels.extend([(798, self.tr("Plan", "Top")), (1057, self.tr("Bec", "Spout"))])
            radius = min(327, face["free"]*.565)
            if radius > 130:
                theta = [i*pi/64 for i in range(129)]
                trace([(radius*cos(a)*(1-.097*sin(3*a))+47*sin(a),
                        1613+463*sin(a)+17*cos(2*a)+65*cos(a)) for a in theta], GOLD, .64, "#D2DFDB")
                trace([(-.55*radius, 1560), (.17*radius, 1850)], IVORY, .27)
                trace([(-.52*radius, 1490), (.4*radius, 1850)], IVORY, .46)
                if face["free"] >= radius+361:
                    for side in (-1,1):
                        u = side*(radius+234)
                        trace([(u+sgn*(34+80*sin(pi*i/24)**.59), 1436+390*i/24+35*sgn*i/24)
                               for sgn in (1,-1) for i in (range(25) if sgn>0 else range(24,-1,-1))],
                              "#E9C681", .24, GOLD)
                        disk(u, 1625, 60, "#FFF1C7", IVORY)
                    levels.append((1625, self.tr("Globe", "Lamp")))
        else:
            block(0, 7, w-10, 44, "#E4D6BF", INK)
            block(0, 2109, 278, 26, INK, SAND)
            block(0, 2135, 17, 50, GOLD, INK)
            block(-.22*w, 931, 120, 218, INK, SAND)
            for cz in (994, 1104):
                disk(-.22*w, cz, 34, GOLD, IVORY)
                trace([(-.22*w, cz), (-.22*w-31, cz-17)], INK, .26)
            hose = []
            for j in range(37):
                a = j/36
                weights = ((1-a)**3, 3*(1-a)**2*a, 3*(1-a)*a*a, a**3)
                hose.append([sum(k*c for k,c in zip(weights, axis))
                             for axis in ((-270,-335,-24,-84), (1209,218,185,1006))])
            trace(hose, "#DCBA85", .84)
            trace(hose, INK, .56)
            disk(-84,1006,22,GOLD,IVORY)
            block(-270, 1209, 36, 311, INK, SAND)
            sw, u = min(485, w*.528), w*.194
            block(u, 1131, sw, 331, "#4C1D2E", INK)
            for z in (1131,1462):
                block(u, z-13, sw, 26, "#E8DAC1", INK)
            block(u, 1441, sw-28, 8, "#F6CF8D")
            for j in (-1,0,1):
                block(u+sw*.208*j, 1144, 58, 110+j*15, "#3A2020", GOLD)
                block(u+sw*.208*j, 1167, 56, 49, "#E7D7AD")
            if data["screens"]:
                # Two fixed panes looking towards the rear wall, 2.06 m high.
                for a,b in ((-w/2,-450),(450,w/2)):
                    trace([(a,53),(a,2060),(b,2060),(b,53),(a,53)], "#B7DACD", .34)
                    trace([(a+25,53),(b-25,53)], GOLD, .39)
                    mid = (a+b)/2
                    for z in (694, 775):
                        trace([(mid-77,z),(mid+77,z+200)], "#B7DACD", .25)
                self.dim(x(-450), x(450), y0-7, y0, 900)
            levels.extend([(1040, self.tr("Vanne","Valve")), (1462, self.tr("Étag.","Shelf")),
                           (2122, self.tr("Tête","Head"))])
        for z, label in levels:
            self.path([(x1+.4, y(z)), (x1+4, y(z))], shade, .24)
            self.tx(x1+5, y(z)+1.95, str(z), 9.3, BOLD, shade)
            self.tx(x1+5, y(z)-2.75, label, 8.7, REG, SOFT)
        side = {"N":self.tr("Nord","North"), "S":self.tr("Sud","South"),
                "E":self.tr("Est","East"), "W":self.tr("Ouest","West")}[face["face"]]
        axis = f'{face["axis"]:g}'
        self.tx(center, 226, self.tr("Axe depuis l’angle gauche du mur", "Axis from left wall corner")+
                "   /   "+self.tr(axis.replace(".",","),axis)+" mm", 9.5, BOLD, shade, "center")
        self.tx(center, 53, side+"   /   "+self.tr("Emprise","Footprint")+
                f"   {w} × {face['depth']} mm",10,BOLD,shade,"center")

    def draw(self, data, i, revision):
        tr, tx = self.tr, self.tx
        cell, level = data["cell"], data["level"]
        l, b, r, t = data["bounds"]
        k = next(k for k in (25, 30, 40, 50, 75, 100, 200) if r-l <= 100*k and t-b <= 144*k)
        e = next(k for k in (20, 25, 30, 40, 50, 75, 100) if data["height"] <= 144*k)
        # A full-width tray can be wider than the old cropped 1/20
        # panel. Fit the entire rear wall, including dimension callouts.
        span = (data["faces"].get("shower") or {}).get("span", 0)
        shower_scale = next(k for k in (20, 25, 30, 40, 50, 75, 100) if k >= e and span <= 86*k)
        tx(14, 280, "SMK   /   STUDIO MADAJI KHAOULA", 9.2, BOLD, TEAL)
        tx(14, 265, tr("Pièce d’eau", "Bathroom")+f"   /   {level['label']}    ·    {cell['number']:02d}", 24, TITLE)
        tx(406, 280, f"I   /   {i:02d}    ·    A3    ·    {revision}", 10, BOLD, INK, "right")
        tx(406, 265, tr("Étude intérieure   /   Hors exécution", "Interior study   /   Not for construction"),
           10, BOLD, TEAL, "right")
        self.path([(14, 254),(406, 254)], RULE)
        for x, name, scale, color in [(14, tr("Plan intérieur", "Interior plan"), k, TEAL),
                                      (150, "A   /   "+tr("Vasque", "Vanity"), e, JADE),
                                      (285, "B   /   "+tr("Douche", "Shower"), shower_scale, WINE)]:
            tx(x, 242, name, 15, TITLE, color)
            tx(x+121, 242, f"1/{scale}", 10, BOLD, color, "right")
            self.path([(x, 235), (x+121, 235)], color, .38)
        self.plan(data, k)
        self.front(data, "basin", 210.5, e)
        self.front(data, "shower", 345.5, shower_scale)
        for x, color, line1, line2 in [
                (14, TEAL, tr("Cotes intérieures brutes", "Unfinished internal dimensions"),
                 tr("Repères A et B dans le sens du regard.", "Arrows A and B show the viewing direction.")),
                (150, JADE, tr("A   /   Émail forêt et laiton", "A   /   Forest glaze and brass"),
                 tr("Vasque en pierre et plateau en brèche verte.", "Stone bowl and green breccia worktop.")),
                (285, WINE, tr("B   /   Émail grenat et bronze", "B   /   Garnet glaze and bronze"),
                 tr("Deux vitrages fixes et passage central de 900 mm.", "Two fixed panes with a 900 mm central opening.")
                 if data["screens"] else tr("Tablette murale rapportée, sans niche creusée.", "Surface-mounted shelf, no cut into the wall."))]:
            self.box(x, 29, 2, 12, color)
            tx(x+5, 38.5, line1, 10.1, BOLD, color)
            tx(x+5, 31.3, line2, 9.7)
        self.path([(14, 23), (406, 23)], RULE)
        tx(14, 16, tr("Élévations partielles   ·   Deux finitions alternatives   ·   Hauteurs indicatives des axes depuis le sol du niveau, en mm.",
                      "Partial elevations   ·   Two alternative finishes   ·   Indicative fitting centrelines from storey floor, in mm."), 9.6, BOLD, TEAL)
        tx(14, 10, tr("Mobilier et finitions hors IFC. Calepinage, supports, gaines, étanchéité et réseaux à vérifier avant travaux.",
                      "Fixtures and finishes excluded from IFC. Verify tiling, supports, shafts, waterproofing and services before works."), 9.6, REG, SOFT)
        tx(406, 13, tr("A3 à 100 %", "A3 at 100%"), 9.7, BOLD, INK, "right")
        self.out.page.showPage()


def pdf(floors, lang, access):
    """Emit one plate per eligible room, or omit the booklet when none qualify."""
    sheets = list(details(floors, access))
    if not sheets:
        return None
    buf = BytesIO()
    out = _Vector(buf)
    sheet = _Sheet(out, lang)
    out.page.setTitle("SMK / "+sheet.tr("Pièces d’eau", "Bathrooms"))
    revision = digest(floors)[:8].upper()
    for i, data in enumerate(sheets, 1):
        sheet.draw(data, i, revision)
    out.page.save()
    return buf.getvalue()
