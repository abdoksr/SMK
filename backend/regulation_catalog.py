"""Reviewed bibliographic records, plus non-binding hints from one PDF slice.

File identity is independent from text recognition. No thresholds here are
applied to a project. A bulletin page can include several unrelated instruments.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

import regulation_reader

REVISION = "2026-12-28"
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
    r"|(?P<dimension>(?<![\w.])\d{1,4}(?:[.,]\d{1,3})?\s{0,3}(?:m²|m2|mètres?|m|cm|mm|%|متر|أمتار|سم|م)(?!\w))"
    r"|(?P<topic>\b(?:[ée]paisseur|dégagements?|ventilation|accessibilité|hauteurs?|reculs?|alignement|"
    r"thermique|énergétique|parasismique|incendie|mitoyenneté|éclairage|الارتفاع|البناء|البنايات|التعمير|الولوجيات)\b)",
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
            excerpt=text[max(0,m.start()-65):m.end()+92].strip(), offset=m.start(), verified=False))
    return sorted((x for group in groups.values() for x in group),key=lambda x:x['offset'])


def inspect_pdf(data, start=1, count=3, ocr_lang="fra+ara"):
    result = regulation_reader.read(data, start, count, ocr_lang)
    for p in result["pages"]:
        p["signals"] = signals(p["text"])
    key = identified(data)
    return dict(result, matches=[r for r in items() if r["id"] == key], revision=REVISION)
