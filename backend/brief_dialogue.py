"""Local draft dialogue. Replayable plain text, never a chat log on another service.

Draft replies can patch quantities and measurements. They cannot erase existing
safety constraints by implication. An explicit orientation change is required
to replace the orientation of the same subject. The form remains authoritative
for hand-edited values. Only the normal study save endpoint persists any text.
"""
from copy import deepcopy
import re

from brief_interpreter import _fold, _metres, _SPELLING, analyse

TURN = "\n\n↳ "
ROOM_LIMIT = 30
_FIX = {**_SPELLING, "appartemnt": "appartement", "appartemment": "appartement",
        "chambrse": "chambres", "chmabres": "chambres", "sallon": "salon",
        "entreee": "entrée", "sejoure": "séjour", "sejourr": "séjour",
        "cuisien": "cuisine", "cuiseine": "cuisine", "fentre": "fenêtre",
        "fenetre": "fenêtre", "fenettre": "fenêtre", "degagemnt": "dégagement",
        "degagament": "dégagement", "cloisions": "cloisons", "exterieurs": "extérieurs",
        "enveloppe": "enveloppe", "envellope": "enveloppe", "enveloppeee": "enveloppe"}
# Accent-only corrections do not need to be shown to the user.
_FIX = {k: v for k, v in _FIX.items() if k != _fold(v)}
_UNITS = r"(\d{1,5}(?:[.,]\d{1,3})?)\s*(mm|cm|m)"
_DIMS = re.compile(r"(?:(?:enveloppe|envelope|dimensions?)(?: exterieure?s?)?\s*(?::|de|=)?\s*)?"
                   r"(\d{1,5}(?:[.,]\d{1,3})?)\s*(mm|cm|m)?\s*(?:x|×|sur|by)\s*" + _UNITS)
_FIELDS = {"width": "largeur|width", "depth": "profondeur|depth",
           "wall": "murs?(?: exterieurs?)?|(?:external |outer )?walls?",
           "partition": "cloisons?|partitions?", "min_door": "passage(?: libre)?|portes?|doors?|clearance"}
_LENGTHS = [(k, re.compile(r"(?:" + v + r")\s*(?::|=|de|of)?\s*" + _UNITS +
                           r"(?: minimum)?")) for k, v in _FIELDS.items()]
_CLAUSE = re.compile(r"(?:[;\n]|(?<!\d)[,.]|[,.](?!\d))\s*|\s+(?:et|and)\s+(?=(?:largeur|profondeur|murs?|cloisons?|width|depth|walls?|partitions?)\b)", re.I)
_FLOOR = re.compile(r"(?im)^[ \t]*(?:[-*]\s*)?(rdc|rez-de-chaussée|rez-de-chaussee|ground floor|"
                    r"r\s*\+\s*[12]|(?:étage|etage|floor|niveau|level)\s*[012])\s*[:：]\s*")
_ALIASES = {"salon": "sejour", "living room": "living", "bathroom": "bath",
            "salle de bain": "bath", "salle de bains": "bath", "salle d'eau": "bath",
            "couloir": "degagement", "cuisine ouverte": "cuisine", "open kitchen": "kitchen"}


class Unclear(ValueError):
    pass


def corrected(text):
    changes = []

    def word(m):
        source = m[0]
        other = _FIX.get(_fold(source))
        if not other:
            return source
        if source[0].isupper():
            other = other.capitalize()
        changes.append(source + " → " + other)
        return other

    return re.sub(r"[^\W\d_]+", word, text), list(dict.fromkeys(changes))


def floor_labels(text):
    return list(_FLOOR.finditer(text))


def levels(text, count, fr):
    if count not in (2, 3):
        return []
    result = [dict(label=("RDC" if fr else "Ground floor") if not i else f"R+{i}", rooms=[])
              for i in range(count)]
    markers = floor_labels(text.split(TURN)[0])
    for i, m in enumerate(markers):
        n = int(m[1][-1]) if m[1][-1].isdigit() else 0
        if n >= count:
            continue
        section = text[m.end():markers[i+1].start() if i+1 < len(markers) else len(text.split(TURN)[0])]
        result[n]["rooms"].extend(r["name"] for r in analyse(section)["rooms"])
    return result


def clean_source(text):
    """Remove floor headings for parsing, retain the floor allocation separately."""
    fixed = corrected(text)[0]
    # Explicit separate zones are not part of the preceding bathroom or kitchen.
    if re.search(r"\b(?:studio|appartement|maison|villa)\b", fixed, re.I):
        fixed = re.sub(r"\b(?:un )?coin nuit s[ée]par[ée]\b", "Espace nuit séparé", fixed, flags=re.I)
        fixed = re.sub(r"\b(?:un )?espace de rangement\b", "Rangement", fixed, flags=re.I)
        fixed = re.sub(r"\s+et (?=une grande fen[êe]tre\b)", ", ", fixed, flags=re.I)
    # A number attached to a room label is an index only when it precedes
    # another, independently measured quantity, never a range such as 10 à 12.
    fixed = re.sub(r"\b((?:chambre|bureau|bedroom|office) \d{1,2})\s+(?:(?:de|of) )?"
                   r"(?=\d{1,4}(?:[.,]\d{1,2})?\s*(?:m²|m2|sqm)\b)", r"\1 : ", fixed, flags=re.I)
    return _FLOOR.sub("", fixed)


def _key(name):
    key = re.sub(r"^(?:le |la |les |l'|the |a |an |un |une )", "", _fold(name).replace("’", "'").strip())
    return _ALIASES.get(key, key)


def _area(rows, name, value, addition, fr):
    matches = [r for r in rows if _key(r["name"]) == _key(name)]
    if not matches and not addition:
        matches = [r for r in rows if _key(r["name"]).startswith(_key(name)+" ")]
    if value <= 0 or value > 10000 or len(matches) > 1 or (matches and addition):
        raise Unclear("Surface ou pièce ambiguë. Indiquez son nom exact." if fr else
                      "Ambiguous area or room. Specify the exact room name.")
    if matches:
        if matches[0]["count"] > 1:
            raise Unclear("Pour un lot, préciser la surface par pièce dans le tableau." if fr else
                          "For multiple units, set the area per room in the table.")
        matches[0]["area"] = value
    else:
        parsed = analyse(name.strip()+" : "+str(value)+" m²")["rooms"]
        if len(parsed) != 1 or parsed[0]["count"] != 1 or parsed[0]["area"] != value:
            raise Unclear("Nom de pièce inconnu. Ajoutez une ligne au tableau." if fr else
                          "Unknown room. Add a row to the schedule.")
        rows.append(parsed[0])


def _patch(result, reply, lang):
    from architecture_brief import _normalize, _requirements, parse_edit
    fr = lang == "fr"
    rows = result["rooms"]
    env = result.setdefault("envelope", {})
    pieces = [x.strip() for x in _CLAUSE.split(corrected(reply)[0]) if x.strip()]
    if not 1 <= len(pieces) <= 12:
        raise Unclear("Précisez une à douze informations." if fr else "Supply one to twelve details.")
    fields = set()
    for part in pieces:
        norm = _normalize(part)
        dims = _DIMS.fullmatch(norm)
        sizes = {}
        if dims:
            sizes = dict(width=_metres(dims[1], dims[2] or dims[4]), depth=_metres(dims[3], dims[4]))
        else:
            for field, pattern in _LENGTHS:
                if m := pattern.fullmatch(norm):
                    sizes[field] = _metres(m[1], m[2])
                    break
        if sizes:
            for k, v in sizes.items():
                if k in fields or not 0 < v <= {"wall": 1, "partition": 1, "min_door": 3}.get(k, 1000) or v*1000 % 1:
                    raise Unclear("Cote répétée ou invalide. Précisez les millimètres." if fr else
                                  "Repeated or invalid dimension. Specify whole millimetres.")
                fields.add(k)
                env[k] = float(v)
            continue
        area = re.fullmatch(r"(?:(ajoute[r]?|add)\s+(?:(?:un|une|a|an)\s+)?)?(.{1,64}?)"
                            r"\s*(?::|=| de | of | )\s*(\d{1,5}(?:[.,]\d{1,2})?)\s*(?:m²|m2|sqm)", part, re.I)
        edit = parse_edit(part)
        if (edit and edit["action"] == "set_area") or (area and not edit):
            if edit:
                name, value, addition = edit["name"], edit["area"], False
            else:
                name, value, addition = area[2], float(area[3].replace(",", ".")), bool(area[1])
            key = ("room", _key(name))
            if key in fields:
                raise Unclear("Deux valeurs pour la même pièce." if fr else "Two values for one room.")
            fields.add(key)
            _area(rows, name, value, addition, fr)
            continue
        # Accept an amendment only if the full sentence can be checked.
        clause = re.sub(r"^(?:finalement |plutôt |instead )", "", part, flags=re.I)
        rules = _requirements(dict(rooms=[], notes=[], constraints=[clause], instructions=[]))
        if not rules or any(r.kind == "review" for r in rules):
            raise Unclear(("Précisez cette réponse ou utilisez le tableau. « " + part[:80] + " »") if fr
                          else ("Clarify this answer or use the schedule. “" + part[:80] + "”"))
        for rule in rules:
            if rule.kind == "orientation":
                key = ("direction", rule.subject)
                if key in fields:
                    raise Unclear("Deux orientations pour le même espace." if fr else "Conflicting orientations.")
                fields.add(key)
            if rule.kind == "dining":
                if rule.kind in fields:
                    raise Unclear("Précisez une seule capacité de table." if fr else
                                  "Specify a single dining table capacity.")
                fields.add(rule.kind)
        result.setdefault("amendments", []).append(clause)
    if sum(r["count"] for r in rows) > ROOM_LIMIT:
        raise Unclear("30 pièces au maximum." if fr else "30 rooms maximum.")


def rules_for(result):
    from architecture_brief import _requirements, Requirement
    rules = _requirements(result)
    for clause in result.get("amendments", []):
        for r in _requirements(dict(rooms=[], constraints=[clause], instructions=[], notes=[])):
            if r.kind in ("orientation", "dining") and r.mandatory:
                rules = [old for old in rules if (old.kind, old.subject) != (r.kind, r.subject)]
            if not any(old.model_dump(exclude={"id", "source"}) == r.model_dump(exclude={"id", "source"})
                       for old in rules):
                rules.append(r)
    # Two contradictory seat counts in one brief are not a licence to take
    # the first or the last. Only an explicit later answer resolves them.
    if len({r.seats for r in rules if r.kind == "dining"}) > 1:
        rules = [Requirement(id=r.id, source=r.source, kind="review", mandatory=True,
                             subject=None, target=None, direction=None, value_mm=None)
                 if r.kind == "dining" else r for r in rules]
    return [r.model_copy(update={"id": f"R{i:02d}"}) for i, r in enumerate(rules, 1)]


def replay(text, lang, *, rows=None, envelope=None):
    from architecture_brief import _base
    parts = text.split(TURN)
    if len(parts) > 11 or len(text) > 4000:
        raise Unclear("Limite de 10 réponses ou 4 000 caractères." if lang == "fr" else
                      "Limit of 10 answers or 4,000 characters.")
    result = _base(parts[0], lang)
    for i, reply in enumerate(parts[1:], 1):
        if i == len(parts)-1:
            if rows is not None:
                result["rooms"] = deepcopy(rows)
            if envelope is not None:
                result["envelope"] = {k: v for k, v in envelope.items() if v is not None}
        _patch(result, reply, lang)
    return result


def describe(text, result, lang):
    fr = lang == "fr"
    program = result["program"]
    questions = []
    fields = {
        "width": ("Quelle largeur extérieure ?", "Overall width?", "Largeur 7 m", "Width 7 m"),
        "depth": ("Quelle profondeur extérieure ?", "Overall depth?", "Profondeur 5 m", "Depth 5 m"),
        "wall": ("Quelle épaisseur pour les murs extérieurs ?", "External wall thickness?", "Murs 20 cm", "Walls 20 cm"),
        "partition": ("Quelle épaisseur pour les cloisons ?", "Partition thickness?", "Cloisons 10 cm", "Partitions 10 cm"),
        "rooms": ("Quelles pièces et quelles surfaces ?", "Which rooms and areas?", "Séjour 18 m²", "Living room 18 sqm")}
    for k in program["missing"]:
        name = k.removeprefix("area:")
        labels = fields.get(k, (f"Quelle surface pour {name} ?", f"Area of {name}?", name+" 12 m²", name+" 12 sqm"))
        questions.append(dict(id=k, message=labels[0 if fr else 1], hint=labels[2 if fr else 3]))
    for rule in program["requirements"]:
        if rule["mandatory"] and rule["kind"] == "review":
            questions.append(dict(id=rule["id"], message=("À préciser dans la demande" if fr else "Clarify in the brief")
                                  +" · "+rule["source"], hint=""))
    floors = levels(text, program["levels"], fr)
    scope = ""
    if floors:
        scope = ("Programme par niveau uniquement. Vérifier les escaliers et les superpositions avant toute esquisse."
                 if fr else "Schedule per floor only. Check stairs and alignment before sketching.")
    return dict(mode="local", questions=questions, corrections=corrected(text)[1], levels=floors, scope=scope)


def answer(text, reply, lang, *, rows=None, envelope=None):
    from architecture_brief import _complete
    if "↳" in reply:
        raise Unclear("Réponse invalide." if lang == "fr" else "Invalid reply.")
    updated = text.strip()+TURN+reply.strip()
    result = replay(updated, lang, rows=rows, envelope=envelope)
    data = _complete(result, updated, lang)
    return dict(data, text=updated, dialogue=describe(updated, data, lang))
