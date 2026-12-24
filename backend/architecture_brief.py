"""SMK 2.8. Local architectural brief, no network, billing or persistence.

Only whole clauses matched by the grammar can become executable rules. Any
unrecognised clause stays visible as a review request with its original text.
"""
import brief_dialogue as dialogue
from decimal import Decimal
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from brief_interpreter import _AREA, _BULLET, _DIMS, _DOOR, _INLINE, _fold, _metres, analyse


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Room(Record):
    name: str
    count: int
    area: float | None
    group: Literal["living", "private", "service", "circulation", "outdoor", "other"]


class Envelope(Record):
    width: float | None
    depth: float | None
    wall: float | None
    partition: float | None
    min_door: float | None


class _RuleFields(Record):
    id: str
    source: str
    mandatory: bool
    target: str | None
    direction: Literal["north", "south", "east", "west"] | None
    value_mm: int | None


class Requirement(_RuleFields):
    kind: Literal["orientation", "open_to", "access", "window", "separate", "no_access", "min_door",
                  "style", "site", "patio", "no_opening", "review"]
    subject: str | None


class DiningRequirement(_RuleFields):
    """A seat count is never a length. Keep the other rules' schema unchanged."""
    kind: Literal["dining"]
    subject: Literal["living"]
    seats: Literal[4, 6]


class Program(Record):
    version: Literal["2.8"]
    building_type: Literal["studio", "apartment", "house", "villa", "office", "unknown"]
    levels: int | None
    rooms: list[Room]
    envelope: Envelope
    requirements: list[Requirement | DiningRequirement]
    missing: list[str]


def structured_format() -> dict:
    """Strict JSON schema only. There is intentionally no model invocation."""
    schema = Program.model_json_schema()
    for model in (schema, *schema["$defs"].values()):
        for field in model["properties"].values():
            if "const" in field:
                field["enum"] = [field.pop("const")]
    return {"type": "json_schema", "name": "smk_program_28", "strict": True, "schema": schema}


def _normalize(text):
    return " ".join(_fold(text).replace("’", "'").split())


_SUBJECTS = {
    "accueil": "reception", "reception": "reception", "reception area": "reception",
    "entree": "entry", "entree principale": "entry", "entry": "entry", "entrance": "entry",
    "sejour": "living", "salon": "living", "living room": "living", "living": "living",
    "chambre parentale": "master", "suite parentale": "master", "master bedroom": "master",
    "main bedroom": "master", "chambres": "bedroom", "chaque chambre": "bedroom",
    "bedrooms": "bedroom", "each bedroom": "bedroom", "every bedroom": "bedroom",
    "grande fenetre": "large_window", "large window": "large_window",
    "cuisine": "kitchen", "kitchen": "kitchen", "wc": "wc", "toilet": "wc",
    "salle de bain": "bath", "salle de bains": "bath", "salle d'eau": "bath", "bathroom": "bath",
    "degagement": "corridor", "couloir": "corridor", "corridor": "corridor", "hallway": "corridor",
}
_DIRECTIONS = {"nord": "north", "sud": "south", "est": "east", "ouest": "west",
               "north": "north", "south": "south", "east": "east", "west": "west"}
_FACING = re.compile(r"(.+?) (?:oriente[es]* |orient[es]* |donne |faces? |facing )?"
                     r"(?:au |a l'|vers le |vers l'|cote |sur le |sur l'|to the |on the )?(" + "|".join(_DIRECTIONS) + r")(?: side)?")
# Party-wall status by itself never implies an opening prohibition. Only
# explicit blind sides can be verified against the outside of the footprint.
_SIDE = r"((?:nord|sud|est|ouest)(?: et (?:nord|sud|est|ouest))?)"
_BLIND = re.compile(
    rf"(?:facades?|murs?) (?:mitoyen(?:ne)?s? )?{_SIDE} (?:mitoyen(?:ne)?s? )?(?:sans ouvertures?|aveugles?)|"
    rf"(?:aucune ouverture|pas d'ouverture) sur (?:la facade|le mur) (?:mitoyen(?:ne)? )?{_SIDE}|"
    r"(?:no openings? (?:on|in) (?:the )?(north|south|east|west) (?:party wall|wall|facade|elevation)|"
    r"(north|south|east|west) (?:party wall|wall|facade|elevation) without openings?)")
_BEDROOMS = r"(?:(?:les |toutes les |chaque )?chambres?|(?:the |all |each |every )?bedrooms?)"
_CORRIDOR = r"(?:(?:le )?(?:degagement|couloir)|(?:the )?(?:corridor|hallway))"
_HAS_FR = r"(?:(?:a|ont|avec|possede(?:nt)?|doi(?:t|vent) avoir) (?:chacune )?|dispose(?:nt)? d')"
_HAS_EN = r"(?:has|have|with|needs?|must have|requires?)"
_WINDOW = (r"(?:" + _HAS_FR + r"(?:une|des) fenetres?|"
           + _HAS_EN + r" (?:a )?windows?)(?: chacune?| each)?")
_ACCESS = (r"(?:(?:" + _HAS_FR + r")?(?:(?:un|des) )?acces(?: directs?)? (?:par|depuis|via|au)|"
           r"(?:(?:sont|est|doi(?:t|vent) etre) )?(?:desservies? par|accessibles? (?:depuis|par|via))|"
           r"(?:is |are |must be )?(?:accessible|reached|accessed) (?:from|via|through)|"
           r"(?:" + _HAS_EN + r" )?(?:an )?(?:direct )?access (?:via|from|to|through)) " + _CORRIDOR)
_BATH = (r"(?:salle (?:d'eau|de bains?)|bathroom|shower room)(?: (?:avec|with) wc)? "
         r"(?:(?:est )?accessible (?:depuis|par) (?:l')?entree|(?:is )?(?:accessible|reached|accessed) "
         r"from (?:the )?(?:entry|entrance))")
_OPEN = (r"(?:cuisine ouverte (?:sur|vers) (?:le )?(?:sejour|salon)|"
         r"kitchen (?:is )?open (?:to|onto) (?:the )?living room)")
_WC = r"(?:wc (?:separe|independant)s?|(?:separate|independent) (?:wc|toilet))"
_NO_ACCESS = re.compile(r"(?:sans acces(?: direct)? (?:depuis|par)|no (?:direct )?access from) (.+)")
# Never split the decimal part of a measurement.
_SEPARATORS = re.compile(r"[;!?]+|(?<!\d)[,.]|[,.](?!\d)")
_AND = re.compile(r"\s+(?:et|and)\s+", re.I)
_OPTION = (r"(?:si possible|de preference|idealement|facultati(?:f|ve)|optionnel(?:le)?|preference|"
           r"if possible|preferably|ideally|optional)")
_PREFIX_OPTION = re.compile(r"^(?:"+_OPTION+r"|je prefere(?: que)?)(?:\s*:\s*|\s+)")
_SUFFIX_OPTION = re.compile(r"\s+\(?"+_OPTION+r"\)?$")
_STYLES = {
    "moderne": "modern", "modern": "modern", "marocain": "moroccan", "marocaine": "moroccan",
    "moroccan": "moroccan", "traditionnel": "traditional", "traditionnelle": "traditional",
    "traditional": "traditional", "contemporain": "contemporary", "contemporaine": "contemporary",
    "contemporary": "contemporary", "classique": "classic", "classic": "classic",
    "minimaliste": "minimalist", "minimalist": "minimalist",
}
_STYLE = re.compile(r"(?:style|architecture|design)\s*(?::|=)?\s*("+"|".join(_STYLES)+r")\b")
_SITE = re.compile(r"(?:(?:(?:implanter|inscrire|placer|integrer) (?:l'|le |la )?"
                   r"(?:enveloppe|batiment|maison|construction) )?(?:sur|dans) (?:un |une |le |la )?)?"
                   r"(?:terrain|parcelle|site|plot|lot)(?: area)?\s*(?:de|of|:|=)?\s*"
                   r"(\d{1,8}(?:[.,]\d{1,4})?)\s*(?:m2|sqm|sq m|metres? carres?|square met(?:er|re)s?)\b")
_PATIO = re.compile(r"(?:(?:un |le )?patio (?:central|au centre)(?: a ciel ouvert)?|"
                    r"(?:a )?central (?:open[- ]air )?(?:patio|courtyard))")
_SEATS = {"4": 4, "four": 4, "quatre": 4, "6": 6, "six": 6}
_CAPACITY = r"(" + "|".join(_SEATS) + r")"
_MEAL_FR = r"(?:table(?: a manger| de repas)?|coin repas)"
_DINING = re.compile(
    r"(?:(?:sejour|salon) avec (?:une |un )?|living room with (?:a )?)?"
    r"(?:"
    rf"{_MEAL_FR}(?: *: *| (?:de |pour |avec )?){_CAPACITY}"
    r" (?:places|personnes|couverts|chaises|convives)|"
    rf"{_MEAL_FR} pour {_CAPACITY}|"
    rf"{_CAPACITY} (?:places|couverts) a table|"
    rf"(?:dining )?table (?:for|with|seats|seating) {_CAPACITY}(?: people| persons| guests| seats| chairs)?|"
    rf"{_CAPACITY}[- ](?:seat|seater|person) (?:dining )?table"
    r")(?: dans le (?:sejour|salon)| in the living room)?"
    r"(?: (?:est )?obligatoire| (?:is )?(?:required|mandatory))?")


def _subject(text):
    return _SUBJECTS.get(re.sub(r"^(?:(?:les?|la|the|une?|a) |l')", "", text))


def _rule(kind, subject=None, target=None, *, direction=None, value_mm=None):
    return dict(kind=kind, subject=subject, target=target, direction=direction, value_mm=value_mm)


def _match(clause, context, bedroom_count):
    # Remove a single positive request prefix. No substring matching or
    # stripping of negations. Compound unknown instructions stay for review.
    value = re.sub(r"^(?:je (?:souhaite|voudrais|veux|demande)(?: que)? |"
                   r"(?:place[rz]?|mets?|prevoir|prevoyez|ajoute[rz]?|orienter) |"
                   r"(?:please )?(?:i want|i need|i would like|put|place|add|provide) )", "", _normalize(clause))
    value = re.sub(r"^(?:(?:le|la|les|un|une|the|a|an) |l')", "", value)
    value = re.sub(r"\b(?:doit|devrait) (?:etre |se trouver |donner )", "", value)
    value = re.sub(r"\b(?:donne|donnant) (?:sur |vers )(?=(?:l'|le )(?:nord|sud|est|ouest)$)", "sur ", value)
    if match := _BLIND.fullmatch(value):
        sides = next(part for part in match.groups() if part is not None)
        return [_rule("no_opening", "facade", direction=_DIRECTIONS[side]) for side in _AND.split(sides)]
    if match := _DINING.fullmatch(value):
        capacity = next(word for word in match.groups() if word is not None)
        return [dict(_rule("dining", "living"), seats=_SEATS[capacity])]
    if re.fullmatch(r"(?:cuisine (?:fermee|separee|independante)(?: du (?:sejour|salon))?|"
                    r"(?:closed|separate|enclosed) kitchen)", value):
        return [_rule("separate","kitchen")]
    if re.fullmatch(r"(?:toutes les )?chambres? donne(?:nt)? sur (?:le )?(?:couloir|degagement)", value):
        return [_rule("access","bedroom","corridor")]
    if match := _STYLE.fullmatch(value):
        return [_rule("style", _STYLES[match[1]])]
    if (match := _SITE.fullmatch(value)) and (number := Decimal(match[1].replace(",", "."))) > 0:
        return [_rule("site", format(number.normalize(), "f"))]
    if _PATIO.fullmatch(value):
        return [_rule("patio", "central")]
    if re.fullmatch(r"(?:une )?grande fenetre (?:dans|donnant sur|pour) (?:le )?(?:salon|sejour)", value):
        return [_rule("window", "large_window")]
    if match := _FACING.fullmatch(value):
        subjects = [_subject(s) for s in _AND.split(match[1])]
        if all(subjects):
            return [_rule("orientation", s, direction=_DIRECTIONS[match[2]]) for s in subjects]
    if re.fullmatch(_OPEN, value):
        return [_rule("open_to", "kitchen", "living")]
    if re.fullmatch(_BATH, value):
        return [_rule("access", "bath", "entry")]
    if re.fullmatch(_WC, value):
        return [_rule("separate", "wc")]
    if context == "wc" and (match := _NO_ACCESS.fullmatch(value)):
        targets = [_subject(s) for s in re.split(r" (?:ou|or|et|and|ni) ", match[1])]
        if all(t in ("living", "kitchen") for t in targets):
            return [_rule("no_access", "wc", t) for t in targets]
    if match := _DOOR.fullmatch(value):
        mm = _metres(match["value"], match["unit"]) * 1000
        if (match["before"] or match["mid"] or match["after"]) and mm > 0 and mm == int(mm):
            return [_rule("min_door", value_mm=int(mm))]
    if match := re.fullmatch(r"(?:les )?(deux|trois|quatre|two|three|four|\d{1,2}) (chambres|bedrooms) (.+)", value):
        n = {"deux": 2, "two": 2, "trois": 3, "three": 3, "quatre": 4, "four": 4}.get(match[1], match[1])
        if int(n) != bedroom_count:
            return []
        value = match[2] + " " + match[3]
    if match := re.fullmatch(_BEDROOMS + r" (.+)", value):
        rules = []
        for part in _AND.split(match[1]):
            if re.fullmatch(_WINDOW, part) or (rules and re.fullmatch(r"(?:une fenetre|des fenetres|a window|windows)", part)):
                rules.append(_rule("window", "bedroom"))
            elif re.fullmatch(_ACCESS, part):
                rules.append(_rule("access", "bedroom", "corridor"))
            else:
                return []
        return rules
    return []


def _requirements(result):
    rules = []
    count = sum(r["count"] for r in result["rooms"] if re.search(
        r"\b(?:chambres?|bedrooms?|suite parentale)\b", _normalize(r["name"])))

    def append(source, matched, mandatory=True):
        for rule in matched or [_rule("review")]:
            if rule["kind"] == "style":
                mandatory = False
            if rule["kind"] in ("site", "style", "patio") and any(
                    r.kind == rule["kind"] and r.subject == rule["subject"] and r.mandatory == mandatory
                    for r in rules):
                continue
            # A stylistic brief must be displayed for architectural review.
            model = DiningRequirement if rule["kind"] == "dining" else Requirement
            rules.append(model(id=f"R{len(rules)+1:02d}", source=source,
                               mandatory=mandatory, **rule))

    def parse(source, context):
        value = _normalize(source)
        core = _SUFFIX_OPTION.sub("", _PREFIX_OPTION.sub("", value))
        return _match(core, context, count), core == value

    for line in result["constraints"]:
        if not line.strip(" •–—-\t"):
            continue
        context = None
        pending = ""
        for clause in _SEPARATORS.split(line):
            clause = clause.strip()
            if re.fullmatch(_OPTION, _normalize(clause)):
                pending = clause
                continue
            if pending and clause:
                clause = pending + " " + clause
                pending = ""
            if not clause:
                continue
            matched, required = parse(clause, context)
            if matched:
                append(clause, matched, required)
                context = matched[-1]["subject"]
            else:
                # Retry independent coordinated clauses only after attempting a
                # shared subject or direction. Never drop the unmatched parts.
                for fragment in _AND.split(clause):
                    matched, required = parse(fragment, context)
                    append(fragment, matched, required)
                    context = matched[-1]["subject"] if matched else None
        if pending:
            append(pending, [], False)
    # Explicit directives outside a constraints section also require attention.
    for source in result["notes"]:
        if source in result["constraints"]:
            continue
        normalized = _normalize(source)
        if (_STYLE.fullmatch(normalized) or _SITE.fullmatch(normalized)
                or _PATIO.fullmatch(normalized)):
            append(source, *parse(source, None))
        elif (source in result["instructions"] and not _INLINE.search(normalized)
              and any(_normalize(room["name"]) in normalized for room in result["rooms"])
              and not _PREFIX_OPTION.match(normalized) and not _SUFFIX_OPTION.search(normalized)):
            continue
        elif (source in result["instructions"] or _INLINE.search(normalized)
              or _PREFIX_OPTION.match(normalized) or _SUFFIX_OPTION.search(normalized)):
            # An orientation can precede or follow the area on a room line.
            # Keep the original for display, strip only a single measurement.
            line = _BULLET.sub("", source)
            measures = [m for pattern in (_AREA, _DIMS) for m in pattern.finditer(line)]
            # Never discard dimensions imposed on the furniture itself.
            dining = re.search(r"\b(?:table|coin repas)\b", normalized)
            living = re.match(r"^(?:le |un |the |a )?(?:sejour|salon|living room)\b", _normalize(line))
            if len(measures) == 1 and (not dining or (living and _AREA.search(line))):
                m = measures[0]
                before = line[:m.start()].rstrip(" :")
                if dining:
                    before = re.sub(r" (?:de|of)$", "", before, flags=re.I)
                line = before + " " + line[m.end():].lstrip(" :")
            append(source, *parse(line, None))
        else:
            # A site or stylistic descriptor in a project introduction never
            # supplies the building envelope or a synthetic room.
            intro = re.search(r"\b(?:villa|maison|appartement|house|apartment|studio)\b", normalized)
            if intro and not re.search(r"\b(?:sans|pas|non|no|without|not)\b", normalized):
                for fact in (_STYLE, _SITE, _PATIO):
                    for match in fact.finditer(normalized):
                        append(source, _match(match[0], None, count))
                modifier = normalized[intro.end():].strip().split()
                if modifier and modifier[0] in _STYLES:
                    append(source, [_rule("style", _STYLES[modifier[0]])])
    for room in result["rooms"]:
        if _PATIO.fullmatch(_normalize(room["name"])) and not any(r.kind == "patio" for r in rules):
            append(room["name"], [_rule("patio", "central")])
        if _normalize(room["name"]) in ("cuisine ouverte", "open kitchen", "open-plan kitchen"):
            if not any(r.kind == "open_to" for r in rules):
                append(room["name"], [_rule("open_to", "kitchen", "living")])
        if re.fullmatch(r"cuisine (?:fermee|separee|independante)|(?:closed|enclosed|separate) kitchen",
                        _normalize(room["name"])):
            if not any(r.kind == "separate" and r.subject == "kitchen" for r in rules):
                append(room["name"], [_rule("separate","kitchen")])
    return rules


def _metadata(text):
    kinds = {"studio": "studio", "appartement": "apartment", "apartment": "apartment",
             "house": "house", "maison": "house", "villa": "villa", "office building": "office",
             "cabinet professionnel": "office", "professional practice": "office",
             "professional office": "office", "medical office": "office", "cabinet medical": "office"}
    found = {kinds[k] for k in re.findall(r"\b(?:" + "|".join(kinds) + r")\b", text)}
    levels = {1 + int(s) for s in re.findall(r"\br\s*\+\s*(\d{1,2})\b", text)}
    levels.update(int(s) for s in re.findall(r"\b([1-9]\d?) (?:niveaux?|levels?|storeys?|stories)\b", text))
    if re.search(r"\b(?:plain[ -]pied|single[ -](?:stor(?:e)?y|level)|one[ -]level)\b", text):
        levels.add(1)
    return (found.pop() if len(found) == 1 else "unknown", levels.pop() if len(levels) == 1 else None)


def _base(text, lang):
    if not isinstance(text, str) or not 0 < len(text) <= 4000:
        return analyse(text, lang)
    clean = dialogue.clean_source(text)
    result = analyse(clean, lang)
    for change in dialogue.corrected(text)[1]:
        word = change.split(" → ")[0]
        for line in re.split(r"\n| +(?:et|and) +", text):
            if word in line and line not in result["notes"]:
                result["notes"].append(line)
    if "envelope" not in result:
        # Width/depth can be unknown before wall thickness is supplied.
        from brief_interpreter import _THICKNESS
        env = {}
        for k, pattern in _THICKNESS.items():
            values = {float(_metres(m[1], m[2])) for m in pattern.finditer(_normalize(clean))}
            if len(values) == 1:
                env[k] = values.pop()
        if env:
            result["envelope"] = env
    return result


def _complete(result, text, lang):
    source = _normalize(text) if isinstance(text, str) and len(text) <= 4000 else ""
    kind, levels = _metadata(dialogue.corrected(source)[0])
    markers = dialogue.floor_labels(text) if source else []
    if markers:
        top = max((int(m[1][-1]) if m[1][-1].isdigit() else 0) for m in markers)
        levels = max(levels or 0, top+1)
    envelope = result.get("envelope", {})
    missing = [k for k in ("width", "depth", "wall", "partition") if k not in envelope]
    if not result["rooms"]:
        missing.append("rooms")
    missing.extend("area:" + r["name"] for r in result["rooms"] if r["area"] is None)
    program = Program(version="2.8", building_type=kind, levels=levels, rooms=result["rooms"],
                      envelope=Envelope(**{k: envelope.get(k) for k in Envelope.model_fields}),
                      missing=missing, requirements=dialogue.rules_for(result))
    result.pop('amendments', None)
    result["program"] = program.model_dump()
    return result


def interpret(text, lang="fr"):
    """Keep the original API and replay explicit amendments before validation."""
    if isinstance(text, str) and dialogue.TURN in text:
        result = dialogue.replay(text, lang)
    else:
        result = _base(text, lang)
    return _complete(result, text, lang)


def parse_edit(text):
    """Return a proposed operation only. Callers must resolve the room unambiguously."""
    if not isinstance(text, str) or not 0 < len(text) <= 160:
        return None
    line = text.strip().rstrip(".")
    if m := re.fullmatch(r"(?:passe[r]?|modifie[r]?|fixe[r]?|set|change) (?:le |la |the |l['’])?"
                         r"(.{1,64}?) (?:à|a|to) (\d{1,5}(?:[.,]\d{1,2})?)\s*(?:m²|m2|sqm)", line, re.I):
        area = Decimal(m[2].replace(",", "."))
        if 0 < area <= 10000:
            return {"action": "set_area", "name": m[1], "area": float(area)}
    if m := re.fullmatch(r"(verrouille[r]?|d[ée]verrouille[r]?|unlock|lock) (?:le |la |the |l['’])?(.{1,64})", line, re.I):
        return {"action": "unlock" if _normalize(m[1]).startswith(("de", "un")) else "lock", "name": m[2]}
    return None
