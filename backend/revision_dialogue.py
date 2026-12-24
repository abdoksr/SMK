"""Structured questions on saved drawings, without a separate chat/session store.

Answers choose from the options computed for this exact source. Each new
proposal replays the entire instruction. Geometry is only considered after
every reference has been resolved by the server.
"""
from decimal import Decimal
import re


_MOVE = r"agrandis|agrandir|augmente|reduis|reduire|diminue|enlarge|increase|reduce|shrink"
_METRES = r"(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:m2|m²|sqm)"
_SIDES = {"north": "Nord", "south": "Sud", "east": "Est", "west": "Ouest"}


def _amount(value):
    return int(Decimal(value.replace(",", ".")) * 1_000_000)


def _sign(verb):
    return -1 if verb.startswith(("redu", "dimi", "shrink")) else 1


def conversational(s):
    """A bounded grammar. No inference of a quantity, side or funding room."""
    if m := re.fullmatch(
            r"(?:transfere[r]?|transfer|move) " + _METRES +
            r" (?:de la |de l'|du |des |de |from the |from )(.{1,64}?)"
            r" (?:a la |a l'|au |aux |a |to the |to )(.{1,64})", s):
        return dict(action="delta", name=m[3], giver=m[2], delta=_amount(m[1]))
    if m := re.fullmatch(
            r"(" + _MOVE + r")(?:-le|-la| it| cette piece| this room)"
            r"(?: encore| again)?(?: (?:de|by) " + _METRES + r")?", s):
        return _delta(m[1], None, m[2])
    if m := re.fullmatch(r"(" + _MOVE + r") (?:le |la |l'|the )?(.{1,64})", s):
        return _delta(m[1], m[2], None)
    if re.fullmatch(r"(?:verrouille|fige|garde)-(?:la|le)|(?:lock|keep) it", s):
        return dict(action="lock", name=None)
    if re.fullmatch(r"(?:transforme-(?:la|le) en (?:un )?bureau|convert it (?:to|into) an office)", s):
        return dict(action="convert", name=None)
    return None


def _delta(verb, room, amount):
    if amount is None:
        return dict(action="delta", name=room, sign=_sign(verb))
    return dict(action="delta", name=room, delta=_sign(verb)*_amount(amount))


class Question(Exception):
    def __init__(self, code, key, text, choices=None):
        super().__init__(code)
        self.code = code
        self.data = dict(key=key, question=text, choices=choices or [])


class InvalidAnswer(ValueError):
    """Answer is stale, out of range, superfluous or incompatible with this source."""


def resolve(edits, cells, previous, answers, matches, tr):
    """Resolve explicit numbered choices and unambiguous contextual pronouns.

    A pronoun in a chain refers to the immediately preceding target. Between
    revisions, only a unique focus can be reused. A room lock cannot change
    the subject of a preceding geometric operation.
    """
    pending = dict(answers)
    context = previous.get("focus_room")
    subjects, notes = set(), []
    single_lock = set()

    def room(phrase, key, giver=False):
        if phrase is None:
            candidates = [context] if context in cells else list(cells)
        else:
            candidates = matches(cells, phrase)
        if not candidates:
            return None
        if len(candidates) == 1:
            selected = candidates[0]
        else:
            options = [{"value": str(n), "label": f"{n:02d} · {cells[n]['name']}"} for n in candidates]
            if key not in pending:
                title = (tr("Sur quelle pièce prendre cette surface ?", "Which room should give up this area?")
                         if giver else tr("Quelle pièce voulez-vous modifier ?", "Which room do you mean?"))
                raise Question("AMBIGUOUS", key, title, options)
            value = pending.pop(key)
            if value not in {o["value"] for o in options}:
                raise InvalidAnswer
            selected = int(value)
        if phrase is None or len(candidates) > 1:
            notes.append(tr("Pièce choisie · ", "Selected room · ") + cells[selected]["name"])
        return selected

    for index, edit in enumerate(edits):
        action = edit["action"]
        if "name" in edit:
            target = room(edit["name"], f"room_{index}")
            if target is None:
                return None, []
            edit["target"] = target
            if action in ("lock", "unlock"):
                single_lock.add(target)
            else:
                subjects.add(target)
                context = target
        if "giver" in edit:
            donor = room(edit["giver"], f"giver_{index}", giver=True)
            if donor is None:
                return None, []
            edit["donor"] = donor
        if "sign" in edit:
            key = f"delta_{index}"
            if key not in pending:
                name = cells[edit["target"]]["name"]
                raise Question("QUANTITY", key,
                               tr(f"{name} · de combien de m² ?", f"{name} · by how many m²?"))
            value = pending.pop(key)
            if not re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", value) or _amount(value) <= 0:
                raise InvalidAnswer
            edit["delta"] = _amount(value)*edit["sign"]
            notes.append(f"{cells[edit['target']]['name']} · {edit['delta']/1e6:+g} m²")
        if action == "kitchen":
            context = next((n for n in cells if cells[n]["role"] == "kitchen"), None)
            if context:
                subjects.add(context)
            if edit.get("garden") and not edit.get("side"):
                key = f"garden_{index}"
                if key not in pending:
                    raise Question("GARDEN_SIDE", key,
                                   tr("De quel côté se trouve le jardin ?", "Which side faces the garden?"),
                                   [{"value": side, "label": tr(label, side.title())}
                                    for side, label in _SIDES.items()])
                side = pending.pop(key)
                if side not in _SIDES:
                    raise InvalidAnswer
                edit["side"] = side
                notes.append(tr("Jardin · "+_SIDES[side], "Garden · "+side))
    if pending:
        raise InvalidAnswer
    focus = subjects or single_lock
    return next(iter(focus)) if len(focus) == 1 else 0, notes
