"""Atomic handle moves on a saved orthogonal plan, in integer millimetres.

The UI sends only stable room pairs or one-based physical aperture references
and signed offsets. No polygon or calculated quantity is trusted from the UI.
The caller still checks the brief, locks, initial area limits and consent.
"""
from copy import deepcopy
import re

from shapely import Polygon
from shapely.errors import GEOSException

from plan_changes import _refresh
from revision_geometry import _bounds, _interfaces, _reframe, _slide_fittings, _translate
from studio_plan import rect


def parse(command):
    """A separate, all-or-nothing grammar prevents mixing base-relative and relative edits."""
    moves = []
    for part in command.split(","):
        match = re.fullmatch(
            r"(cloison|partition|porte|door|fenetre|window) ([1-9][0-9]?)(?:/([1-9][0-9]?))? ([+-][1-9][0-9]{0,4}) mm",
            part.strip())
        if not match:
            return None
        label, number, other, step = match.groups()
        kind = {"cloison": "partition", "porte": "door", "fenetre": "window"}.get(label, label)
        if (kind == "partition") != bool(other):
            return None
        moves.append((kind, int(number), int(other or 0), int(step)))
    return dict(action="direct", moves=moves)


def _partition(plan, cells, first, second, step, locked):
    """Move an entire common face. Never automatically translate a door or a window."""
    matches = [item for item in _interfaces(plan, cells, first, locked)
               if item[4] == [first, second]]
    if len(matches) != 1:
        raise ValueError("Ambiguous or unsupported wall")
    index, _, axis, _, sides = matches[0]
    changes = {}
    for n, edge in zip(sides, (axis+2, axis)):
        old = _bounds(Polygon(cells[n]["polygon"]))
        new = list(old)
        new[edge] += step
        if new[axis+2] - new[axis] < 800:
            raise ValueError("Narrow space")
        changes[n] = old, new
        cells[n]["polygon"] = rect(*new)
    walls = plan["geometry"]["partitions"]
    walls[index] = _translate(walls[index], axis, step)
    _slide_fittings(plan, changes, axis)
    return axis


def _adjust_targets(cells, pair):
    """Keep targets whenever possible. Otherwise apportion this pair's unchanged total."""
    left, right = (cells[n] for n in pair)
    if all(abs(c["area_mm2"] - c["requested"]*1e6) <= c["requested"]*50000 + .001
           for c in (left, right)):
        return False
    combined = left["requested"] + right["requested"]
    share = left["area_mm2"] / (left["area_mm2"] + right["area_mm2"])
    left["requested"] = round(share * combined, 2)
    right["requested"] = round(combined - left["requested"], 2)
    return True


class Blocked(Exception):
    """Localised rejection for a full set of moves."""

    def __init__(self, code, fr, en):
        super().__init__(code)
        self.reason = (code, fr, en)


def apply(source, moves, locked, shell, tr):
    if len(moves) > 4:
        raise Blocked("LIMIT", "Quatre déplacements au maximum.", "At most four moves per revision.")
    if source.get("level") or source.get("extended"):
        raise Blocked("TYPOLOGY", "Choisir un appartement ou un studio de plain-pied.",
                      "Choose a single-storey apartment or studio.")
    q = deepcopy(source)
    cells = {c["number"]: c for c in q["cells"]}
    physical = [o for o in q["openings"] if o["kind"] != "open"]
    changed, seen, pairs, notes = set(), set(), [], []
    names = {"partition": tr("Cloison", "Partition"), "door": tr("Porte", "Door"),
             "window": tr("Fenêtre", "Window")}
    for kind, n, other, step in moves:
        pair = (n, other)
        partition = kind == "partition"
        if (kind, pair) in seen:
            raise Blocked("CONFLICT", "Un seul décalage par élément.", "Use one offset per element.")
        seen.add((kind, pair))
        if partition:
            if n not in cells or other not in cells or n == other or any(i in p for i in pair for p in pairs):
                raise Blocked("INTERFACE", "Déplacer une seule cloison par pièce.",
                              "Move one partition per room.")
            sides = set(pair)
            pairs.append(pair)
        else:
            if n > len(physical) or physical[n-1]["kind"] != kind:
                raise Blocked("OPENING", "Ouverture inconnue dans la version d’origine.",
                              "Unknown opening in the original version.")
            op = physical[n-1]
            if not op["b"] and shell:
                raise Blocked("SHELL", "Les ouvertures de façade sont verrouillées.",
                              "Façade openings are locked.")
            if op["sliding"]:
                raise Blocked("SLIDING", "Le déplacement d’une porte coulissante nécessite de vérifier son rail.",
                              "Moving a sliding door requires a track check.")
            sides = {op["a"], op["b"]} - {0}
        if sides & locked:
            raise Blocked("LOCKED", "Une pièce concernée est verrouillée.", "An affected room is locked.")
        changed.update(sides)
        try:
            if partition:
                axis = _partition(q, cells, n, other, step, locked)
            else:
                x, y, r, t = op["box"]
                axis = int(t-y > r-x)
                _reframe(q, op, axis, step)
        except (ValueError, GEOSException) as exc:
            raise Blocked("SUPPORT", "Paroi incompatible ou appui insuffisant. Réduire le déplacement.",
                          "Incompatible wall or insufficient support. Reduce the offset.") from exc
        direction = tr("vers l’est" if step > 0 else "vers l’ouest", "east" if step > 0 else "west")
        if axis:
            direction = tr("vers le nord" if step > 0 else "vers le sud", "north" if step > 0 else "south")
        owner = " / ".join(cells[i]["name"] for i in sorted(sides))
        notes.append(f"{names[kind]} {n}" + (f"/{other}" if partition else "") +
                     f" · {owner} · {abs(step)} mm {direction}.")
    try:
        _refresh(q, changed)
        for pair in pairs:
            if _adjust_targets(cells, pair):
                notes.append(tr("Cibles ajustées à surface totale constante. Vérifiez les écarts au programme.",
                                "Targets reallocated at constant total area. Check changes to the brief."))
        if q["objects"] != source["objects"]:
            notes.append(tr("Mobilier ou sanitaires recalés avec la cloison.",
                            "Fixtures or furniture realigned with the partition."))
    except (ValueError, GEOSException) as exc:
        raise Blocked("ALIGNMENT", "Recalage des pièces impossible.", "Unable to realign these rooms.") from exc
    return q, ("direct", notes)
