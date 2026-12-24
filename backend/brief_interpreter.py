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
_BREAK = re.compile(r"[;!?\n\r•]+|(?<!\d)[,.]|[,.](?!\d)|\s+(?:avec|with|et|and|[+&])\s+", _FLAGS)
_BULLET = re.compile(r"^(?:[-–—*•]\s+|\d{1,2}[.)]\s+)")
_SECTION = re.compile(
    r"^(?:(?P<constraints>contraintes?|constraints?|requirements?)|"
    r"(?:program(?:me)?|pièces|rooms?|room schedule|surfaces?)(?:\s*\([^)]*\))?)"
    r"\s*(?::\s*|$)", _FLAGS)
_REVIEW = re.compile(r"^(?:avant de|before|attends? (?:ma|la)|wait for)\b", _FLAGS)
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
                       r"proche|adoss[ée]e?s?|face [àa]|vers|[àa] c[oô]t[ée]|sur le|"
                       r"facing|overlooking|near|next to|adjacent to|opening onto)\b", _FLAGS)
_DIRECTION = re.compile(r"\b(?:nord|sud|ouest|est|north|south|east|west|pmr|accessible)\b")


def _number(value):
    return Decimal(value.replace(",", "."))


def _surface(match, rectangle):
    if not match:
        return None
    area = _number(match[1])
    if rectangle:
        metres = {"m": 1, "cm": 100, "mm": 1000}
        area /= metres[(match[2] or match[4]).lower()]
        area *= _number(match[3]) / metres[match[4].lower()]
    if Decimal("0.01") <= area <= 10000 and area == area.quantize(Decimal("0.01")):
        return float(area)
    return None


def _read(source):
    """Return a candidate, plus whether some of the source needs explicit review."""
    item = _BULLET.sub("", source)
    item = _PREFIX.sub("", item).strip()
    folded = _fold(item)
    if _CONTEXT.search(folded) or _DIRECTIVE.match(folded):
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
    group = _MODEL.predict(label)
    if not group:
        return None, True
    area = _surface(measure, measure in rectangles)
    # Never split an aggregate area or bind a limit to a precise design value.
    per_room = _EACH.search(folded) or re.search(r"\s(?:de|of)\s*$", before, _FLAGS)
    if len(measures) != 1 or _QUALIFIER.search(folded) or (count > 1 and not per_room):
        area = None
    extra = bool(before and after and _EACH.sub("", _fold(after)).strip(_TRIM))
    review = extra or len(pieces) > 1 or area is None or bool(_DIRECTION.search(folded))
    return dict(name=label, count=count, group=group, area=area), review


def _fragments(clean):
    """Separate explicit constraints before splitting lists of spaces and areas."""
    constraints = False
    for line in clean.splitlines():
        # A copied Markdown hard break is not part of the heading or constraint.
        line = line.strip().removesuffix("\\").rstrip()
        heading = _SECTION.match(line)
        if heading:
            constraints = bool(heading["constraints"])
            line = line[heading.end():].strip()
        if not line:
            continue
        if _REVIEW.match(line):
            constraints = False
            yield "review", line
        elif constraints:
            # Keep commas, coordination and negation attached to the right room.
            yield "constraint", _BULLET.sub("", line)
        else:
            for part in _BREAK.split(line):
                if part.strip():
                    yield "candidate", part.strip()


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
    total = 0
    for kind, source in _fragments(clean):
        if kind == "constraint":
            if source not in result["constraints"]:
                result["constraints"].append(source)
                result["notes"].append(source)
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
