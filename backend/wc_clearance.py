"""Separate WC in the single-level apartment solver. All dimensions in mm.

The clear square and safety offset are study criteria. The two guided folding
systems are geometric assumptions, not verified product specifications.
"""

from dataclasses import dataclass
from math import ceil, sqrt

from shapely import box

PAN_DEPTH = 655
USE = 800
MARGIN = 50
PROFILE = 12
PLAY = 6
TRACK_GAP = 10


@dataclass(frozen=True)
class Fold:
    """Even number of leaves per jamb. Alternate joints slide on the track."""

    panels: int
    thickness: int

    @property
    def stack(self):
        return PROFILE + self.panels * self.thickness + PLAY

    def leaf(self, span):
        return (span - 2 * PROFILE) / (2 * self.panels)

    def throw(self, span):
        # Bound all intermediate angles, not just the partly open symbol.
        return ceil(self.leaf(span) + self.thickness + TRACK_GAP)

    def inset(self, span, wall):
        # The compact track can sit in the reveal. Keep the hardware off
        # the corridor face and always model the full sweep including the jamb.
        if self == STANDARD:
            return 0
        return max(0, min(wall - TRACK_GAP, self.throw(span) - TRACK_GAP))

    def layout(self, bounds, room):
        """Full swept rectangle, jambs and articulated leaves in world coordinates."""
        x, y, right, top = bounds
        vertical = right - x < top - y
        left, low, end, high = (y, x, top, right) if vertical else (x, y, right, top)
        span = end - left
        side = 1 if (room.centroid.x if vertical else room.centroid.y) > high else -1
        axis = (high if side > 0 else low) - side * self.inset(span, high - low)
        tip = axis + side * self.throw(span)

        def world(points):
            return [(v, u) for u, v in points] if vertical else points

        def rectangle(a, b, c, d):
            return world([(a, b), (c, b), (c, d), (a, d)])

        sweep = rectangle(left + PROFILE, min(axis, tip), end - PROFILE, max(axis, tip))
        paths = []
        leaf = self.leaf(span)
        step = round(leaf / 2)
        rise = round(sqrt(leaf**2 - step**2))
        for pivot, sign in ((left, 1), (end, -1)):
            start = pivot + sign * PROFILE
            jamb = rectangle(min(start, pivot), low, max(start, pivot), high)
            paths.append(jamb + jamb[:1])
            paths.append(
                world(
                    [(start + sign * i * step, axis + (i % 2) * side * rise) for i in range(self.panels + 1)]
                )
            )
        return sweep, paths


STANDARD = Fold(2, 16)
COMPACT = Fold(4, 8)


def minimum_depth(clear, wall):
    """Reserve the compact fold before solving for actual WC width and area."""
    span = clear + 2 * COMPACT.stack
    inside = COMPACT.throw(span) - COMPACT.inset(span, wall)
    return 5 * ceil((PAN_DEPTH + USE + MARGIN + inside) / 5)


def front_square(room, pan):
    """Centre on the exposed short edge. Never slide the square to dodge a leaf."""
    x, y, r, t = pan.bounds
    left, bottom, right, top = room.bounds
    if t - y == PAN_DEPTH and r - x == 390 and (y == bottom or t == top):
        a, b = (x + r - USE) / 2, t if y == bottom else y - USE
    elif r - x == PAN_DEPTH and t - y == 390 and (x == left or r == right):
        a, b = r if x == left else x - USE, (y + t - USE) / 2
    else:
        return None
    return box(a, b, a + USE, b + USE)
