"""Shared A3 vector drawing primitives. Coordinates in paper mm, Y up."""
from architecture_files import BOLD, REG, _clean
from studio_cartouche import INK, SOFT
from studio_sheets import _line, rectangle


class Sheet:
    def __init__(self, out, lang):
        self.out = out
        self.tr = lambda fr, en: fr if lang == "fr" else en

    def tx(self, x, y, label, size=10, font=REG, ink=INK, align="left", vert=False):
        self.out.label(x, y, _clean(label), size, font, ink, align, vert)

    def path(self, pts, ink=INK, weight=.2, fill=None, dash=False):
        _line(self.out, list(pts), ink, weight, fill, dash)

    def box(self, x, y, w, h, color, edge=None, weight=.2):
        pts = rectangle(x, y, w, h)
        self.path(pts+pts[:1], edge, weight, color)

    def dim(self, a, b, level, ref, value, vertical=False):
        p = lambda x, y: (y, x) if vertical else (x, y)
        sign = 1 if level > ref else -1
        self.path([p(a-1, level), p(b+1, level)], SOFT, .15)
        for x in (a, b):
            self.path([p(x, ref+sign*.7), p(x, level+sign*1.6)], SOFT, .12)
            self.path([p(x-.9, level-.9), p(x+.9, level+.9)], INK, .28)
        self.tx(*p((a+b)/2, level+2.35), str(round(value)), 9.6, BOLD, INK, "center", vertical)
