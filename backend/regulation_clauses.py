"""Page-local clues for the architect. No conversion to project constraints.

Offsets address the exact Unicode string returned by the reader. Field names
describe topics, not the direction, scope or applicability of a limit.
"""
from collections import defaultdict
import re

MAX_HINTS = 40
_ARTICLE = re.compile(
    r"^(?:art(?:icle)?\.?[ \t]{0,5}(?:premier|unique|[IVXL]+|\d{1,4}(?:er|[.-]\d{1,4})?)|"
    r"(?:المادة|الفصل)\s{0,5}(?:\d{1,4}|الأول[ى]?|الثاني[ة]?))\b", re.I)
_SECTION = re.compile(r"^(?:chapitre|section|titre|annexe|décret|dahir|الباب|ملحق|القسم|مرسوم)\b", re.I)
_FIELDS = re.compile(
    r"\b(?:(?P<height>hauteurs?|(?:و?ال)?(?:ارتفاع|علو))|"
    r"(?P<setback>reculs?|retraits?|(?:و?ال)?(?:تراجع|ارتداد))|"
    r"(?P<street>emprise (?:de la )?(?:voie|rue)|largeur (?:de la )?(?:voie|rue)|عرض الطريق)|"
    r"(?P<coverage>emprise(?: au sol)?|C[. ]?E[. ]?S|نسبة التغطية)|"
    r"(?P<cos>C[. ]?O[. ]?S|معامل (?:شغل|استغلال) الأرض)|"
    r"(?P<court>(?<!au )cours?|patios?|(?:و?ال)?(?:فناء|باحة|ساحة))|"
    r"(?P<projection>saillies?|(?:و?ال)?بروز)|"
    r"(?P<area>superficies?|surfaces?|(?:و?ال)?مساحة))\b", re.I)
_NUM = r"\d{1,5}(?:[.,٫]\d{1,3})?"
_UNIT = r"(?:m²|m2|mètres?(?: carrés?)?|cm|mm|m|%|٪|متر(?:ا| مربع(?:ا)?)?|أمتار|امتار|سم|م²|م2|م)"
_MEASURE = re.compile(
    rf"(?<![\w./٫,-])(?P<value>{_NUM}(?:\s{{0,3}}(?:[×x*]|à|[-–]|إلى)\s{{0,3}}{_NUM})?)"
    rf"\s{{0,4}}(?P<unit>{_UNIT})(?!\w)", re.I)
_HEAD_UNIT = re.compile(rf"(?<!\w){_UNIT}(?!\w)", re.I)
_BARE = re.compile(rf"(?:(?:[≤≥<>:=]|min\.?|max\.?)\s*)?({_NUM})", re.I)
_LEVEL = re.compile(r"\bR[ \t]{0,3}\+[ \t]{0,3}\d{1,2}\b", re.I)
_COS = re.compile(rf"\bC[. ]?O[. ]?S\.?\s{{0,3}}(?:[=:≤≥]\s{{0,3}})?({_NUM})(?![\w,./-])",re.I)
_INLINE = re.compile(r"(?<=[.])\s+|\s+(?:et|و|،)\s+|[،,]\s+")
_SPLIT = re.compile(r"[|│;؛\t]")
_GAP = re.compile(r"[ \u00a0]{2,}")
_ZONE = re.compile(r"\b(?:zone|lot|secteur|منطقة|المنطقة|القطعة|قطاع|القطاع)\b", re.I)
_CONDITIONAL = re.compile(
    r"\b(?:sauf|exceptions?|excepté[es]*|hors|selon|pour|si|lorsque|dérogation|compris|entre|ou|"
    r"باستثناء|إلا|حسب|إذا|أو|بين)\b", re.I)
_RANGE = re.compile(rf"(?<!\w){_NUM}\s{{0,3}}(?:à|[-–]|إلى)\s{{0,3}}\d", re.I)
_MARKS = re.compile("[\u0640\u064b-\u065f\u200e\u200f]")
_ADMIN_HEADER = re.compile(r"(?:préfecture|province).{0,60}commune|(?:عمالة|إقليم).{0,60}جماعة", re.I)
_ADMIN_LINE = re.compile(r"\b(?:(?:préfecture|province) d[e'’]|عمالة |إقليم )", re.I)


def directory_header(text):
    """Identify a directory block by a heading AND repeated local authorities."""
    heading = _ADMIN_HEADER.search(text)
    if not heading or sum(bool(_ADMIN_LINE.search(s)) for s in text.splitlines()) < 2:
        return None
    return heading.start()


def directory_line(line):
    return bool(_ADMIN_LINE.search(line))


def _cells(line):
    # Preserve interior blanks. Never realign a row after a missing cell.
    separator = _SPLIT if _SPLIT.search(line) else _GAP
    return [s.strip() for s in separator.split(line.strip("|│"))]


def _topics(s):
    return list(dict.fromkeys(m.lastgroup for m in _FIELDS.finditer(_MARKS.sub("", s))))


def prescriptions(text, page=None, source="text"):
    """Find literal FR/AR quantitative clues, with explicit uncertainty.

    Keep an unresolved row as one excerpt when labels cannot be associated
    reliably. Never guess a missing unit or stitch different pages together.
    """
    hints = []
    article = header = previous = None
    offset = 0
    for line_no, raw in enumerate(text.splitlines(keepends=True), 1):
        line = raw.strip()
        start = offset + len(raw) - len(raw.lstrip())
        offset += len(raw)
        if _SECTION.match(line):
            article = None
            header = previous = None
        match = _ARTICLE.match(line)
        if match:
            article = match[0]
            previous = header = None
        if not line or len(line) > 360:
            header = previous = None
            continue

        def add(field, value="", unit="", flags=(), *, context=None, column=None):
            if len(hints) >= MAX_HINTS:
                return
            flags = set(flags)
            if not article:
                flags.add("NO_ARTICLE")
            if source == "ocr":
                flags.add("OCR")
            if _CONDITIONAL.search(line) or _RANGE.search(line):
                flags.add("CONDITIONAL")
            index, pos = context or (line_no, start)
            hints.append(dict(field=field, value=value, unit=unit, line=index,
                              page=page, source=source, offset=pos, excerpt=text[pos:start+len(line)],
                              nearby_article=article, warnings=sorted(flags), column=column,
                              header=header[0] if column and header else None,
                              header_line=header[1] if column and header else None,
                              verified=False))

        fields = _topics(line)
        cells = _cells(line)
        measures = list(_MEASURE.finditer(line))
        if len(cells) >= 2 and fields and not measures and (_ZONE.search(line) or len(fields) >= 2):
            header = (line, line_no, cells)
            previous = None
            continue
        if header and not fields and any(re.search(r"\d", c) for c in cells) and (len(cells) >= 2 or measures):
            labels = header[2]
            if (len(cells) != len(labels) or any(not c for c in cells+labels)
                    or bool(_SPLIT.search(header[0])) != bool(_SPLIT.search(line))):
                add("table", flags=["UNALIGNED"], column=None)
                hints[-1].update(header=header[0], header_line=header[1])
            else:
                for i, (label, cell) in enumerate(zip(labels, cells), 1):
                    topics = _topics(label)
                    if not topics:
                        continue
                    match, bare = _MEASURE.fullmatch(cell), _BARE.fullmatch(cell)
                    units = _HEAD_UNIT.findall(label)
                    if len(topics) != 1 or not (match or bare):
                        add("table", flags=["UNALIGNED"], column=i)
                    elif match:
                        flags = ["TABLE"]
                        if units and match["unit"].casefold() != units[0].casefold():
                            flags.append("UNIT_CONFLICT")
                        add(topics[0], match["value"], match["unit"], flags, column=i)
                    else:
                        unit = units[0] if len(units)==1 else ""
                        add(topics[0], bare[1], unit,
                            ["TABLE","HEADER_UNIT" if unit else "NO_UNIT"], column=i)
            if len(hints) >= MAX_HINTS:
                break
            continue
        header = None
        if fields and measures:
            # Split only when each part carries its own label and unit.
            fragments = _INLINE.split(line) if len(cells)==1 and len(measures)>1 else []
            if fragments and all(_topics(c) and _MEASURE.search(c) for c in fragments):
                cells = fragments
            parts = [(_topics(c), list(_MEASURE.finditer(c))) for c in cells]
            unresolved = False
            for labels,vals in parts:
                if len(labels)==1 and len(vals)==1:
                    add(labels[0],vals[0]["value"],vals[0]["unit"])
                elif vals:
                    unresolved = True
            if unresolved:
                add(fields[0] if len(fields)==1 and len(parts)==1 else "table", flags=["UNALIGNED"])
        elif previous and measures and not fields and len(cells)==1 and len(measures)==1 and previous[2]!="table":
            idx, pos, topic = previous
            if measures[0].start() <= 45 and not re.search(r"[.!?؟]",line[:measures[0].start()]):
                add(topic,measures[0]["value"],measures[0]["unit"],["WRAPPED"],context=(idx,pos))
        elif previous and not fields and measures:
            add("table", flags=["UNALIGNED"],context=previous[:2])
        for level in _LEVEL.finditer(line):
            add("levels",level[0])
        ratio = _COS.search(line) if not measures else None
        if ratio:
            add("cos",ratio[1])
        previous = None
        if fields and not measures and not ratio and len(cells)==1 and not line.endswith((".", "!", "?", "؟")):
            previous = (line_no,start,fields[0] if len(fields)==1 else "table")
        if len(hints) >= MAX_HINTS:
            break

    # Different values under one marker may refer to different zones.
    # Flag both, without choosing a controlling value or declaring a conflict.
    seen = defaultdict(set)
    for h in hints:
        if h["value"]:
            seen[h["nearby_article"],h["field"]].add((h["value"],h["unit"]))
    for h in hints:
        if len(seen[h["nearby_article"],h["field"]]) > 1:
            h["warnings"].append("MULTIPLE")
        h["ambiguous"] = bool(h["warnings"])
    return hints
