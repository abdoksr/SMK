"""Recognise titled orthographic views in a vector drawing, in model metres.

The results are projected extents and graphical clues, not reconstructed BIM
objects. No drawing template, project coordinates or parcel IDs are used.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from sheet_reader import PT, Path, SheetError, bounds, is_dimension, normalize, segments


@dataclass
class View:
    kind: str
    label: str
    rect: tuple
    walls: list = field(default_factory=list)
    swings: list = field(default_factory=list)
    frames: list = field(default_factory=list)
    levels: list = field(default_factory=list)
    heights: list = field(default_factory=list)
    skew: bool = False
    section_height: float | None = None
    slab_rows: list = field(default_factory=list)
    exclude: set = field(default_factory=set)

    def summary(self, count):
        a, b, c, d = self.rect
        return dict(
            kind=self.kind,
            label=self.label,
            width_m=round(c - a, 2),
            depth_m=round(d - b, 2),
            walls=len(self.walls),
            doors=len(self.swings),
            windows=len(self.frames),
            dimensions=count,
        )


def metric(paths, words, scale):
    ratio = scale / (1000 * PT)

    def convert(path):
        points = tuple((round(x * ratio, 5), round(y * ratio, 5)) for x, y in path.points)
        return Path(path.layer, points, path.filled, path.arc, bounds(points))

    return (
        [convert(p) for p in paths],
        [(normalize(s), x * ratio, y * ratio, u * ratio, v * ratio) for s, x, y, u, v in words],
    )


def _recognise(text):
    if text.startswith(("PLANDEFONDATION", "PLANFONDATION", "FONDATIONS")):
        return "foundation", "Fondations"
    if text.startswith(("ELEVATION", "FACADE")):
        return "facade", "Façade"
    if text.startswith("COUPE"):
        return "section", "Coupe"
    text = text.removeprefix("PLAN")
    if text.startswith(("RDC", "REZDECHAUSSEE")):
        return "floor", "RDC"
    if text.startswith(("TERRASSE", "TOITURE")):
        return "roof", "Terrasse"
    match = re.match(r"(?:R\+(\d{1,2})|(\d{1,2})(?:ER|EME|E)?ETAGE)", text)
    if match:
        return "floor", "R+" + (match[1] or match[2])


def titles(words):
    """Join split labels (including R DC) without exposing free text."""
    labels = []
    candidates = sorted(
        (w for w in words if 0.15 < w[4] - w[2] < 1.35 and w[3] - w[1] > 0.045), key=lambda w: w[1]
    )
    for s, x, y, u, v in candidates:
        if not re.match(r"^(PLAN|REZ|RDC|R\+|ELEVATION|FACADE|COUPE|FONDATIONS)", s):
            continue
        if any(abs(y - b) < 0.35 and a <= x <= end + 0.1 for _, _, a, b, end in labels):
            continue
        run = s
        for t, i, j, k, l in candidates:
            if i >= u - 0.025 and i - u < max(0.45, (v - y) * 1.8) and abs(j - y) < 0.14:
                run += t
                u = k
        tag = _recognise(re.sub(r"[^A-Z0-9+]", "", run))
        if tag:
            labels.append((*tag, x, y, u))
        if len(labels) > 32:
            raise SheetError("Trop de vues sur la feuille. Isolez un bâtiment.")
    return sorted(labels, key=lambda t: (round(t[3]), t[2]))


def _inside(p, rect, extra=0):
    x, y, u, v = rect
    return x - extra <= p[0] <= u + extra and y - extra <= p[1] <= v + extra


def _wall(path):
    x, y, u, v = path.bounds
    a, b = sorted((u - x, v - y))
    return (
        not path.arc
        and 0.065 <= a <= 0.5
        and b >= 0.16
        and 4 <= len(path.points) <= 14
        and path.points[0] == path.points[-1]
        and len(list(segments(path))) >= 3
    )


def _clusters(shapes, axis=0):
    group = []
    last = -1e6
    for p in sorted(shapes, key=lambda p: p.bounds[axis]):
        if group and p.bounds[axis] > last + 0.28:
            yield group
            group = []
        group.append(p)
        last = max(last, p.bounds[axis + 2])
    if group:
        yield group


def _box(group):
    return bounds(pt for p in group for pt in (p.bounds[:2], p.bounds[2:]))


def _frame(box, details):
    """Two or more short rails enclosed within a thick wall outline."""
    x, y, u, v = box
    long = max(u - x, v - y)
    if not 0.38 <= long <= 4.5:
        return False
    vert = v - y > u - x
    total = 0
    for a, b, c, d in details:
        if not (_inside((a, b), box, 0.012) and _inside((c, d), box, 0.012)):
            continue
        width, height = (d - b, c - a) if vert else (c - a, d - b)
        if 0.012 <= height <= 0.085 and width > 0.09:
            total += width
    return total >= long * 0.55


def _observations(words):
    marks = []
    for s, x, y, u, v in words:
        if s not in ("H.S.D", "HSD", "+") and not re.fullmatch(r"\+\d{1,2}[.,]\d\d?", s):
            continue
        value = s[1:] if s.startswith("+") else ""
        if not value:
            # Archicad may split "+", "3", "." and "15" into separate glyphs.
            cursor = u
            for i, k, t in sorted(
                (i, k, t)
                for t, i, j, k, l in words
                if u - 0.035 < i < u + 1.4 and abs(l - v) < 0.06 and re.fullmatch(r"[0-9.,]{1,6}", t)
            ):
                if i - cursor > 0.16:
                    break
                value += t
                cursor = k
                if re.fullmatch(r"\d{1,2}[.,]\d\d", value):
                    break
            if not re.fullmatch(r"\d{1,2}[.,]\d\d?", value):
                continue
        marks.append((s.startswith("+"), x, y, float(value.replace(",", "."))))
    return marks


def _floor(group, paths, labels, marks):
    rect = _box(group)
    x, y, u, v = rect
    if min(u - x, v - y) < 2 or len(group) < 3:
        return
    matches = [
        (abs(b - v) + abs(a - x) * 0.4, kind, name)
        for kind, name, a, b, end in labels
        if kind in ("floor", "roof") and x - 1 < a < u and v - 0.1 < b < v + 4.5
    ]
    if not matches:
        return
    _, kind, name = min(matches)
    view = View(kind, name, rect)
    details = set()
    for p in paths:
        a, b, c, d = p.bounds
        if not _inside(((a + c) / 2, (b + d) / 2), rect, 0.10):
            continue
        if p.arc and 0.48 <= c - a <= 1.65 and abs(c - a - d + b) < 0.04:
            view.swings.append(p.bounds)
        if not p.arc and min(c - a, d - b) > 0.01 and max(c - a, d - b) > 0.09:
            details.add(p.bounds)
    view.swings = sorted(set(view.swings))
    view.walls = sorted({p.bounds for p in group})
    view.frames = [
        b
        for b in view.walls
        if _frame(b, details)
        and not any(
            _inside(((a + c) / 2, (b1 + d) / 2), b, 0.05)
            or (
                max(0, max(a, b[0]) - min(c, b[2])) < 0.035
                and max(0, max(b1, b[1]) - min(d, b[3])) < 0.035
                and min(c, b[2]) - max(a, b[0]) + min(d, b[3]) - max(b1, b[1]) > 0.26
            )
            for a, b1, c, d in view.swings
        )
    ]
    view.exclude = {
        p.bounds
        for p in group
        if any(
            min(abs(a - c), abs(b - d)) > 0.006 and max(abs(a - c), abs(b - d)) > 0.3
            for (a, b), (c, d) in zip(p.points, p.points[1:])
        )
    }
    view.skew = bool(view.exclude)
    # Irregular cutouts and short wall ends do not define clear spans.
    view.exclude.update(p.bounds for p in group if len(p.points) > 6)
    for level, a, b, num in marks:
        if _inside((a, b), rect):
            (view.levels if level else view.heights).append(num)
    return view


def _other_views(paths, labels, marks):
    # Projected drawing spans only. Ground lines and foundation returns in
    # sections are not the permit height and are never dimensioned as such.
    edges = [
        s
        for p in paths
        if not p.arc
        and not is_dimension(p.layer)
        and (not p.layer or "DRAFTING" in p.layer or "DESSIN" in p.layer)
        for s in segments(p)
        if s[2] - s[1] >= 1.55
    ]
    for kind, name, x, y, end in labels:
        if kind not in ("facade", "section", "foundation"):
            continue
        left = x - 1.35
        right = min([a - 1.35 for _, _, a, b, _ in labels if abs(b - y) < 1.4 and a > x + 0.8] + [x + 27])
        top = max([b + 0.7 for _, _, a, b, _ in labels if b < y - 2.5] + [max(0, y - 35)])
        region = (left, top, right, y - 0.08)
        lines = []
        for vert, a, b, c in edges:
            start, stop = ((c, a), (c, b)) if vert else ((a, c), (b, c))
            if _inside(start, region) and _inside(stop, region):
                lines.append((start, stop))
        if len(lines) < 3:
            continue
        rect = bounds(pt for line in lines for pt in line)
        if min(rect[2] - rect[0], rect[3] - rect[1]) < 2:
            continue
        if kind == "foundation":
            # Keep only the repeated perimeter nearest the heading. The site
            # map and title block often share the same drafting layer.
            pairs = {}
            for (a, b), (c, d) in lines:
                if b == d and c - a > 2 and a < end and c > x:
                    pairs.setdefault((round(a, 2), round(c, 2)), set()).add(b)
            frames = [
                (c - a, a, min(ys), c, max(ys)) for (a, c), ys in pairs.items() if max(ys) - min(ys) > 2
            ]
            if not frames:
                continue
            _, a, b, c, d = max(frames)
            rect = (a, b, c, d)
        if kind == "facade":
            # Longer edges are more reliable than projecting sun shades.
            horiz = [(b - a, a, b) for (a, y0), (b, y1) in lines if y0 == y1]
            if horiz:
                _, a, b = max(horiz)
                rect = (a, rect[1], b, rect[3])
        view = View(kind, name, rect)
        if kind == "section":
            # Graphical span from the lowest repeated slab to the top
            # horizontal. Do not use the bottom of the ground hatch.
            rows = [(a, b, c) for (a, b), (c, d) in lines if b == d and c - a > 2.5]
            for a, b, c in sorted(rows, key=lambda r: -r[1]):
                stack = {round(y, 2) for x, y, z in rows if abs(x - a) < 0.04 and y <= b}
                if sum(2.1 < b - y < 4.8 for y in stack) >= 2 and any(5 < b - y < 8 for y in stack):
                    top = min(y for _, y, _ in rows)
                    view.section_height = round(b - top, 2)
                    # Slab upper faces are paired with parallel soffits.
                    slabs = [
                        n for n in sorted(stack) if n < b - 1 and any(0.10 < z - n < 0.36 for z in stack)
                    ]
                    cuts = [top, *slabs, b]
                    if len(cuts) >= 4 and all(2.1 < j - i < 4.8 for i, j in zip(cuts, cuts[1:])):
                        view.slab_rows = cuts
                    break
        view.levels = [n for level, a, b, n in marks if level and _inside((a, b), region, 0.15)]
        yield view


def recognise(paths, words):
    labels = titles(words)
    structural = [
        p for p in paths if not is_dimension(p.layer) and re.search(r"BEARING|STRUCTUR|MURS?\b|WALL", p.layer)
    ]
    source = structural or [p for p in paths if not p.layer]
    walls = [p for p in source if p.filled and _wall(p)]
    if not walls and structural:
        walls = [p for p in structural if _wall(p)]
    if len(walls) > 2500:
        raise SheetError("Trop de contours. Exportez un seul bâtiment.")
    views = []
    marks = _observations(words)
    for col in _clusters(walls):
        for group in _clusters(col, 1):
            floor = _floor(group, source, labels, marks)
            if floor:
                views.append(floor)
    views += list(_other_views(paths, labels, marks))
    return views


def metres(value):
    return f"{value:.2f}".replace(".", ",")


def checks(views):
    def alert(msg):
        return dict(severity="warning", message=msg)

    ground = next((v for v in views if v.label == "RDC"), None)
    for key, title in [
        ("floor", "plan de niveau"),
        ("facade", "façade"),
        ("section", "coupe"),
        ("foundation", "plan de fondations"),
    ]:
        if not any(v.kind == key for v in views):
            yield alert(
                f"Aucun {title} identifié."
                if key in ("floor", "foundation")
                else f"Aucune {title} identifiée."
            )
    if any(v.skew for v in views):
        yield alert(
            "Murs obliques repérés. Les portées des vues sont projetées sur les axes. Les longueurs obliques sont à relever dans le fichier source."
        )
    if ground:
        for v in views:
            if v.kind not in ("foundation", "facade"):
                continue
            span, ref = v.summary(0), ground.summary(0)
            for a in ["width_m", "depth_m"][: 2 if v.kind == "foundation" else 1]:
                if abs(span[a] - ref[a]) > 0.10:
                    axis = "Largeur" if a == "width_m" else "Profondeur"
                    yield alert(
                        f"{axis} projetée à rapprocher. RDC {metres(ref[a])} m, {v.label.lower()} {metres(span[a])} m. Vérifier les axes, débords et retraits."
                    )
    for v in views:
        if v.kind != "floor":
            continue
        if len(set(v.heights)) > 1:
            values = " / ".join(f"{h:.2f}".replace(".", ",") for h in sorted(set(v.heights))[:6])
            yield alert(f"{v.label} · Hauteurs sous dalle différentes ({values} m). Vérifier la coupe.")
        if v.levels:
            ref, count = Counter(v.levels).most_common(1)[0]
            if count > 1:
                for n in sorted(set(v.levels)):
                    if ground and n in ground.levels and v != ground and v.levels.count(n) == 1:
                        # Isolated ground markers in upper levels often label an open courtyard.
                        continue
                    if abs(n - ref) > 0.05:
                        yield alert(
                            f"{v.label} · Repère +{metres(n)} m à contrôler face au repère majoritaire +{metres(ref)} m. Un décalage de niveau peut être volontaire."
                        )
    story = {}
    for f in views:
        if f.kind == "floor" and f.levels:
            n, count = Counter(f.levels).most_common(1)[0]
            if count >= 2:
                story[f.label] = n
    ordered = sorted(story, key=lambda label: 0 if label == "RDC" else int(label[2:]))
    for a, b in zip(ordered, ordered[1:]):
        if story[a] >= story[b]:
            yield alert(
                f"{a} et {b} · Les repères principaux ne progressent pas (+{metres(story[a])} et +{metres(story[b])} m). Recaler ces niveaux sur la coupe."
            )
    for v in views:
        if v.kind == "facade" and len(v.levels) >= 3:
            for section in views:
                h = section.section_height
                delta = max(v.levels) - min(v.levels)
                if h and abs(h - delta) > 0.05:
                    yield alert(
                        f"Coupe et façade · Portée graphique estimée de {metres(h)} m sur la coupe, entre les horizontales repérées. Écart des altitudes extrêmes en façade de {metres(delta)} m. Vérifier les repères de départ et de toiture."
                    )
    for v in views:
        if v.kind not in ("facade", "section") or len(v.levels) < 2:
            continue
        for val in sorted(set(story.values())):
            if min(abs(val - k) for k in v.levels) > 0.05:
                names = " et ".join(label for label in ordered if story[label] == val)
                yield alert(
                    f"{names} · Le repère majoritaire +{metres(val)} m ne correspond à aucun repère lu sur la {v.label.lower()}."
                )
