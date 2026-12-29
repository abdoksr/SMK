"""Geometry from one vector sheet. Coordinates are physical PDF points, Y down.

Only painted paths are considered. A scanned page, nested CAD form or an
ambiguous scale must never be treated as an independently measured plan.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
from math import isfinite

import pypdfium2 as pdfium
from pypdf import PdfReader
from pypdf.generic import DictionaryObject


def mult(x, y):
    a, b, c, d, e, f = x
    g, h, i, j, k, l = y
    return a * g + b * i, a * h + b * j, c * g + d * i, c * h + d * j, e * g + f * i + k, e * h + f * j + l


PT = 72 / 25.4
SCALES = (20, 25, 50, 75, 100, 125, 150, 200, 250, 500)
LIMIT = 8 * 1024 * 1024


class SheetError(ValueError):
    pass


def normalize(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper().strip()


@dataclass(frozen=True, slots=True)
class Path:
    layer: str
    points: tuple
    filled: bool
    arc: bool
    bounds: tuple


def bounds(points):
    xx, yy = zip(*points)
    return min(xx), min(yy), max(xx), max(yy)


def segments(path):
    for start, end in zip(path.points, path.points[1:]):
        x, y = start
        u, v = end
        dx, dy = abs(u - x), abs(v - y)
        length = max(dx, dy)
        if length > 0.08 and min(dx, dy) <= max(0.012, 0.012 * length):
            if dx > dy:
                yield 0, min(x, u), max(x, u), (y + v) / 2
            else:
                yield 1, min(y, v), max(y, v), (x + u) / 2


def _texts(data):
    with pdfium.PdfDocument(data) as doc:
        page = doc[0]
        text = page.get_textpage()
        words = []
        height = page.get_height()
        for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_TEXT]):
            if len(words) >= 12000:
                raise SheetError("Trop de textes. Isolez la feuille à examiner.")
            obj.textpage = text
            s = obj.extract().strip()
            if not s:
                continue
            a, b, g, h = obj.get_bounds()
            words.append((s[:200], a, height - h, g, height - b))
        return words


def _paint(page, layers):
    """Walk standard PDF vector operations without rasterising the original."""
    height = float(page.mediabox.height)
    mat = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    stack, groups, paths, points = [], [], [], []
    arc = False

    def transform(x, y):
        a, b, c, d, e, f = mat
        pt = (a * x + c * y + e, height - (b * x + d * y + f))
        if not all(isfinite(n) and abs(n) < 1e7 for n in pt):
            raise SheetError("Coordonnées du PDF hors plage.")
        return pt

    stream = page.get_contents()
    if stream is None or len(stream.get_data()) > 12 * 1024**2:
        raise SheetError("Flux vide ou trop complexe. Exportez une feuille isolée.")
    for num, (v, op) in enumerate(stream.operations):
        if num > 520000 or len(points) > 12000 or len(stack) + len(groups) > 512:
            raise SheetError("Trop de tracés. Isolez un niveau.")
        if op == b"q":
            stack.append(mat)
        elif op == b"Q":
            mat = stack.pop()
        elif op == b"cm":
            mat = mult(tuple(map(float, v)), mat)
        elif op in (b"BDC", b"BMC"):
            groups.append(layers.get(str(v[1]), "") if len(v) > 1 else "")
        elif op == b"EMC":
            groups.pop()
        elif op == b"re":
            x, y, w, h = map(float, v)
            points.extend(
                [
                    transform(x, y),
                    transform(x + w, y),
                    transform(x + w, y + h),
                    transform(x, y + h),
                    transform(x, y),
                ]
            )
        elif op in (b"m", b"l", b"c", b"v", b"y"):
            if op == b"m" and points:
                points.append(None)
            points.append(transform(float(v[-2]), float(v[-1])))
            arc |= op in (b"c", b"v", b"y")
        elif op == b"h" and points and points[0] is not None:
            if None not in points:
                points.append(points[0])
        elif op in (b"S", b"s", b"B", b"B*", b"b", b"b*", b"f", b"F", b"f*", b"n"):
            if op != b"n" and len(points) > 1:
                lay = next((t for t in reversed(groups) if t), "")
                fill = op not in (b"S", b"s")
                run = []
                for pt in points + [None]:
                    if pt is not None:
                        run.append(pt)
                    else:
                        if len(run) > 1:
                            if (fill or op in (b"s", b"b", b"b*")) and run[-1] != run[0]:
                                run.append(run[0])
                            paths.append(Path(lay, tuple(run), fill, arc, bounds(run)))
                        run = []
            arc, points = False, []
    if stack or groups or len(paths) > 80000:
        raise SheetError("Structure PDF non prise en charge.")
    return paths


def load(data):
    if len(data) > LIMIT or not data.startswith(b"%PDF-"):
        raise SheetError("Choisissez un PDF de 8 Mio maximum.")
    reader = PdfReader(BytesIO(data))
    if reader.is_encrypted or len(reader.pages) != 1:
        raise SheetError("Exportez une seule planche PDF non protégée.")
    page = reader.pages[0]
    if (
        page.rotation
        or list(page.cropbox) != list(page.mediabox)
        or any(page.mediabox.lower_left)
        or page.user_unit != 1
        or not 50
        <= min(page.mediabox.width, page.mediabox.height)
        <= max(page.mediabox.width, page.mediabox.height)
        <= 6000
    ):
        raise SheetError("Exportez une page sans rotation ni recadrage et avec une unité PDF standard.")
    root = reader.root_object
    if (
        any(k in root for k in ("/OpenAction", "/AA", "/AcroForm", "/Names", "/Collection"))
        or "/AA" in page
        or page.get("/Annots")
    ):
        raise SheetError(
            "Exportez une copie simple sans liens, pièces jointes, formulaires ni annotations interactives."
        )
    resources = page["/Resources"]
    props = resources.get("/Properties", {})
    if hasattr(props, "get_object"):
        props = props.get_object()
    if "/SMKP25" in props or "/SMKP25" in resources.get("/Font", DictionaryObject()).get_object():
        raise SheetError("Cette copie est déjà cotée par SMK. Reprenez la feuille d’origine.")
    lookup = {
        str(k): (str(v.get_object().get("/Name", "")), v.idnum)
        for k, v in props.items()
        if hasattr(v, "idnum")
    }
    flags = root.get("/OCProperties", DictionaryObject()).get_object()
    defaults = flags.get("/D", DictionaryObject()).get_object()
    if defaults.get("/BaseState", "/ON") != "/ON":
        raise SheetError("Exportez une copie sans calques masqués.")
    hidden = {v.idnum for v in defaults.get("/OFF", [])}
    layers = {k: normalize(name) for k, (name, num) in lookup.items()}
    if any(num in hidden for name, num in lookup.values()):
        raise SheetError(
            "Des calques sont déjà masqués. Exportez uniquement les calques visibles depuis le logiciel de dessin."
        )
    paths = _paint(page, layers)
    return reader, paths, _texts(data), lookup


def is_dimension(name):
    return "COTATION" in name or "DIMENSION" in name


def infer_scale(paths, words):
    """Independent labels close to an aligned dimension line, never the title block."""
    votes = Counter()
    samples = {n: set() for n in SCALES}
    nums = []
    for word, x, y, u, v in words:
        if not re.fullmatch(r"\d{1,4}(?:[.,]\d{1,2})?", word):
            continue
        mm = float(word.replace(",", ".")) * (1000 if "," in word or "." in word else 10)
        if 500 <= mm <= 30000:
            nums.append((mm, (x + u) / 2, (y + v) / 2, max(0.1, min(u - x, v - y))))
    for path in paths:
        if not is_dimension(path.layer) or path.arc:
            continue
        for vert, a, b, c in segments(path):
            if b - a < 2:
                continue
            for mm, x, y, font in nums:
                along, cross = (y, x) if vert else (x, y)
                if abs(cross - c) > font * 2.3 or abs(along - (a + b) / 2) > (b - a) * 0.23:
                    continue
                estimate = mm * PT / (b - a)
                for n in SCALES:
                    if abs(estimate / n - 1) < 0.013:
                        samples[n].add((mm, round(x, 2), round(y, 2)))
    votes.update({n: len(ss) for n, ss in samples.items() if ss})
    if not votes:
        return None, 0, False
    best, nb = votes.most_common(1)[0]
    mixed = sum(v >= 3 for v in votes.values()) > 1
    if mixed or nb < 3 or len({x[0] for x in samples[best]}) < 2:
        return None, nb, mixed
    return best, nb, mixed
