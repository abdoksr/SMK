"""One-sided area certificate for plan_solver's two-band apartment family.

Lengths and areas stay in integer mm and mm². This result says nothing about
other families (in particular, further interior partitions). No search limit,
candidate ranking or CP-SAT timeout can trigger this certificate.
"""

from collections import Counter
from dataclasses import dataclass

from apartment_search import minimum

_PRIVATE = {"bedroom", "bath", "wc", "office"}
_DAY = {"entry", "kitchen", "corridor", "living"}


def _strip_max(area, width, depth, t, *, wc=False, axial=False):
    """Upper-bound wall + threshold footprints with *minimum* width and depth.

    For an actual rectangle x by y, x*y <= area, x >= width, y >= depth.
    For fixed x the expression k*x + l*y is at most k*x + l*area/x.
    This last function is convex over [width, area/depth], hence its maximum
    occurs at an endpoint. Floor each endpoint only after multiplication
    because the measured sum of integer lengths is itself an integer.
    """
    if area < width * depth:
        return None  # leave the separate minimum-dimension diagnostic in charge
    # _solve counts t*(x+y+t) per bay. Allow a second horizontal strip for
    # *every* WC even if no return is needed. side_entry.axial can surround
    # the WC on all four sides, (x+2t)*(y+2t) - x*y = t*(2x+2y+4t).
    k, l = (2 if wc else 1), (2 if wc and axial else 1)
    return t * (max(k * width + l * area // width, l * depth + k * area // depth) + k * l * t)


def _metres(value, lang):
    """No rounding down of an upper bound, even at a sub-cm² boundary."""
    whole, fraction = divmod(value, 1_000_000)
    return str(whole) + ("," if lang == "fr" else ".") + f"{fraction:06}".rstrip("0").ljust(2, "0")


@dataclass(frozen=True)
class Excess:
    inside: int
    requested: int
    usable_max: int
    partition_max: int

    @property
    def required(self):
        return self.inside - self.usable_max

    @property
    def excess(self):
        return self.required - self.partition_max

    def explain(self, lang="fr", *, closed_bound=None):
        """Optionally include the separate proof for a closed kitchen."""

        def m(area):
            return _metres(area, lang)

        residual = self.excess
        alternate = ""
        if closed_bound is not None:
            if (self.inside, self.requested, self.usable_max) != (
                closed_bound.inside,
                closed_bound.requested,
                closed_bound.usable_max,
            ):
                raise ValueError("Inconsistent area budgets")
            residual = min(residual, closed_bound.excess)
            alternate = (
                f" avec cuisine ouverte et {m(closed_bound.partition_max)} m² avec cuisine fermée"
                if lang == "fr"
                else f" for an open kitchen and {m(closed_bound.partition_max)} m² for a closed kitchen"
            )
        if lang == "fr":
            return (
                (
                    f"Sur {m(self.inside)} m² intérieurs, les {m(self.requested)} m² demandés atteignent "
                    f"au plus {m(self.usable_max)} m² à +5 %. Il faudrait donc au moins {m(self.required)} m² "
                    "de cloisons et seuils. Dans le modèle à deux bandes, ces éléments occupent au plus "
                    f"{m(self.partition_max)} m²{alternate}. Même en passant par le séjour, "
                    f"au moins {m(residual)} m² resteraient sans affectation."
                ),
                "Étudier une autre distribution ou revoir l’enveloppe. Cette limite concerne le modèle à deux bandes.",
            )
        return (
            (
                f"Within {m(self.inside)} m² of interior floor, the {m(self.requested)} m² brief allows "
                f"at most {m(self.usable_max)} m² at +5%. Partitions and thresholds would need at least "
                f"{m(self.required)} m². The two-band model allows at most {m(self.partition_max)} m²"
                f"{alternate}. At least {m(residual)} m² would remain unallocated "
                "even with a route through the living room."
            ),
            "Consider another layout or review the footprint. This limit applies to the two-band model.",
        )


def two_band_excess(rows, size, *, lateral=False):
    """Return an Excess only if the two-band model provably cannot fill the shell.

    Supply expanded apartment rows after applying any closed-kitchen rule.
    Set lateral=True when side_entry.axial is eligible. It also covers the
    transposed ordinary search, since the proof is independent of orientation.
    None is inconclusive, never a guarantee of a solution.
    """
    from plan_solver import _basic

    counts = Counter(r["role"] for r in rows)
    if (
        set(counts) - _DAY - _PRIVATE
        or any(counts[r] != 1 for r in _DAY)
        or not 1 <= counts["bedroom"] <= 4
        or not 1 <= counts["bath"] <= 2
        or counts["wc"] > 1
        or counts["office"] > 1
    ):
        return None
    w, h, a, t, door = size
    if not (
        3000 <= min(w, h)
        and max(w, h) <= 30000
        and 120 <= a <= 450
        and 60 <= t <= 250
        and 800 <= door <= 1200
    ):
        return None
    inside = (w - 2 * a) * (h - 2 * a)
    usable_max = sum(105 * r["target"] // 100 for r in rows)
    if inside <= usable_max:
        return None
    private = [r for r in rows if r["role"] in _PRIVATE]
    basic = _basic(rows, private)
    closed = any(r.get("closed") for r in rows)
    partitions = 0
    for room in rows:
        role = room["role"]
        if role in _PRIVATE:
            x, y = minimum(room, door)
            if basic and role == "bath":
                # plan_solver._options (legacy, indirect) permits a slightly
                # narrower bathroom than apartment_search.alternatives.
                x = min(x, max(1460, door + 200))
        elif role == "kitchen" and closed:
            x = max(1800, door + 950)
            y = max(max(900, door) + 150, door + 650)
        else:
            continue
        upper = _strip_max(
            105 * room["target"] // 100, x, y, t, wc=role == "wc", axial=lateral and not closed
        )
        if upper is None:
            return None
        partitions += upper
    if inside > usable_max + partitions:
        return Excess(inside, sum(r["target"] for r in rows), usable_max, partitions)
    return None


def trial_changes(rows, size, proof, *, lateral=False):
    """Single-field studies for the form, never authorised drawings.

    Use the search's nominal strip lengths (not the bound) for two estimates.
    A thicker partition is rounded up to the next cm. For a shallower footprint
    aim at 104% of requested area plus strips, leaving a point of useful area
    tolerance. Keep the same 50 mm grid as other envelope suggestions. Reject
    proposals already disproved arithmetically. The user must re-run the
    geometric search and approve a variant before seeing or exporting it.
    """
    width, height, wall, partition, door = size
    length = 5800 * sum(r["role"] in _PRIVATE for r in rows)
    if any(r.get("closed") for r in rows):
        length += 5500
    thickness = 10 * ((proof.required + 10 * length - 1) // (10 * length))
    budget = proof.requested * 104 // 100 + length * partition
    depth = 2 * wall + 50 * round(budget / ((width - 2 * wall) * 50))
    for key, value, dims in (
        ("partition", thickness, (width, height, wall, thickness, door)),
        ("depth", depth, (width, depth, wall, partition, door)),
    ):
        if key == "partition" and not partition < value <= 250:
            continue
        if key == "depth" and not 3000 <= value < height:
            continue
        if two_band_excess(rows, dims, lateral=lateral) is not None:
            continue
        yield {key: value / 1000}
