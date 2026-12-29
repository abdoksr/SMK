"""Draft a non-destructive dimension layer. The PDF is never rendered to pixels."""

from collections import defaultdict
from dataclasses import dataclass
from io import BytesIO

import pypdfium2 as pdfium
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    TextStringObject,
)
from pypdf.generic import NameObject as N
from reportlab.pdfbase.pdfmetrics import stringWidth
from sheet_geometry import metres
from sheet_reader import PT, SheetError, is_dimension, segments

LAYER = "SMK - Cotes indicatives (m) - Hors depot"
FONT = 0.20  # model metres, 2 mm on paper at 1/100


def _flip(r):
    return r[1], r[0], r[3], r[2]


def _meets(a, b, gap=0.025):
    return min(a[2], b[2]) + gap > max(a[0], b[0]) and min(a[3], b[3]) + gap > max(a[1], b[1])


@dataclass(frozen=True)
class Mark:
    vertical: bool
    a: float
    b: float
    cross: float
    base: float | None = None

    @property
    def text(self):
        return metres(self.b - self.a)

    @property
    def start(self):
        return (self.a + self.b - stringWidth(self.text, "Helvetica", FONT)) / 2

    def area(self, label=False):
        rect = (
            (self.start - 0.03, self.cross - 0.225, self.a + self.b - self.start + 0.03, self.cross - 0.03)
            if label
            else (self.a - 0.04, self.cross - 0.065, self.b + 0.04, self.cross + 0.065)
        )
        return _flip(rect) if self.vertical else rect


def _inner(view, vert):
    """Slice parallel faces. Do not dimension the bounding box of a slanted wall."""
    boxes = [(_flip(b) if vert else b, b in view.exclude) for b in view.walls]
    positions = sorted({k for (_, y, _, v), _ in boxes for k in (y, v)})
    options = defaultdict(list)
    for low, high in zip(positions, positions[1:]):
        if high - low < 0.32:
            continue
        hits = sorted((a, c, skip) for (a, y, c, v), skip in boxes if y <= low + 0.002 and v >= high - 0.002)
        if not hits:
            continue
        left = hits[0][1]
        previous = hits[0][2]
        for a, c, skip in hits[1:]:
            if a - left >= 0.69 and not (skip or previous):
                for f in (0.5, 0.32, 0.68, 0.17, 0.86):
                    line = low + (high - low) * f
                    if low + 0.24 < line < high - 0.09:
                        options[left, a].append((high - low - abs(f - 0.5), Mark(vert, left, a, line)))
            if c > left:
                left, previous = c, skip
    for key in sorted(options, key=lambda k: k[1] - k[0]):
        yield [m for _, m in sorted(options[key], key=lambda x: -x[0])]


def _intervals(view, vert, start, first, last):
    """Projection of wall ends or jambs at the actual outer edge only."""
    cuts = {first, last}
    for box in view.walls:
        if box in view.exclude:
            continue
        a, b, c, d = _flip(box) if vert else box
        if min(abs(start - b), abs(start - d)) < 0.009 and d - b <= 0.5 and c - a >= 0.15:
            cuts.update((a, c))
    points = sorted(cuts)
    return [(a, b) for a, b in zip(points, points[1:]) if b - a >= 0.66 and b - a < last - first - 0.05]


class Layout:
    def __init__(self, width, height, paths, words, data=None):
        # A tiny occupancy map supplies only a ranking of free label locations.
        # All coordinates and the exported background remain vector geometry.
        self.coverage = None
        if data:
            with pdfium.PdfDocument(data) as doc:
                page = doc[0]
                zoom = min(2300 / max(page.get_size()), 42 * width / page.get_width())
                bitmap = page.render(scale=zoom, grayscale=True)
                self.coverage = bitmap.to_pil().convert("L")
                bitmap.close()
            self.rx = self.coverage.width / width
            self.ry = self.coverage.height / height
        self.width, self.height = width, height
        self.keep = [tuple(b) for s, *b in words if s.strip()]
        self.original = [seg for p in paths if is_dimension(p.layer) for seg in segments(p)]
        self.used = []
        self.ink = [
            b
            for p in paths
            if p.arc or "FURNIT" in p.layer
            for b in [p.bounds]
            if b[2] - b[0] > 0.2 and b[3] - b[1] > 0.2
        ]

    def density(self, mark):
        if self.coverage is None or mark.base is not None:
            return 0
        x, y, u, v = mark.area(True)
        crop = self.coverage.crop(
            (int(x * self.rx), int(y * self.ry), int(u * self.rx) + 1, int(v * self.ry) + 1)
        )
        return sum(1 for pix in crop.tobytes() if pix < 174) / max(1, crop.width * crop.height)

    def propose(self, choices):
        for mark in sorted(choices, key=self.density):
            line, txt = mark.area(), mark.area(True)
            if (
                min(line[:2] + txt[:2]) < 0.12
                or max(line[2], txt[2]) > self.width - 0.12
                or max(line[3], txt[3]) > self.height - 0.12
            ):
                continue
            if any(_meets(txt, b) or _meets(line, b) for b in self.keep):
                continue
            if self.density(mark) > 0.13:
                continue
            if any(_meets(txt, b) for b in self.ink):
                continue
            if any(
                _meets(txt, m.area())
                or _meets(line, m.area(True))
                or (
                    m.vertical == mark.vertical
                    and abs(m.cross - mark.cross) < 0.3
                    and min(m.b, mark.b) - max(m.a, mark.a) > 0.02
                )
                for m in self.used
            ):
                continue
            if any(
                _meets(txt, _flip((a, c, b, c)) if vert else (a, c, b, c))
                or (
                    mark.vertical == vert
                    and abs(c - mark.cross) < 0.14
                    and min(mark.b, b) - max(mark.a, a) > 0.05
                )
                or (
                    mark.vertical == vert
                    and abs(a - mark.a) < 0.035
                    and abs(b - mark.b) < 0.035
                    and abs(c - mark.cross) < 1.7
                )
                for vert, a, b, c in self.original
            ):
                continue
            self.used.append(mark)
            if len(self.used) > 650:
                raise SheetError("Trop de cotations sur une seule feuille. Isolez les vues à coter.")
            self.keep.append(txt)
            return True
        return False

    def add(self, view):
        before = len(self.used)
        if view.kind == "section":
            x, _, u, _ = view.rect
            for a, b in zip(view.slab_rows, view.slab_rows[1:]):
                self.propose(
                    Mark(True, a, b, base + sign * off, base)
                    for base, sign in ((u, 1), (x, -1))
                    for off in (0.65, 0.91)
                )
            return len(self.used) - before
        for vert in (False, True):
            a, b, c, d = _flip(view.rect) if vert else view.rect
            if view.skew:
                # Thin skewed walls make projection labels easy to misread.
                # Retain only individual spans on verified straight faces.
                continue
            if view.kind == "facade" and vert:
                continue
            self.propose(
                Mark(vert, a, c, base + sign * offset, base)
                for base, sign in ((b, -1), (d, 1))
                for offset in (0.97, 1.24, 0.72, 0.48)
            )
            for base, sign in ((b, -1), (d, 1)):
                for i, j in _intervals(view, vert, base, a, c):
                    self.propose(
                        Mark(vert, i, j, base + sign * offset, base) for offset in (0.43, 0.62, 0.89)
                    )
        for vert in (False, True):
            for choices in _inner(view, vert):
                self.propose(
                    m
                    for m in choices
                    if not any(
                        _meets(m.area(), door, 0.005) or _meets(m.area(True), door, 0.01)
                        for door in view.swings
                    )
                )
        return len(self.used) - before


def _commands(mark):
    def point(a, b):
        x, y = (b, a) if mark.vertical else (a, b)
        return f"{x:.5f} {y:.5f}"

    def line(x, y, u, v):
        return f"{point(x, y)} m {point(u, v)} l S"

    a, b, c = mark.a, mark.b, mark.cross
    yield ".013 w"
    yield line(a - 0.06, c, b + 0.06, c)
    for i in (a, b):
        yield ".009 w"
        if mark.base is None:
            yield line(i, c - 0.09, i, c + 0.09)
        else:
            sign = 1 if c > mark.base else -1
            yield line(i, mark.base + sign * 0.05, i, c + sign * 0.08)
        yield ".021 w"
        yield line(i - 0.055, c + 0.055, i + 0.055, c - 0.055)
    start = mark.a + mark.b - mark.start if mark.vertical else mark.start
    matrix = "0 -1 -1 0" if mark.vertical else "1 0 0 -1"
    yield f"BT /SMKP25 {FONT} Tf {matrix} {point(start, c - 0.058)} Tm ({mark.text}) Tj ET"


def overlay(reader, scale, marks):
    writer = PdfWriter(clone_from=reader)
    page = writer.pages[0]
    resources = page["/Resources"]
    props = resources.setdefault(N("/Properties"), DictionaryObject()).get_object()
    fonts = resources.setdefault(N("/Font"), DictionaryObject()).get_object()
    if "/SMKP25" in props or "/SMKP25" in fonts:
        raise SheetError("Ce fichier porte déjà des cotes SMK. Reprenez le PDF d’origine.")
    fonts[N("/SMKP25")] = writer._add_object(
        DictionaryObject(
            {N("/Type"): N("/Font"), N("/Subtype"): N("/Type1"), N("/BaseFont"): N("/Helvetica")}
        )
    )
    layer = writer._add_object(DictionaryObject({N("/Type"): N("/OCG"), N("/Name"): TextStringObject(LAYER)}))
    props[N("/SMKP25")] = layer
    oc = writer.root_object.setdefault(N("/OCProperties"), DictionaryObject()).get_object()
    oc.setdefault(N("/OCGs"), ArrayObject()).get_object().append(layer)
    default = oc.setdefault(N("/D"), DictionaryObject()).get_object()
    for k in ("/ON", "/Order"):
        default.setdefault(N(k), ArrayObject()).get_object().append(layer)
    k = PT * 1000 / scale
    height = float(page.mediabox.height)
    cmds = [
        "Q",
        "/OC /SMKP25 BDC",
        "q",
        f"{k:.8f} 0 0 {-k:.8f} 0 {height:.8f} cm",
        ".025 .29 .51 RG .025 .29 .51 rg [] 0 d 0 J 0 j",
    ]
    for mark in marks:
        cmds.extend(_commands(mark))

    def stream(content):
        s = DecodedStreamObject()
        s.set_data(content)
        return writer._add_object(s.flate_encode())

    old = page.raw_get("/Contents")
    refs = old.get_object() if isinstance(old.get_object(), ArrayObject) else [old]
    last = stream(("\n".join(cmds) + "\nQ EMC\n").encode("ascii"))
    page[N("/Contents")] = ArrayObject([stream(b"q\n"), *refs, last])
    writer.pdf_header = max(writer.pdf_header, "%PDF-1.5")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()
