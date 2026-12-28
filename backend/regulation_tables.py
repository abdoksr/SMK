"""Conservative reading of explicit zone grids, never a source of legal defaults.

The caller checks the document, page source, article and plot. We recognise only
a single rectangular table whose separators survived extraction. A column never
borrows its meaning from a neighbouring line or a different page.
"""

from decimal import Decimal
import re
from unicodedata import normalize

from guide_rules import norm
from regulation_clauses import MAX_HINTS, heading
from regulation_reader import MAX_CHARS


# Scan the whole page, including remote footnotes. Unrelated cautions may
# require a manual reading. Missing an exception would be more consequential.
_CONDITION = re.compile(
    r"\b(?:sauf|hors|hormis|excepte[es]*|exceptions?|exceptionnel\w*|derog\w*|"
    r"si|lorsqu[e]?|quand|suivant|toutefois|neanmoins|autrement|"
    r"conditions?|sous reserve|en cas|dans le cas|a moins|"
    r"nonobstant|mais|en revanche|selon|ou|notamment|"
    r"ne s.appliqu\w*|inapplicables?|interdit\w*|non applicable\w*|"
    r"abrog\w*|remplace\w*|annule\w*|suspendu\w*|caduc\w*|caduque\w*|perime\w*|"
    r"ancien(?:ne)?s? dispositions?|texte anterieur|projet de reglement|"
    r"ملغ[ياةى]+|ينسخ|نسخ|يلغي|تعوض|تلغى|يستبدل|مشروع نظام|"
    r"[وف]?(?:الا|باستثناء|استثناء\w*|يستثنى|عدا|بشرط|شريطة|اذا|حالما|لكن|لكنها|او|فيما عدا|ما عدا|دون|شروط|متى|"
    r"عندما|حسب|ما لم|في حالة|في حال|غير ان|بالنسبة|مع مراعاة|"
    r"شرط|[لب]شروط|لا|يمنع|ليس|انما|فقط))\b"
)
_REFERENCE = re.compile(
    r"\b(?:voir|voyez|cf|renvoi\w*|se reporter|annexes?|suite|au verso|"
    r"conformement|en application|en vertu|au sens|ci[- ](?:dessous|dessus|apres)|"
    r"articles suivants|precite\w*|pour memoire|tableau suivant|"
    r"[وف]?(?:انظر|راجع|وفقا|بموجب|طبقا|طبق|المشار|المذكور|احالة|"
    r"اعلاه|ادناه|الملحق|ملحق|المرفق|ملاحظة|الهامش|يراجع|تنبيه))\b"
    r"|(?<!^)\b(?:art(?:icle)?[.]?s?|[بل]?المادة|[بل]?الفصل) +(?:\d|premier|[ivx]+\b|الاول)"
    r"|(?:\(\d{1,3}\)|\[\d{1,3}\])"
)
_FOOTNOTE = re.compile(r"[*†‡⁎⁕¹³⁰⁴-⁹]|(?<![mم])²", re.I)
_UNSAFE = re.compile(r"[\u202a-\u202e\u2066-\u2069\u200b\u00ad\ufffd]")


# A metadata label preceding the first article is not a footnote. Limit this
# exception to short identifiers or a named information note. The rest of the
# page, including metadata, is always checked for cross-references and caveats.
_NOTE = re.compile(r"\bnotes?\b")
_NOTE_ID = re.compile(
    r"(?:reference (?:de la )?)?note(?: de renseignements?)? *: *(?:"
    r"(?:simulation|exemple|modele) de note(?: de renseignements?)?|"
    r"(?:n[°o] *)?[a-z]{0,10}[- /]?\d[\da-z./-]{0,24})"
    r"|note de renseignements?"
)
_TEACHING = re.compile(
    r"^(?:\d{1,3}[.)-]? +)?(?:mode d'emploi|instructions|essais?|tests?|exemple|exercice|illustration)\b"
)
_EXPLANATION = re.compile(
    r"\bpour (?:comparer|tester|illustrer|simuler|afficher|saisir|ouvrir|"
    r"(?:cet|un) (?:exemple|essai)|ce test)\b"
    r"|^resultats? attendus? pour [^:.;]{0,90}\b(?:exemple|essai|test)\b"
    r"|^(?:document|exercice|illustration) (?:fictif|synthetique|pedagogique) destine [^:.;]{1,60} uniquement\b"
)
_SCOPE = re.compile(r"\b(?:pour|uniquement)\b")
_PRESCRIPTION = re.compile(
    r"\b(?:lot[s]?|parcelles?|zones?|applicabl\w*|doit|doivent|obligatoire[s]?|devra|devront|impose\w*)\b"
    r"|\d *(?:m\b|m2\b|%)"
)


def page_cautions(text: str) -> list[str]:
    """French, presentation-ready reasons to withhold *all* links on a page."""
    raw = normalize("NFKC", text.replace("\u0640", ""))
    cleaned = re.sub("[\u200e\u200f]", "", raw)
    lines = [norm(line) for line in cleaned.splitlines()]
    reasons = []
    before = teaching = True
    scoped = referenced = False
    for line in lines:
        if heading(line):
            before = teaching = False
        elif _TEACHING.match(line):
            teaching = True
        if _NOTE.search(line) and not (before and _NOTE_ID.fullmatch(line)):
            referenced = True
        # Only weak cues in explanatory prose are contextual. An exception
        # elsewhere, even in an instructional section, always takes priority.
        if _SCOPE.search(line):
            if teaching and not _PRESCRIPTION.search(line):
                line = _EXPLANATION.sub("", line)
            if _SCOPE.search(line):
                scoped = True
    if scoped or _CONDITION.search(" ".join(lines)):
        reasons.append("Condition ou exception sur la page. Relire son champ d’application.")
    if referenced or _FOOTNOTE.search(text) or any(_REFERENCE.search(line) for line in lines):
        reasons.append("Renvoi ou note sur la page. Vérifier la disposition à laquelle le texte renvoie.")
    if _UNSAFE.search(text) or re.search(r"[a-zA-ZÀ-ÿ]-[ \t]*[\r\n]", text):
        reasons.append("Caractères ambigus sur la page. Vérifier la lecture sur le document original.")
    return reasons


# All supported titles explicitly state the measured quantity AND the sense
# of the inequality. Units must be present on the same header line.
_MAX = r"(?:maximal[e]?|maximum|max\.?)"
_MIN = r"(?:minimal[e]?|minimum|min\.?)"
_COURT = r"de (?:la )?cour"
_TITLES = {
    "height": ("m", re.compile(
        rf"hauteur {_MAX} totale|hauteur (?:totale )?{_MAX}|(?:الارتفاع|العلو) الاقصى|الحد الاقصى للارتفاع")),
    "coverage": ("%", re.compile(
        rf"emprise {_MAX} au sol|(?:emprise(?: au sol)?|ces) {_MAX}|نسبة التغطية القصوى|النسبة القصوى للتغطية")),
    "court_area": ("m²", re.compile(
        rf"(?:surface|superficie) (?:{_MIN} {_COURT}|{_COURT} {_MIN})|مساحة الفناء الدنيا|المساحة الدنيا للفناء")),
    "court_span": ("m", re.compile(
        rf"petit cote (?:{_MIN} {_COURT}|{_COURT} {_MIN})|الحد الادنى لاصغر بعد للفناء")),
}
_UNITS = {
    "m": "m", "metre": "m", "metres": "m", "م": "m", "متر": "m", "امتار": "m",
    "m2": "m²", "metres carres": "m²", "م2": "m²", "م٢": "m²", "متر مربع": "m²",
    "%": "%", "٪": "%",
}
_ZONE = re.compile(r"[A-Za-z\u0621-\u064a][A-Za-z0-9\u0621-\u064a٠-٩]*(?:-[A-Za-z0-9\u0621-\u064a٠-٩]+)?")
_SEPARATOR = re.compile(r"[|│;؛\t]")
_NUMBER = re.compile(r"([0-9٠-٩]{1,5}(?:[,٫][0-9٠-٩]{1,3}|[.][0-9٠-٩]{1,2})?) *(.*)")


def _column(title):
    if norm(title) in {"zone", "المنطقة", "منطقة"}:
        return "zone"
    # "ces" in ordinary French is not a coverage coefficient.
    if re.match(r"ces\b", title, re.I) and not title.startswith("CES"):
        return None
    name = norm(title)
    for target, (unit, pattern) in _TITLES.items():
        match = pattern.match(name)
        if not match or not name[match.end():].startswith((" ", "(")):
            continue
        suffix = name[match.end():].strip()
        if suffix.startswith("(") and suffix.endswith(")"):
            suffix = suffix[1:-1].strip()
        if _UNITS.get(suffix) == unit:
            return target
    return None


def _value(cell, unit):
    m = _NUMBER.fullmatch(cell)
    if not m or (m[2] and _UNITS.get(norm(m[2])) != unit):
        return None
    # Reject grouped or mixed digits, and extra digits accidentally mistaken
    # for a unit. Decimal preserves accuracy at the comparison boundary.
    if re.search("[0-9]", m[1]) and re.search("[٠-٩]", m[1]):
        return None
    amount = Decimal(m[1].replace(",", ".").replace("٫", "."))
    if not 0 < amount <= (100 if unit == "%" else 99999):
        return None
    return format(amount.normalize(), "f")


def _cells(raw, sep, framed):
    # Keep empty first/last cells, including tabs. Only a consistent, explicit
    # pair of border pipes is considered decoration.
    line = raw.strip(" \u00a0")
    if framed:
        if not line.startswith(sep) or not line.endswith(sep):
            return []
        line = line[1:-1]
    return [cell.strip() for cell in line.split(sep)]


def parse_tables(text: str, *, source: str = "text") -> list[dict]:
    """Return one record per explicit cell or none for a malformed grid.

    No guessing based on spaces, visual right-to-left order or partial rows.
    A warning preserves the excerpt but prohibits a link to the plan.
    """
    if source != "text" or len(text) > MAX_CHARS:
        return []
    lines = text.splitlines()
    indices = [i for i, line in enumerate(lines) if _SEPARATOR.search(line)]
    if len(indices) < 2 or indices[-1] - indices[0] + 1 != len(indices):
        return []
    # A last row with lost separators could be mistaken for a footnote.
    # Keep a folio number on its own separate from a zone followed by figures.
    if any(re.match(r"^[^\s]{1,24} +[0-9٠-٩]", line.strip())
           and not re.match(r"^(?:page|article|المادة|صفحة) ", line.strip(), re.I)
           for line in lines[indices[-1] + 1:]):
        return []
    header_no = indices[0]
    header = lines[header_no]
    sep = _SEPARATOR.search(header)[0]
    framed = sep in "|│" and header.strip().startswith(sep) and header.strip().endswith(sep)
    if any(len(lines[i]) > 360 or set(_SEPARATOR.findall(lines[i])) != {sep} for i in indices):
        return []
    columns = [_column(cell) for cell in _cells(header, sep, framed)]
    if (len(columns) < 2 or None in columns or "zone" not in columns or
            len(columns) != len(set(columns)) or (len(columns) - 1) * (len(indices) - 1) > MAX_HINTS):
        return []
    warnings = page_cautions(text)
    seen = set()
    readings = []
    for index in indices[1:]:
        raw = lines[index]
        cells = _cells(raw, sep, framed)
        if len(cells) != len(columns):
            return []
        zone = cells[columns.index("zone")]
        if len(zone) > 24 or not _ZONE.fullmatch(zone) or norm(zone) in seen:
            return []
        seen.add(norm(zone))
        for col, (target, cell) in enumerate(zip(columns, cells), 1):
            if target == "zone":
                continue
            unit = _TITLES[target][0]
            value = _value(cell, unit)
            if value is None:
                return []
            readings.append(dict(
                line=index + 1, header_line=header_no + 1, excerpt=raw, header=header,
                column=col, zone=zone, target=target, value=value, unit=unit, warnings=warnings.copy(),
            ))
    return readings
