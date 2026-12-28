"""Dimensioned parcel studies. Street at y=0, integer mm, no surveyed inference."""

import re
from dataclasses import dataclass, replace
from math import gcd

from shapely import Point, Polygon, box, get_parts, union_all
from shapely.affinity import scale

from plan_changes import _polygon
from plan_geometry import opening
from studio_plan import outline

_NUM = r"\d{1,2}(?:[.,]\d{1,3})?"
_TAG = re.compile(
    r"\b(?:trapez\w*|irregulier\w*|obliques?|pans? coupes?|biais|non rectangulaire|irregular|chamfer\w*|decroche\w*)\b"
)
_EDGE = re.compile(
    r"\b(?:limite (?:laterale )?|cote )?(gauche|droite?) oblique\b|\b(?:limite |cote )?oblique (?:a )?(gauche|droite?)\b"
)
_BACK = re.compile(rf"\b(?:largeur (?:au |du )?)?fond\s*(?:de |: |= )?({_NUM})\s*m\b")
_CUT = re.compile(
    rf"\b(pan coupe|decroche) (?:a l')?avant (?:a )?(gauche|droite?) (?:de )?({_NUM})\s*m?\s*[x*]\s*({_NUM})\s*m\b"
)


def mask(text):
    """Do not mistake an edge or chamfer for the location or size of the court."""
    if not _TAG.search(text):
        return text
    return _EDGE.sub(" ", _CUT.sub(" ", text))


def _mm(v):
    return round(float(v.replace(",", ".")) * 1000)


def read(text, t):
    if not _TAG.search(text):
        return None
    edges, backs, cuts = (
        list(_EDGE.finditer(text)),
        _BACK.findall(text),
        list(_CUT.finditer(text)),
    )
    trap = re.findall(r"\btrapez\w*\b", text)
    if (
        len(edges) == len(backs) == 1
        and not cuts
        and not re.search(
            r"pan coupe|decroche|\bdeux (?:cotes|limites)\b|\bangles? rentrants?\b",
            text,
        )
        and len(re.findall(r"\bobliques?\b", text)) == 1
    ):
        side = edges[0][1] or edges[0][2]
        return "taper", side == "gauche", _mm(backs[0]), 0
    if len(cuts) == 1 and not (edges or backs or trap or _TAG.search(mask(text))):
        kind, side, x, y = cuts[0].groups()
        return (
            "cut" if kind == "pan coupe" else "step",
            side == "gauche",
            _mm(x),
            _mm(y),
        )
    raise ValueError(
        t(
            "Parcelle non rectangulaire. Précisez une limite latérale gauche ou droite oblique et la largeur du fond en mètres, ou un pan coupé avant droit ou gauche avec ses deux cotes. Contour multiple à relever.",
            "Specify one sloping side and the rear width in metres, or a dimensioned front chamfer. Survey complex outlines.",
        )
    )


def _mirror(poly, w, left):
    return scale(poly, xfact=-1, origin=(w / 2, 0)) if left else poly


@dataclass(frozen=True)
class Parcel:
    kind: str
    left: bool
    width: int
    depth: int
    inset: int
    run: int
    shoulder: int = 0

    @property
    def core(self):
        # Full width of the rear edge for a corner court, otherwise reserve
        # one accessible side gallery beyond the unchanged stair and wet stack.
        return self.width - self.inset - (0 if self.shoulder else 1300)

    @property
    def plot(self):
        w, d, x = self.width, self.depth, self.width - self.inset
        if self.kind == "taper":
            pts = [(0, 0), (w, 0), (x, d), (0, d)]
        else:
            pts = [(0, 0), (x, 0)] + ([(x, self.run)] if self.kind == "step" else [])
            pts += [(w, self.run), (w, d), (0, d)]
        return _mirror(Polygon(pts), w, self.left)

    @property
    def buildable(self):
        if not self.shoulder:
            return self.plot
        # A rectangular court meets the real, shorter rear edge. The residual
        # side wedge is explicitly left unbuilt, not counted in the 3x4 court.
        w, d, b, y = self.width, self.depth, self.core, self.shoulder
        top = w - self.inset * y // d
        return _mirror(
            Polygon([(0, 0), (w, 0), (top, y), (b, y), (b, d), (0, d)]), w, self.left
        )

    @property
    def side(self):
        return "left" if self.left else "right"

    def summary(self, t):
        b = self.width - self.inset
        name = t("gauche", "left") if self.left else t("droite", "right")
        if self.kind == "taper":
            spec = t(
                f"Limite oblique à {name}, fond de {b / 1000:g} m",
                f"Sloping {name} side, rear width {b / 1000:g} m",
            )
        else:
            kind = (
                t("Pan coupé", "Chamfer")
                if self.kind == "cut"
                else t("Décroché", "Recess")
            )
            spec = t(
                f"{kind} avant à {name}, façade restante de {b / 1000:g} m",
                f"{kind} at front {name}, remaining frontage {b / 1000:g} m",
            )
        if self.shoulder:
            reserve = (self.plot.area - self.buildable.area) / 1e6
            info = t(
                f"Cour rectangulaire calée sur le fond réel et {reserve:.2f} m² latéraux laissés libres en plus.",
                f"Court aligned to the actual rear edge with an extra {reserve:.2f} m² side setback.",
            )
        else:
            info = t(
                "Galerie latérale proposée à chaque niveau, avec porte coulissante sur palier. Vérifier les vues, les protections et la couverture.",
                "Side gallery at each level with sliding access from the landing. Review views, guarding and cover.",
            )
        return f"{spec} · {self.plot.area / 1e6:g} m². {info}"


def lot_outline(spec, size, t):
    """Use the same measured polygon for area checks and later placement."""
    kind, left, a, b = spec
    w, d = [round(v * 1000) for v in size]
    inset = w - a if kind == "taper" else a
    if not (0 < inset < w and (kind == "taper" or 0 < b < d)):
        raise ValueError(
            t(
                "Cotes incompatibles avec l’emprise. Le fond doit être positif et plus étroit que la rue, la coupe strictement intérieure.",
                "Check the plot dimensions. Rear width must be positive and narrower than the frontage, cuts strictly internal.",
            )
        )
    return Parcel(kind, left, w, d, inset, b)


def layout(spec, size, court, side, t):
    lot = lot_outline(spec, size, t)
    if side == "center":
        raise ValueError(
            t(
                "Patio intérieur et limite oblique à étudier sur relevé.",
                "Survey required for combined internal patio and irregular site.",
            )
        )
    if (side == "left") == lot.left:
        # Find an exact lattice point on the boundary, not a rounded
        # intersection protruding beyond the parcel.
        d, inset = lot.depth, lot.inset
        step = d // gcd(d, inset)
        y = (min(3600, d - round(court[1] * 1000) - 2200) // step) * step
        if lot.kind != "taper" or y < 1600 or lot.width - inset <= round(court[0] * 1000):
            raise ValueError(
                t(
                    "Cour et coupe du même côté non résolues à ces cotes. Étudiez le côté opposé ou fournissez un contour détaillé.",
                    "Same-side court and cut not resolved. Try the opposite corner or supply a detailed survey.",
                )
            )
        return replace(lot, shoulder=y)
    return lot


def _court(s, plan):
    """Rebuild the requested notch on the *rear* boundary, in street coordinates."""
    profile = plan.get("footprint") or {}
    left = s.left if s.shoulder else not s.left
    if (profile.get("shape") != "L" or profile.get("edge") != "north"
            or profile.get("side") != ("west" if left else "east")):
        raise ValueError("court side")
    width, depth = profile["notch_width_mm"], profile["notch_depth_mm"]
    setback = s.inset if s.shoulder else 0
    x = setback if left else s.width - setback - width
    expected = [x, s.depth - depth, x + width, s.depth]
    if width <= 0 or depth <= 0 or plan.get("court_mm") != expected:
        raise ValueError("court position or dimensions")
    return box(*expected)


def shell(plan):
    """Rebuild the outer mask from parameters, rather than trusting cached vertices."""
    s = Parcel(**plan["parcel"])
    if (
        plan["plot_mm"] != [list(p) for p in _polygon(s.plot)]
        or not s.plot.covers(s.buildable)
        or s.core <= 0
    ):
        raise ValueError("parcel")
    void = _court(s, plan)
    if not s.buildable.covers(void):
        raise ValueError("court")
    exterior = s.buildable.difference(void)
    # Inward offset on the local millimetre grid. Round the sloped face
    # conservatively, so the normal depth of the masonry never drops below 200.
    inner = exterior.buffer(-round(plan["envelope"]["wall"] * 1000), join_style="mitre")
    pts = _polygon(inner)
    for i, (x, y) in enumerate(pts):
        if not inner.covers(Point(x, y)):
            direction = 1 if s.left else -1
            for dx in range(1, 6):
                if inner.covers(Point(x + direction * dx, y)):
                    pts[i] = (x + direction * dx, y)
                    break
    inner_mm = Polygon(pts)
    if (
        not inner_mm.is_valid
        or not inner.buffer(0.00001).covers(inner_mm)
        or inner_mm.boundary.distance(exterior.boundary) < 199.999
    ):
        raise ValueError("wall thickness")
    return exterior, inner_mm


def _slide(p, gallery, face, left, d):
    """Pocket on gallery side, jambs 50 mm, minimum 800 mm clear."""
    i = p["level"]["landing_cell"]
    hall = Polygon(next(c["polygon"] for c in p["cells"] if c["number"] == i))
    lo, hi = round(hall.bounds[1]), round(hall.bounds[3])
    clear = min(900, hi - lo - 200)
    y = (lo + hi - clear - 100) // 2
    end = y + clear + 100
    wall = face - 100 if left else face
    if clear < 800 or not hall.covers(
        box(
            face if left else face - 800, y + 50, face + 800 if left else face, end - 50
        )
    ):
        raise ValueError("landing")
    op = opening("door", i, gallery, [wall, y, wall + 100, end], clear, sliding=True)
    p["openings"].append(op)
    layer = p["geometry"]["doors"]
    track = wall - 24 if left else wall + 124
    for pos in (y, end - 50):
        layer.append(outline(wall, pos, wall + 100, pos + 50))
    for pos in (y + 50, end - 50):
        layer.append(outline(track - 16, pos, track + 16, pos + clear))
    p["dimensions"].append((1, y + 50, end - 50, wall + 50, wall))
    for piece in get_parts(
        box(wall, 200, wall + 100, d - 200).difference(box(*op["box"]))
    ):
        p["geometry"]["partitions"].append(_polygon(piece))
    return op


def adapt(p, s, lang):
    """Fit a verified orthogonal core to the measured lot, then re-audit it."""
    from dataclasses import asdict

    from shapely.ops import polylabel

    from comfort import _reach, review
    from dining import dining_valid
    from extended_geometry import envelope_shapes
    from plan_geometry import reflect
    from plan_quality import audit
    from stepped_levels import _measures

    w, d, offset = s.width, s.depth, s.width - s.core
    old, inside = envelope_shapes(p)
    if s.left:
        reflect(p, east=True)
    p["width"] = p["envelope"]["width"] = w / 1000
    if s.left:
        from shapely.affinity import translate

        reflect(p, east=True)
        old, inside = translate(old, offset), translate(inside, offset)
        for bounds in (p["court_mm"], p["level"]["stairs"]["box"]):
            bounds[0] += offset
            bounds[2] += offset
    p.update(parcel=asdict(s), plot_mm=[list(v) for v in _polygon(s.plot)])
    outer, inner = shell(p)
    if not inner.covers(inside):
        raise ValueError("core")
    p["dimensions"][0] = (0, 0, w, 100, 100)
    p["dimensions"][1] = (
        1,
        0,
        d,
        100 if not s.left else w - 100,
        100 if not s.left else w - 100,
    )
    geom = p["geometry"]
    op = None
    if s.shoulder:
        # Add a measured street-side alcove only to one existing front room.
        wing = inner.difference(inside)
        adjacent = [
            c for c in p["cells"] if Polygon(c["polygon"]).intersection(wing).length > 1
        ]
        if len(adjacent) != 1:
            raise ValueError("alcove")
        cell = adjacent[0]
        extended = Polygon(cell["polygon"]).union(wing)
        cell.update(
            polygon=_polygon(extended),
            area_mm2=extended.area,
            area=round(extended.area / 1e6, 2),
        )
        if cell["automatic"]:
            cell["requested"] = cell["area"]
        geom["limits"].append(_polygon(s.plot) + [_polygon(s.plot)[0]])
    else:
        face = offset + 200 if s.left else s.core - 200
        div = box(
            face - 100 if s.left else face, 200, face if s.left else face + 100, d - 200
        )
        gallery = inner.difference(inside.union(div))
        index = max(c["number"] for c in p["cells"]) + 1
        label = polylabel(gallery, tolerance=25)
        area = round(gallery.area / 1e6, 2)
        p["cells"].append(
            dict(
                number=index,
                role="terrace",
                group="terrace",
                master=False,
                name="Galerie latérale" if lang == "fr" else "Side gallery",
                polygon=_polygon(gallery),
                label=(round(label.x), round(label.y)),
                area_mm2=gallery.area,
                area=area,
                requested=area,
                automatic=True,
            )
        )
        op = _slide(p, index, face, s.left, d)
    apertures = union_all(
        [box(*o["box"]) for o in p["openings"] if not o["a"] or not o["b"]]
    )
    ring = outer.difference(inner).difference(apertures)
    if any(q.interiors for q in get_parts(ring)):
        # Continuous parapet at roof level. Split through the orthogonal
        # frontage, never through the oblique segment.
        from shapely import LineString
        from shapely.ops import split

        near = offset + 450 if s.left else s.core - 450
        ring = split(ring, LineString([(near, -1), (near, d + 1)]))
    geom["walls"] = [_polygon(part) for part in get_parts(ring) if part.area]
    rear = w - s.inset if s.kind == "taper" else w
    if s.kind == "taper":
        p["dimensions"].append(
            (0, w - rear if s.left else 0, w if s.left else rear, d - 400, d)
        )
    else:
        x = s.inset if s.left else w - s.inset
        p["dimensions"].extend(
            [
                (0, min(x, 0 if s.left else w), max(x, 0 if s.left else w), 400, 0),
                (1, 0, s.run, 400 if s.left else w - 400, 0 if s.left else w),
            ]
        )
    p["footprint_area"] = outer.area / 1e6
    p["internal_area"] = inner.area / 1e6
    p["covered_area"] += (
        (outer.area - old.area) / 1e6 if p["level"]["stairs"]["up"] else 0
    )
    for key, exclude in [
        ("area", ()),
        ("indoor_area", ("terrace",)),
        ("usable_area", ("stairs", "terrace")),
    ]:
        p[key] = round(
            sum(c["area_mm2"] for c in p["cells"] if c["role"] not in exclude) / 1e6, 2
        )
    p["outdoor"] = round(
        sum(c["area_mm2"] for c in p["cells"] if c["role"] == "terrace") / 1e6, 2
    )
    p["quality"] = _measures(p)
    p["issues"] = audit(p, lang) + review(p, lang)
    if any(
        z["severity"] == "critical" or z["id"] in ("FITTING_ACCESS", "APPROACH_SWING")
        for z in p["issues"]
    ):
        raise ValueError(str(p["issues"][:2]))
    if p.get("furnishing") and not dining_valid(p):
        raise ValueError("table")
    if op:
        floors = {c["number"]: Polygon(c["polygon"]) for c in p["cells"]}
        walk = _reach(
            p, floors, union_all([Polygon(o["polygon"]) for o in p["objects"]])
        )
        if walk.is_empty or walk.distance(box(*op["box"]).centroid) > 0.01:
            raise ValueError("passage")


def fit(variant, parcel, lang):
    floors = variant["floors"]
    for p in floors:
        adapt(p, parcel, lang)
    if len({tuple(p["level"]["stairs"]["box"]) for p in floors}) != 1:
        raise ValueError("stair")
    variant["usable_area"] = round(sum(p["usable_area"] for p in floors), 2)
