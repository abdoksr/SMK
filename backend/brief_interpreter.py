"""Local, reviewable FR/EN architectural briefs. No network or persistent training.

Shapes and amounts are extracted only from the brief. A supervised nearest-example
model proposes a functional group, never dimensions or construction requirements.
"""
from collections import Counter, defaultdict
from decimal import Decimal
from math import log, sqrt
import re
import unicodedata

# Original bilingual annotations. The groups are editable design suggestions.
EXAMPLES = {
    "living": (
        "salon", "salon marocain", "séjour", "pièce de vie", "salle à manger", "salon de réception",
        "salle de jeux", "salle polyvalente", "salle de réunion", "salon familial", "salle de sport",
        "living room", "family room", "lounge", "dining room", "playroom", "meeting room", "gym",
    ),
    "private": (
        "chambre", "chambre parentale", "chambre d'enfant", "suite parentale", "suite", "bureau",
        "dressing", "bibliothèque", "espace nuit", "chambre d'amis", "cabinet de travail",
        "bedroom", "master bedroom", "guest room", "study", "office", "home office", "library",
        "nursery", "walk in closet", "sleeping area",
    ),
    "service": (
        "cuisine", "cuisine ouverte", "cuisinette", "cellier", "buanderie", "cave", "local technique",
        "sanitaires", "WC", "toilettes", "salle de bains", "salle d'eau", "salle de douche", "douche",
        "SDB", "SDE", "hammam", "garage", "réserve", "rangement", "débarras", "chambre froide",
        "bathroom", "shower room", "kitchen", "pantry", "laundry room", "toilet", "utility room",
        "storage", "cold room", "restroom", "basement storage",
    ),
    "circulation": (
        "entrée", "hall", "hall d'entrée", "couloir", "dégagement", "escalier", "sas", "palier",
        "cage d'escalier", "circulation", "ascenseur", "vestibule", "entrée principale", "entry", "entrance hall",
        "entrance", "foyer", "corridor", "lobby", "hallway", "stairs", "staircase", "landing", "lift",
        "accueil", "hall d'accueil", "réception", "reception", "reception area",
    ),
    "outdoor": (
        "jardin", "terrasse", "balcon", "patio", "cour", "piscine", "loggia", "pergola", "toit terrasse",
        "terrasse couverte", "véranda", "porche", "garden", "terrace", "balcony", "courtyard", "pool",
        "swimming pool", "porch", "outdoor dining", "roof terrace",
    ),
    "other": (
        "atelier", "boutique", "magasin", "galerie", "espace commercial", "salle d'exposition",
        "salle de classe", "local commercial", "cabinet médical", "workshop", "shop", "store",
        "classroom", "gallery", "showroom",
    ),
}


def _fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def _tokens(text):
    words = re.findall("[a-z]+", _fold(text))
    return [{"bureaux": "bureau", "locaux": "local"}.get(
        w, w[:-1] if len(w) > 3 and w.endswith("s") else w) for w in words]


def _features(words):
    # Character trigrams tolerate spelling variants, whole tokens favour precise terms.
    result = Counter()
    for word in words:
        if len(word) < 2 or word in ("de", "du", "des", "the", "le", "la"):
            continue
        result["=" + word] += 2
        padded = "^" + word + "$"
        result.update(padded[i:i+3] for i in range(len(word)))
    return result


class _Groups:
    """TF-IDF cosine nearest neighbour with abstention on weak or tied matches."""

    def __init__(self, annotations):
        self.rows = [(group, _tokens(example)) for group, items in annotations.items() for example in items]
        self.starts = {words[0] for _, words in self.rows}
        examples = [_features(words) for _, words in self.rows]
        frequencies = Counter(feature for row in examples for feature in row)
        self.weight = {f: 1 + log((1 + len(examples)) / (1 + n)) for f, n in frequencies.items()}
        self.index = defaultdict(list)
        for i, row in enumerate(examples):
            for feature, value in self._vector(row).items():
                self.index[feature].append((i, value))

    def _vector(self, features):
        weights = {f: n * self.weight.get(f, 3) for f, n in features.items()}
        length = sqrt(sum(value * value for value in weights.values()))
        return {f: value / length for f, value in weights.items()}

    def predict(self, name):
        words = _tokens(name)
        if not words:
            return None
        scores = Counter()
        for feature, scale in self._vector(_features(words)).items():
            for i, weight in self.index.get(feature, ()):
                scores[i] += scale * weight
        groups = Counter()
        for i, score in scores.items():
            group = self.rows[i][0]
            groups[group] = max(groups[group], score)
        if not groups:
            return None
        group, score = groups.most_common(1)[0]
        if score < 0.43 or (words[0] not in self.starts and score < 0.73):
            return None
        if any(other != group and score - value < 0.075 for other, value in groups.items()):
            return "other"
        return group


_MODEL = _Groups(EXAMPLES)
_COUNTS = {word: i for names in ("un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize",
                                  "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen")
           for i, word in enumerate(names.split(), 1)}
_COUNTS.update(une=1, a=1, an=1, vingt=20, thirty=30, trente=30, twenty=20)
_FLAGS = re.I
# Keep decimal commas and decimal points. Split only outside a pair of digits.
_BREAK = re.compile(r"[;!?\n\r•]+|(?<!\d)[,.]|[,.](?!\d)|\s+[+&]\s+", _FLAGS)
_WITH = re.compile(r"\s+(?:avec|with|et|and)\s+", _FLAGS)
# A small, explicit list prevents autocorrection of unfamiliar architectural terms.
_SPELLING = {
    "cuissine": "cuisine", "cuisne": "cuisine", "cuisinne": "cuisine", "cuisinee": "cuisine",
    "cuisnie": "cuisine", "chmbre": "chambre", "chamrbe": "chambre", "chambr": "chambre",
    "sejouur": "séjour", "sejor": "séjour", "entreee": "entrée", "degagementt": "dégagement",
    "deggagement": "dégagement", "kithcen": "kitchen", "bedrom": "bedroom", "bathrom": "bathroom",
}
# Unqualified room labels such as « séjour avec coin repas » stay intact.
_MEAL = (r"tables?\b|coin repas(?= (?:pour|avec|de) |(?: *: *| )\w+ "
         r"(?:places|personnes|couverts|chaises|convives)\b)")
_INLINE = re.compile(r"\b(?:au nord|au sud|a l['’](?:est|ouest)|(?:to the |facing )(?:north|south|east|west)|"
                     rf"{_MEAL}|"
                     r"accessible depuis|ouverte? sur|open to|desservies? par|wc separe|chaque chambre|"
                     r"sans acces|no direct access|sans vue|aucune?|obligatoire|must|interdit|proscrire|"
                     r"mitoyen(?:ne)?s?|aveugles?|sans ouvertures?|"
                     r"pas d['’]ouvertures?|party walls?|(?:no|without) openings?|"
                     r"acces (?:depuis|par|via|au (?:degagement|couloir))|access (?:from|via|to)|accessed from|accessibles? par|"
                     r"si possible|de preference|idealement|if possible|preferably|ideally|"
                     r"fenetres?|windows?|portes?|doors?|passage libre|clear opening)\b")

_BULLET = re.compile(r"^(?:[-–—*•]\s+|\d{1,2}[.)]\s+)")
_SECTION = re.compile(
    r"^(?:(?P<constraints>contraintes?|contrantes?|constraints?|requirements?)|"
    r"(?:program(?:me)?|pi[èe]ces|rooms?|room schedule|surfaces?)(?:\s*\([^)]*\))?)"
    r"\s*(?::\s*|$)", _FLAGS)
_REVIEW = re.compile(r"^(?:avant de|before|attends? (?:ma|la)|wait for|présente(?:-moi)?|"
                     r"montre-moi|present|show me|first present)\b", _FLAGS)
_DRAWING = re.compile(r"^(?:(?:dessine[rz]?|trace[rz]?|draw|show)\s+(?:(?:les|the)\s+)?"
                      r"(?:murs?|portes?|fenêtres?|cotes?|walls?|doors?|windows?|dimensions?)|"
                      r"export(?:e[rz]?)?|génère (?:le|un) (?:plan|dxf|pdf)|generate (?:the|a) (?:plan|dxf|pdf))\b", _FLAGS)

# A suffix is an identifier only alongside an unambiguous field separator.
# In particular, never interpret the first bound of "12 à 15 m²" as a room ID.
_INDEXED = re.compile(r"[^\d]+\s[0-9]{1,2}")
_NUMBER = r"[0-9]{1,5}(?:[.,][0-9]{1,6})?"
_AREA = re.compile(rf"(?<![\d.,+-])({_NUMBER})\s*(?:m\s*(?:²|\^?2)|sqm|sq m|"
                   r"m[èe]tres? carr[ée]s?|square met(?:er|re)s?)\b", _FLAGS)
_DIMS = re.compile(rf"(?<![\d.,+-])({_NUMBER})\s*(mm|cm|m)?\s*(?:x|×|\*|sur|by)\s*"
                   rf"({_NUMBER})\s*(mm|cm|m)\b", _FLAGS)
_PREFIX = re.compile(r"^(?:(?:je (?:voudrais|souhaite|veux)|j['’]aimerais|i (?:want|need)|please|"
                     r"pr[ée]voir|cr[ée]er?|ajouter?|dessiner?|concevoir|inclure|provide|include|add|draw|design|"
                     r"le|la|les|des|the|l['’])(?:\s+|(?<=['’])))+", _FLAGS)
_COUNT = re.compile(r"^(?:([0-9]+)(?:\s*[x×]\s*|\s+)|(" + "|".join(_COUNTS) + r")\s+)", _FLAGS | re.ASCII)
_CONTEXT = re.compile(r"\b(?:terrain|parcelle|lotissement|villa|maison|appartement|riad|logement|immeuble|"
                      r"batiment|emprise|constructible|surface totale|superficie|projet|r[+]\d+|rdc|"
                      r"site|plot|house|apartment|building|footprint|floor area|project|budget|ground floor|etage|"
                      r"cabinet professionnel|professional (?:practice|office)|"
                      r"sans|sauf|pas de|aucun|aucune|no|without|avoid|exclude)\b")
_DIRECTIVE = re.compile(r"^(?:acces|prevoir|orientation|orienter|placer|garder|conserver|eviter|relier|"
                        r"entree par|vue|access|keep|locate|facing|orient|allow|connect|place|avoid|"
                        r"open onto|proche|attenant|au nord|respecter|exclure|reserver|preserver|garantir)\b")
_QUALIFIER = re.compile(r"\b(?:environ|approximativement|minimum|maximum|min|max|au moins|au plus|"
                        r"entre|moins de|plus de|a partir|en tout|ensemble|reunies?|cumulees?|globales?|total\w*|"
                        r"approx\w*|about|at least|up to|between|combined|shared|around|or|ou)\b|[~<>±]")
_EACH = re.compile(r"\b(?:chacun[e]?|par (?:piece|chambre|unite)|each|per (?:room|unit|bedroom))\b")
_TRIM = " \t:-–—()[]"
_CLEAN = re.compile(r"\s+(?:de|of|[àa]|mesurant|measuring|sur|pour|for)\s*$", _FLAGS)


# Qualifiers after a room label are retained for review. In particular a bedroom
# overlooking a garden is still a bedroom, never an outdoor space.
_RELATION = re.compile(r"\s+(?:donnant|orient[ée]e?s?|ouvert(?:e)?s? sur|attenant(?:e)?s? [àa]|"
                       rf"(?:avec|with) (?=(?:une? |a )?(?:{_MEAL}|dining table\b|\w+ (?:places|couverts) à table|"
                       r"\w+[- ](?:seat|seater|person) (?:dining )?table\b))|"
                       r"proche|adoss[ée]e?s?|face [àa]|vers|[àa] c[oô]t[ée]|sur le|"
                       r"au (?:nord|sud)|[aà] l['’](?:est|ouest)|accessible depuis|accessible from|"
                       r"facing|overlooking|near|next to|adjacent to|opening onto)\b", _FLAGS)
_DIRECTION = re.compile(r"\b(?:nord|sud|ouest|est|north|south|east|west|pmr|accessible)\b")


def _number(value):
    return Decimal(value.replace(",", "."))


# Read dimensions only after an explicit label. In particular, a room, site,
# window or lot rectangle can never supply the building's width and depth.
_LENGTH = rf"([0-9]{{1,2}} [0-9]{{3}}|{_NUMBER})"
_UNIT = r"(mm|cm|m)"
_LINK = r" *(?:(?::|=|de|of|is) *)?"
_END = r"(?= *(?:$|[.,;!\n\r)]|(?:et|and|avec|with)\b))"
_OUTER = re.compile(
    r"(?:\b(?:enveloppe(?: exterieure| rectangulaire)?|emprise au sol|building footprint|"
    r"(?:(?:building|external|exterior|outer) )?envelope)|"
    # A dwelling can identify its own footprint in prose. Require an article
    # or a fresh field for standalone type codes to exclude labels like "chambre T2".
    r"\b(?:appartement|logement|apartment|flat|studio)(?: (?:de type )?[tf][1-9]\d?)?|"
    r"(?:^|(?<=[.;!?\n\r])|\b(?:un|le|mon|ce|du|type) )[-–—*• ]*[tf][1-9]\d?|"
    # Bare 'external dimensions' must start a field. A room can also have dimensions.
    r"(?:^|(?<=[.;!?\n\r]))[-–—*• ]*(?:dimensions exterieures|(?:external|exterior|outer) dimensions))\b"
    + _LINK + r"(?:rectangle (?:de |of )?)?"
    + _LENGTH + rf"\s*{_UNIT}?\s*(?:x|×|\*|sur|by)\s*{_LENGTH}\s*{_UNIT}\b" + _END)
_THICKNESSES = {
    "wall": r"murs? (?:exterieurs?|peripheriques?)|(?:external|exterior|outer) walls?",
    "partition": r"cloisons?(?: interieures?)?|(?:interior |internal )?partitions?|(?:internal|interior) walls?",
}
_THICKNESS = {
    field: re.compile(r"\b(?:" + label + r")\b(?: thickness)?" + _LINK + _LENGTH
                      + r"\s*" + _UNIT + r"\b(?: thick)?" + _END)
    for field, label in _THICKNESSES.items()
}
_DOOR = re.compile(
    r"\b(?P<before>minimum |min |au moins |at least )?(?:portes?|doors?|passage libre)\b(?: width)?"
    + _LINK + r"(?P<mid>minimum |min |au moins |at least )?(?P<value>" + _NUMBER + r")\s*"
    r"(?P<unit>mm|cm|m)\b(?: de large| wide)?(?:\s+(?P<after>minimum|min|au moins|at least))?" + _END)


def _metres(amount, unit):
    return _number(amount.replace(" ", "")) / {"m": 1, "cm": 100, "mm": 1000}[unit]


def envelope(text: str) -> dict:
    """Return only unique, explicit metric values, never a guessed depth or thickness."""
    if not isinstance(text, str) or len(text) > 4000:
        return {}
    source = re.sub(r"[^\S\r\n]+", " ", _fold(text).replace("\\\r", "\r").replace("\\\n", "\n"))
    sizes = {(_metres(m[1], m[2] or m[4]), _metres(m[3], m[4])) for m in _OUTER.finditer(source)}
    if len(sizes) != 1:
        return {}
    width, depth = sizes.pop()
    if min(width, depth) <= 0:
        return {}
    result = {"width": float(width), "depth": float(depth)}
    values = {key: {_metres(m[1], m[2]) for m in regex.finditer(source)} for key, regex in _THICKNESS.items()}
    values["min_door"] = {_metres(m["value"], m["unit"]) for m in _DOOR.finditer(source)
                          if m["before"] or m["mid"] or m["after"]}
    for key, candidates in values.items():
        if len(candidates) == 1 and min(candidates) > 0:
            result[key] = float(candidates.pop())
    return result


def _surface(match, rectangle):
    if not match:
        return None
    area = _number(match[1])
    if rectangle:
        area = _metres(match[1], (match[2] or match[4]).lower()) * _metres(match[3], match[4].lower())
    if Decimal("0.01") <= area <= 10000 and area == area.quantize(Decimal("0.01")):
        return float(area)
    return None


def _read(source):
    """Return a candidate, plus whether some of the source needs explicit review."""
    item = _BULLET.sub("", source)
    item = _PREFIX.sub("", item).strip()
    folded = _fold(item)
    if (_CONTEXT.search(folded) or _DIRECTIVE.match(folded)
            or re.match(r"^(?:style|architecture|preference|optional|optionnel)\b", folded)
            or (not _AREA.search(item) and not _DIMS.search(item) and re.search(
                r"\b(?:cabinet medical|medical office)\b", folded))):
        return None, True
    areas = list(_AREA.finditer(item))
    rectangles = list(_DIMS.finditer(item))
    measures = sorted(areas + rectangles, key=lambda x: x.start())
    measure = measures[0] if measures else None
    before = item[:measure.start()].strip(_TRIM) if measure else item
    after = item[measure.end():].strip(_TRIM) if measure else ""
    label = _CLEAN.sub("", before).strip(_TRIM) if before else after
    count = 1
    quantity = _COUNT.match(label)
    if quantity:
        digits, word = quantity.groups()
        count = (int(digits) if len(digits) <= 2 else 31) if digits else _COUNTS[word.lower()]
        label = label[quantity.end():].strip()
    label = re.sub(r"^(?:les?|la|des|the)\s+", "", label, flags=_FLAGS)
    pieces = _RELATION.split(label, maxsplit=1)
    label = pieces[0].strip()
    if not label or len(label) > 64 or not re.fullmatch(r"[\w '’/()–-]+", label):
        return None, True
    if any(c.isdigit() for c in label) and not (
            measure and not quantity and _INDEXED.fullmatch(label)
            and item[:measure.start()].rstrip().endswith(":")):
        return None, True
    if _DIRECTIVE.match(_fold(label)):
        return None, True
    # Classify a compound space by its head. The sleeping area belongs to
    # the living room; it must not turn the room into a separate bedroom.
    head = label.split()[0]
    correction = _SPELLING.get(_fold(head))
    if correction:
        label = (correction.capitalize() if head[0].isupper() else correction) + label[len(head):]
    group = _MODEL.predict(_WITH.split(label, maxsplit=1)[0])
    if not group:
        return None, True
    area = _surface(measure, measure in rectangles)
    # Never split an aggregate area or bind a limit to a precise design value.
    per_room = _EACH.search(folded) or re.search(r"\s(?:de|of)\s*$", before, _FLAGS)
    if len(measures) != 1 or _QUALIFIER.search(folded) or (count > 1 and not per_room):
        area = None
    extra = bool(before and after and _EACH.sub("", _fold(after)).strip(_TRIM))
    review = (bool(correction) or extra or len(pieces) > 1 or area is None
              or bool(_DIRECTION.search(folded) or _INLINE.search(folded)))
    return dict(name=label, count=count, group=group, area=area), review


def _candidates(line, declared):
    """Keep a single area with its compound label, not a second room.

    'Salon 20 m² avec terrasse 8 m²' and 'Maison avec une chambre 12 m²' still
    introduce distinct candidates, as do lists joined by punctuation.
    """
    for part in _BREAK.split(line):
        start = cursor = 0
        last_measure = max((m.start() for pattern in (_DIMS, _AREA) for m in pattern.finditer(part)), default=-1)
        for match in _WITH.finditer(part):
            head = part[cursor:match.start()]
            cursor = match.end()
            separate_areas = last_measure >= cursor and (_AREA.search(head) or _DIMS.search(head))
            context = _CONTEXT.search(_fold(head)) or re.search(r"\bstudio\b", head, _FLAGS)
            if context and last_measure < cursor:
                # "House with a patio" followed by an explicit, measured Patio
                # row describes one space. An unmatched mention is still shown.
                mention = re.sub(r"^(?:un |une |a |an )", "", _fold(part[cursor:]).strip())
                # A storey qualifier belongs to the building. Only merge an
                # already measured label, never a second quantity or modifier.
                label = re.sub(r" de plain[- ]pied$", "", mention)
                if mention in declared or label in declared or re.sub(r" central$", "", label) in declared:
                    continue
            if separate_areas or context:
                yield part[start:match.start()].strip()
                start = cursor
        if part[start:].strip():
            yield part[start:].strip()


def _fragments(clean):
    """Separate explicit constraints before splitting lists of spaces and areas."""
    constraints = False
    pending = ""
    declared = set()
    for raw in clean.splitlines():
        if _AREA.search(raw) or _DIMS.search(raw):
            room, _ = _read(_SECTION.sub("", raw.strip()))
            if room and room["area"] is not None:
                declared.add(_fold(room["name"]))
    for line in clean.splitlines():
        # A copied Markdown hard break is not part of the heading or constraint.
        line = line.strip().removesuffix("\\").rstrip()
        heading = _SECTION.match(line)
        bullet = _BULLET.match(line)
        item = _BULLET.sub("", line)
        review, drawing = _REVIEW.match(item), _DRAWING.match(item)
        if pending and (not line or heading or bullet or review or drawing or pending.endswith((".", "!", "?", ";"))):
            yield "constraint", pending
            pending = ""
        if heading:
            constraints = bool(heading["constraints"])
            line = line[heading.end():].strip()
        if not line:
            continue
        if review or drawing:
            constraints = False
            yield "review" if review else "drawing", item
        elif constraints:
            # Wraps inside clauses are common in pasted briefs. Never let an
            # export instruction or a new bullet become part of the clause.
            pending = (pending + " " + _BULLET.sub("", line)).strip()
        elif (re.match(r"^(?:wc separe|separate (?:toilet|wc))\b", _fold(item))
              and not _AREA.search(item) and not _DIMS.search(item)):
            # Keep a dependent clause attached to its subject even without a heading.
            yield "constraint", item
        else:
            for part in _candidates(line, declared):
                if not _AREA.search(part) and not _DIMS.search(part) and _INLINE.search(_fold(part)):
                    yield "constraint", _BULLET.sub("", part)
                else:
                    yield "candidate", part
    if pending:
        yield "constraint", pending


def analyse(text: str, lang: str = "fr") -> dict:
    """Produce reviewable suggestions. Maximum 4,000 characters, 30 units including repeats."""
    fr = lang != "en"
    result = {"rooms": [], "notes": [], "instructions": [], "constraints": []}
    if not isinstance(text, str) or len(text) > 4000:
        result["notes"].append("Programme limité à 4 000 caractères." if fr else "Brief limited to 4,000 characters.")
        return result
    # Keep source spelling for labels. Strip non-printable controls before rendering.
    clean = "".join(c if c.isprintable() or c in "\n\r" else " " for c in text)
    clean = re.sub(r"[ \t]+", " ", clean)
    dimensions = envelope(clean)
    if dimensions:
        result["envelope"] = dimensions
    total = 0
    for kind, source in _fragments(clean):
        if kind == "constraint":
            if source not in result["constraints"]:
                result["constraints"].append(source)
                result["notes"].append(source)
            continue
        if kind == "drawing":
            result["instructions"].append(source)
            continue
        if kind == "review":
            result["notes"].append(source)
            continue
        room, review = _read(source)
        if room and (room["count"] < 1 or total + room["count"] > 30):
            result["notes"].append(("Quantité hors limite (1 à 30 pièces cumulées) — " if fr else
                                    "Quantity outside range (1–30 rooms in total) — ") + source)
            continue
        if room:
            result["rooms"].append(room)
            total += room["count"]
            result["instructions"].append(source)
        elif _DIRECTIVE.match(_fold(source)):
            result["instructions"].append(source)
        if review:
            result["notes"].append(source)
    return result
