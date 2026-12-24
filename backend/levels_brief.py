"""Parse a single, explicitly dimensioned R+1/R+2 programme.

Never infer a deck size from a room rectangle, use a ceiling height as
floor-to-floor rise, or distribute unassigned rooms across storeys.
"""
from decimal import Decimal
import re

from architecture_brief import _normalize, _requirements
from brief_dialogue import clean_source, floor_labels
from brief_interpreter import _DOOR, _OUTER, _THICKNESS, _metres, analyse, envelope
from extended_layout import _rows
from plan_solver import PATTERNS
from studio_plan import folded

_HEIGHT = re.compile(r"\b(?:hauteur (?:d['’]etage|entre (?:les )?niveaux|sol a sol)"
                     r"|floor(?:[ -]to[ -]floor)? height|storey height)\s*(?::|=|de|of)?\s*"
                     r"(\d{1,5}(?:[,.]\d{1,3})?)\s*(mm|cm|m)\b")
_DECLARATION = re.compile(r"\br\s*\+\s*(\d+)\b")
_RULES = re.compile(r"(?im)^[ \t]*(?:contraintes?|constraints?)[ \t]*[:：]?[ \t]*")
_OTHER_ROLES = {
    "entry": r"entree principale",
    "living": r"sejour ferme|salon ferme|closed living room",
    "kitchen": r"cuisine ouverte|cuisine fermee|closed kitchen",
    "bath": r"(?:salle d'eau|salle de bains?|sde|sdb|bathroom|shower room) (?:avec|with) wc",
    "stairs": r"escalier|cage d['’]escalier|tremie|stairs?|staircase|stairwell",
    "corridor": r"palier|landing|degagement et palier|hallway and landing",
    "bedroom": r"chambres|bedrooms|suite parentale|chambre parentale",
    "office": r"bureaux|offices|study",
    "wc": r"wc (?:separe|independant)|separate toilet",
}


class Invalid(ValueError):
    def __init__(self, code, where, fr, en, tip_fr, tip_en):
        super().__init__(code)
        self.code, self.where = code, where
        self.messages, self.tips = (fr, en), (tip_fr, tip_en)

    def issue(self, lang):
        en = int(lang == "en")
        return dict(id=self.code, severity="critical", location=self.where,
                    message=self.messages[en], suggestion=self.tips[en])


def label(index, lang):
    if index:
        return f"R+{index}"
    return "RDC" if lang == "fr" else "Ground floor"


def _dimensions(header, count):
    raw = re.sub(r"[^\S\n]+", " ", folded(header))
    declared = {int(m[1]) for m in _DECLARATION.finditer(raw)}
    if declared and declared != {count-1}:
        raise Invalid("LEVEL_COUNT", "Programme", "Nombre d’étages incohérent.", "Conflicting floor count.",
                      "Faire correspondre R+1 ou R+2 aux niveaux décrits.",
                      "Match R+1 or R+2 to the storeys provided.")
    heights = {_metres(m[1], m[2])*1000 for m in _HEIGHT.finditer(raw)}
    if len(heights) != 1 or any(v % 1 or not 2600 <= v <= 3600 for v in heights):
        raise Invalid("LEVEL_HEIGHT", "Programme", "Hauteur d’étage unique requise de 2,60 à 3,60 m.",
                      "Provide one floor-to-floor height between 2.60 and 3.60 m.",
                      "Indiquer une hauteur de sol fini à sol fini, par exemple « Hauteur d’étage 3 m ».",
                      "Specify finished floor to finished floor, e.g. “Floor height 3 m”.")
    env = envelope(raw)
    doors = {_metres(m["value"], m["unit"]) for m in _DOOR.finditer(raw)}
    if len(doors) > 1:
        raise Invalid("LEVEL_DOOR", "Programme", "Plusieurs passages libres demandés.",
                      "Conflicting door clearances.", "Indiquer un minimum commun.", "Specify one shared minimum.")
    env["min_door"] = float(next(iter(doors), Decimal(".8")))
    keys = ("width", "depth", "wall", "partition", "min_door")
    if any(not env.get(k) or Decimal(str(env[k]))*1000 % 1 for k in keys):
        raise Invalid("LEVEL_DIMENSIONS", "Programme", "Dimensions extérieures ou épaisseurs manquantes ou ambiguës.",
                      "Missing or ambiguous dimensions or wall thicknesses.",
                      "Indiquer une enveloppe commune, les murs extérieurs et les cloisons au millimètre.",
                      "Give one common envelope, outer walls and partitions in whole millimetres.")
    size = [round(env[k]*1000) for k in keys]
    w, h, a, t, d = size
    if not (6000 <= w <= 23000 and 6500 <= h <= 15000 and 120 <= a <= 450
            and 60 <= t <= 250 and 800 <= d <= 1000):
        raise Invalid("LEVEL_RANGE", "Programme", "Dimensions hors de la famille à escalier en U.",
                      "Dimensions outside the U-stair family.",
                      "Largeur 6–23 m, profondeur 6,5–15 m, murs 12–45 cm, cloisons 6–25 cm, passage 80–100 cm.",
                      "Width 6–23 m, depth 6.5–15 m, walls 12–45 cm, partitions 6–25 cm, clearance 80–100 cm.")
    # Decline leftover text instead of losing a site, stair or footprint constraint.
    for pattern in (_OUTER, *_THICKNESS.values(), _DOOR, _HEIGHT, _DECLARATION):
        raw = pattern.sub(" ", raw)
    raw = re.sub(r"\b(?:maison|individuelle|villa|immeuble|habitation|house|home|building|programme|brief)\b", "", raw)
    if raw.strip(" •\n\r.-—*:;,"):
        raise Invalid("LEVEL_HEADER", "Programme", "Une instruction d’en-tête reste à préciser.",
                      "An additional header instruction needs clarification.",
                      "Reprendre l’exemple et regrouper les contraintes à la fin.",
                      "Use the example and put constraints at the end.")
    return env, size, int(heights.pop())


def _floor(section, index, lang):
    name = label(index, lang)
    result = analyse(clean_source(section), lang)
    if (not result["rooms"] or result["notes"] or result["constraints"]
            or len(result["instructions"]) != len(result["rooms"])
            or any(not r["area"] for r in result["rooms"])):
        raise Invalid("LEVEL_ROOMS", name, "Programme incomplet ou instruction non mesurée à ce niveau.",
                      "Incomplete schedule or unmeasured instruction on this level.",
                      "Indiquer chaque pièce avec sa surface en m² et regrouper les contraintes à la fin.",
                      "Give each room an area in m² and put constraints at the end.")
    rows = _rows(result["rooms"])
    for row in rows:
        key = re.sub(r" \d+$", "", _normalize(row["name"]))
        row["role"] = "other"
        for role, pattern in [*PATTERNS.items(), *_OTHER_ROLES.items(),
                              ("office", "bureau|office"), ("storage", "dressing|rangement|storage|archives")]:
            if re.fullmatch(pattern, key):
                row["role"] = role
                break
        if re.search(r"\b(?:fermee?|closed)\b", key):
            row["closed"] = True
        if row["role"] == "other" or len(row["name"]) > 64:
            raise Invalid("LEVEL_ROOM_TYPE", name, "Une pièce n’est pas prise en charge.",
                          "Unsupported room type.", "Préciser le type de pièce ou séparer les usages.",
                          "Specify room type or separate mixed uses.")
    roles = [r["role"] for r in rows]
    if (len(rows) > 12 or len({_normalize(r["name"]) for r in rows}) != len(rows)
            or roles.count("entry") != int(index == 0) or not set(roles) & {"bath", "wc"}
            or any(roles.count(r) > 1 for r in ("stairs", "corridor", "living", "kitchen", "bath", "wc"))
            or "kitchen" in roles and "living" not in roles):
        raise Invalid("LEVEL_PROGRAM", name, "Programme incompatible avec le noyau superposé.",
                      "Programme incompatible with a stacked core.",
                      "Prévoir une entrée au RDC uniquement, des sanitaires à chaque niveau, un séjour avec toute cuisine "
                      "et au plus douze lignes distinctes par niveau.",
                      "Use a ground-floor entry only, a bathroom or WC on each floor, living room beside any kitchen "
                      "and up to twelve distinct rooms per floor.")
    return rows


def read(text, lang):
    if not isinstance(text, str) or not 0 < len(text) <= 4000:
        text = ""
    sections = _RULES.split(text, maxsplit=1)
    body = sections[0]
    markers = floor_labels(body)
    indices = [int(m[1][-1]) if m[1][-1].isdigit() else 0 for m in markers]
    if indices not in ([0, 1], [0, 1, 2]):
        raise Invalid("LEVEL_COUNT", "Programme", "Niveaux manquants, en double ou dans le désordre.",
                      "Missing, duplicate or unordered levels.", "Séparer le programme par RDC :, R+1 :, puis R+2 : si nécessaire.",
                      "Use Ground floor:, R+1:, then R+2: if applicable.")
    env, size, height = _dimensions(body[:markers[0].start()], len(markers))
    floors = [_floor(body[m.end():markers[i+1].start() if i+1 < len(markers) else len(body)], i, lang)
              for i, m in enumerate(markers)]
    source = [s.strip("•- \t") for s in sections[-1].splitlines() if s.strip()] if len(sections) > 1 else []
    all_rooms = [dict(name=row["name"], count=1) for group in floors for row in group]
    if any(re.match(r"(?:cuisine ouverte|open kitchen)", _normalize(r["name"])) for r in all_rooms):
        source.append("Cuisine ouverte sur le séjour" if lang == "fr" else "Kitchen open to living room")
    rules = [r.model_dump() for r in _requirements(dict(rooms=all_rooms, notes=[], instructions=[], constraints=source))]
    return env, size, height, floors, rules
