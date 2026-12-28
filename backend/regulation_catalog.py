"""Reviewed bibliographic records, plus non-binding hints from one PDF slice.

File identity is independent from text recognition. No thresholds here are
applied to a project. A bulletin page can include several unrelated instruments.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

import regulation_reader
from regulation_clauses import directory_header, directory_line, prescriptions

REVISION = "2026-12-28-P17"
_ROWS = json.loads(Path(__file__).with_name("regulations_ma.json").read_text("utf8"))
IDS = frozenset(d["id"] for d in _ROWS)
_DIGESTS = {r["sha256"]: r["id"] for r in reversed(_ROWS) if r.get("sha256")}


def items():
    return [r.copy() for r in _ROWS]


def identified(data):
    return _DIGESTS.get(sha256(data).hexdigest())


# Keep offsets in the original Unicode text, including Arabic page order.
# A detected value is a review suggestion, never an implicit legal limit.
_MARKERS = re.compile(
    r"(?P<article>\b(?:art(?:icle)?\.?|chapitre|section|titre)\s{0,6}(?:premier|unique|[0-9]{1,4}(?:er|[.-]\d{1,3})?|[ivx]{1,6})\b|"
    r"(?:المادة|الفصل|الباب)\s{0,6}(?:\d{1,4}|الأول[ى]?|الثاني[ة]?))"
    r"|(?P<reference>\b(?:loi(?: organique)?|décret|dahir|arr[eê]té|قانون|مرسوم|ظهير|قرار)"
    r"\s{0,6}(?:(?:n[º°o?]?|رقم)\s{0,5})?\d{1,4}(?:[-.]\d{1,4}){1,3}\b)"
    r"|(?P<dimension>(?<![\w.])\d{1,4}(?:[.,٫]\d{1,3})?[ \u00a0]{0,3}(?:m²|m2|mètres?|m|cm|mm|%|٪|متر|أمتار|سم|م²|م)(?!\w))"
    r"|(?P<topic>\b(?:[ée]paisseur|dégagements?|ventilation|accessibilité|hauteurs?|reculs?|alignement|"
    r"thermique|énergétique|parasismique|incendie|mitoyenneté|éclairage|emprise|retraits?|saillies?|prospects?|الارتفاع|البناء|البنايات|التعمير|الولوجيات|التراجع|البروز|المساحة)\b)",
    re.I)
_NAMES = {"article":"Article / section", "reference":"Référence", "dimension":"Mesure", "topic":"Thème"}


def signals(text):
    # Sample each category so a table of numeric values cannot bury articles.
    groups = {k: [] for k in _NAMES}
    seen = set()
    for m in _MARKERS.finditer(text):
        label = m.group().strip()
        if len(groups[m.lastgroup]) >= 6 or label.casefold() in seen:
            continue
        seen.add(label.casefold())
        groups[m.lastgroup].append(dict(kind=m.lastgroup, reference=label,
            excerpt=text[max(0,m.start()-65):m.end()+92].strip(), offset=m.start(), line=1+text.count("\n",0,m.start()), verified=False))
    return sorted((x for group in groups.values() for x in group),key=lambda x:x['offset'])


# These rows are reading aids, never a reconstruction of a grid with merged
# cells. Retain the literal line and offsets even if OCR lost the separators.
_COLUMNS = re.compile(r"[ \u00a0]{2,}|\t+|[|│؛;]")
_FIELD = re.compile(
    r"\b(?:zone|lot|secteur|hauteurs?|reculs?|retraits?|saillies?|emprise|cour|"
    r"C[. ]?E[. ]?S|C[. ]?O[. ]?S|R\s*\+\s*\d|المنطقة|القطعة|الارتفاع|التراجع|البروز|المساحة)\b",
    re.I)
_NUMBER = re.compile(r"(?<![\w./-])\d+(?:[.,٫]\d+)?(?![\w/.-])")
_ARTICLE = re.compile(r"^(?:art(?:icle)?\.?\s|المادة\s|الفصل\s)", re.I)


def row_hints(text):
    """Recover likely row boundaries within one page, including bilingual scans."""
    rows = []
    directory = directory_header(text)
    heading = None
    offset = 0
    for n, raw in enumerate(text.splitlines(keepends=True), 1):
        line = raw.strip()
        start = offset + len(raw) - len(raw.lstrip())
        offset += len(raw)
        if not line:
            continue
        section = _MARKERS.match(line)
        if section and section.lastgroup == 'article':
            heading = section[0] if _ARTICLE.match(section[0]) else None
        if len(line) > 360:
            continue
        if directory is not None and start > directory and directory_line(line):
            rows.append(dict(kind="directory", line=n, offset=start, excerpt=line, cells=[line],
                             nearby_article=None, verified=False, ambiguous=True))
            if len(rows) == 60:
                break
            continue
        cells = [x.strip() for x in _COLUMNS.split(line) if x.strip()]
        numeric = _NUMBER.findall(line)
        # Unseparated values are left as a single column, not paired with
        # headers guessed from neighbouring lines or previous pages.
        table = len(cells) >= 2 and bool(numeric) and (
            len(cells) >= 3 or bool(_FIELD.search(line)) or len(numeric) >= 2)
        if not table and not (_FIELD.search(line) and any(
                m.lastgroup == "dimension" for m in _MARKERS.finditer(line))):
            continue
        rows.append(dict(kind="row" if table else "clause", line=n, offset=start,
                         excerpt=line, cells=cells if table else [line],
                         nearby_article=heading, verified=False))
        if len(rows) >= (60 if directory is not None else 40):
            break
    return rows


def inspect_pdf(data, start=1, count=3, ocr_lang="fra+ara"):
    result = regulation_reader.read(data, start, count, ocr_lang)
    for p in result["pages"]:
        p["signals"] = signals(p["text"])
        p["rows"] = row_hints(p["text"])
        p["prescriptions"] = prescriptions(p["text"], p["page"], p["source"])
    digest = sha256(data).hexdigest()
    key = _DIGESTS.get(digest)
    return dict(result, matches=[r for r in items() if r["id"] == key],
                revision=REVISION, fingerprint=digest)


def progressive(data, start=1, count=3, ocr_lang="fra+ara"):
    """Yield bounded results in order, keeping every unreadable page visible.

    Stops at EOF. The interactive reader follows this same cursor via one
    authenticated request at a time so users can stop between scans.
    """
    if type(start) is not int or not 1 <= start <= regulation_reader.MAX_PAGES:
        raise ValueError("Page de départ invalide.")
    if type(count) is not int or not 1 <= count <= 12:
        raise ValueError("Choisissez entre une et douze pages.")
    cursor = start
    stop = start + count
    while cursor < stop:
        n = min(3, stop-cursor)
        batch = inspect_pdf(data, cursor, n, ocr_lang)
        numbers = [p["page"] for p in batch["pages"]]
        following = cursor + len(numbers)
        expected = following if following <= batch["total"] else None
        if (not 1 <= len(numbers) <= n or numbers != list(range(cursor, following))
                or numbers[-1] > batch["total"] or batch["next"] != expected):
            raise ValueError("Ordre de lecture incohérent. Reprendre à la dernière page confirmée.")
        yield batch
        if expected is None:
            return
        cursor = following


def document_slices(data, start=1, end=None, ocr_lang="fra+ara", *, fingerprint=None):
    """Stream a long document with bounded memory and an explicit resume token.

    The caller stops at any yield. To resume, pass the last batch's next and
    fingerprint. No uploaded bytes or page contents are kept between calls.
    """
    limit = regulation_reader.MAX_PAGES
    if end is None:
        end = limit
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= limit:
        raise ValueError("Plage de pages invalide.")
    if not isinstance(data, bytes) or len(data) > regulation_reader.PDF_LIMIT:
        raise ValueError("Vérifiez le document PDF.")
    digest = sha256(data).hexdigest()
    if fingerprint is not None and digest != fingerprint:
        raise ValueError("Le document a changé. Reprenez depuis la première page.")
    total = None
    while start <= end:
        for batch in progressive(data, start, min(12, end-start+1), ocr_lang):
            if digest != batch["fingerprint"] or (total is not None and total != batch["total"]):
                raise ValueError("Le document a changé pendant la lecture.")
            total = batch["total"]
            yield batch
            start = batch["next"]
            if start is None:
                return
