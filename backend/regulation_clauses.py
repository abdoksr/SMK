"""Page-local clues for the architect. No conversion to project constraints.

Offsets address the exact Unicode string returned by the reader. Field names
describe topics. Qualifiers are literal, not findings on legal applicability.
"""
from collections import defaultdict
import re

MAX_HINTS = 40
# Anchor to the line. Quoted additions in Arabic bulletins often have a
# guillemet before the heading. Keep the literal numbering order and digits.
_ARTICLE_NUMBER = (
    r"(?:premier|unique|[IVXL]{1,8}|الأول[ى]?|الثاني[ة]?|الثالث[ة]?|الرابع[ة]?|الخامس[ة]?|"
    r"\d{1,4}(?:er|[ \t]{0,2}[.-][ \t]{0,2}\d{1,4})?)\b"
)
ARTICLE = (r"(?:art(?:icle)?[.,]?|المادة|الفصل)[ \t]{0,5}"+_ARTICLE_NUMBER
           +r"(?:\s+(?:bis|ter|المكرر)\b)?")
_ARTICLE = re.compile(r'^([«“"\u200e\u200f ]{0,5})('+ARTICLE+r')', re.I)
_SECTION = re.compile(r"^(?:chapitre|section|titre|annexe|décret|dahir|الباب|ملحق|القسم|مرسوم)\b", re.I)
_SUBSECTION = re.compile(r"^([1-9]\d?(?:[ ]?\.[ ]?\d{1,2}){1,5}\.?)\s+(?=[A-ZÀ-Ý\u0621-\u064a])")
# Case is significant. "ces" in a sentence is not a land coverage ratio.
_CES = r"(?:(?-i:CES)|c[. ]e[. ]s)"
_FIELDS = re.compile(
    r"\b(?:(?P<height>hauteurs?|(?:و?ال)?(?:ارتفاع|علو))|"
    r"(?P<setback>reculs?|retraits?|(?:و?ال)?(?:تراجع|ارتداد))|"
    r"(?P<street>voies? de(?= [0-9])|emprise (?:de la )?(?:voie|rue)|largeur (?:de la )?(?:voie|rue)|عرض الطريق)|"
    rf"(?P<coverage>emprise(?: au sol)?|{_CES}|نسبة التغطية)|"
    r"(?P<cos>(?-i:COS)|C[. ]O[. ]S|معامل (?:شغل|استغلال) الأرض)|"
    r"(?P<court>(?<!au )(?<!en )cours?(?! de l[’']année)|patios?|(?:و?ال)?(?:فناء|باحة|ساحة))|"
    r"(?P<ventilation>(?:gaines?|conduits?|cheminées?) (?:de ventilation|d[’']aération)|"
    r"(?:و?ال)?(?:منور|قناة التهوية|فتحة التهوية))|"
    r"(?P<projection>saillies?|(?:و?ال)?بروز)|"
    r"(?P<area>superficies?|surfaces?|(?:و?ال)?مساح(?:ة|ات)))\b", re.I)
_NUM = r"(?:\d{1,3}[ \u00a0\u202f٬]\d{3}|\d{1,5})(?:[.,٫]\d{1,3})?"
_UNIT = r"(?:[cdm]?m[²2]|mètres?(?: carrés?)?|cm|mm|m|%|٪|(?:متر(?:ا)?|أمتار|امتار)(?: مربع(?:ا|ة)?)?|سم|م[²2٢]|م)"
_MEASURE = re.compile(
    rf"(?<![\w./٫,-])(?P<value>{_NUM}(?:\s{{0,3}}(?:[×x*]|à|[-–]|إلى)\s{{0,3}}{_NUM})?)"
    rf"\s{{0,4}}(?P<unit>{_UNIT})(?!\w)", re.I)
_HEAD_UNIT = re.compile(rf"(?<!\w){_UNIT}(?!\w)", re.I)
_BARE = re.compile(rf"(?:(?:[≤≥<>:=]|min\.?|max\.?)\s*)?({_NUM})", re.I)
_LEVEL = re.compile(r"\bR[ \t]{0,3}\+[ \t]{0,3}\d{1,2}\b(?![.,]\d)", re.I)
_COS = re.compile(rf"\b(?:(?-i:COS)|C[. ]O[. ]S)\.?\s{{0,3}}(?:[=:≤≥]\s{{0,3}})?({_NUM})(?![\w,./-])",re.I)
_INLINE = re.compile(r"(?<=[.])\s+|\s+(?:et|و|،)\s+|[،,]\s+")
_SPLIT = re.compile(r"[|│;؛\t]")
_GAP = re.compile(r"[ \u00a0]{2,}")
_ZONE = re.compile(r"\b(?:zone|lot|secteur|منطقة|المنطقة|القطعة|قطاع|القطاع)\b", re.I)
_CONDITIONAL = re.compile(
    r"\b(?:sauf|exceptions?|excepté[es]*|hors|selon|pour|si|lorsque|dérogation|compris|entre|ou|"
    r"lorsqu|condition|toutefois|dans le cas|hormis|متى|بشرط|باستثناء|إلا|حسب|إذا|أو|بين)\b", re.I)
_RANGE = re.compile(rf"(?<!\w){_NUM}\s{{0,3}}(?:à|[-–]|إلى)\s{{0,3}}\d", re.I)
_MARKS = re.compile("[\u0640\u064b-\u065f\u200e\u200f]")
_ADMIN_HEADER = re.compile(r"(?:préfecture|province).{0,60}commune|(?:عمالة|إقليم).{0,60}جماعة", re.I)
_ADMIN_LINE = re.compile(r"\b(?:(?:préfecture|province) d[e'’]|عمالة |إقليم )", re.I)


_THERMAL = re.compile(r"\b(?:TGBV|taux global des baies vitrées)\b", re.I)
_GRID = re.compile(r"(?:minimum de (?:surface|vue)|vue directe sur cour|surface de cour|"
                   r"masque architectural|مساحة الفناء|أبعاد الأفنية)",re.I)
_DIMENSION = re.compile(r"(?:[cdm]?m[²2]|mètres? carrés?|م[²2٢]|.+ مربع[اة]?)$",re.I)
_COURT_AREA = re.compile(
    r"\b(?:(?:surface|superficie)(?: +(?:minimale?|maximale?|minimum|maximum|totale))? +"
    r"(?:de (?:la |cette )?cour|du patio)|مساحة (?:ال)?(?:فناء|باحة))\b", re.I)
_MIN = re.compile(r"\b(?:au moins|minimum|minima|minimale?|على الأقل|الأدنى|الدنيا)\b|≥",re.I)
_MAX = re.compile(r"\b(?:au plus|maximum|maxima|maximale?|على الأكثر|الأقصى|القصوى)\b|≤",re.I)
# A qualifier is only available on self-contained readings. Do not associate a
# value elsewhere in a sentence with a height of the whole building.
_COURT = r"(?:de (?:la )?cour|du patio)"
_LIMIT = r"(?:minimale?|minimum|maximale?|maximum)"
_SIMPLE = re.compile(
    rf"(?:{ARTICLE}[ .:–—-]+)?(?:"
    r"(?:(?:la |le |l[’'])?(?:"
    rf"hauteur(?: (?:totale|du bâtiment|de la construction))?(?: {_LIMIT})?(?: totale| du bâtiment| de la construction)?|"
    rf"(?:cour|patio|saillie)(?: {_LIMIT})?|"
    rf"(?:surface|superficie|petit côté|largeur|dimension|plus petite dimension)(?: {_LIMIT} {_COURT}| {_COURT} {_LIMIT})|"
    rf"(?:recul|retrait)(?: {_LIMIT})?(?: sur rue| au fond| à (?:droite|gauche))?|"
    rf"emprise(?: au sol)?(?: {_LIMIT})?(?: du RDC)?|{_CES}(?: {_LIMIT})?)"
    r"(?: (?:est |fixée? )?(?:de|à|au moins|au plus))?)|"
    r"(?:(?:ال)?(?:علو|ارتفاع|مساحة(?: الفناء)?|تراجع|بروز|فناء) (?:الأقصى|الأدنى|الدنيا|القصوى)))"
    rf"\s*[:=≥≤]?\s*{_NUM}\s*{_UNIT}\s*[.;؛]?",re.I)
_CONTINUATION = re.compile(r"^(?:sauf|si |dans le cas|sous réserve|à condition|excepté|hors |"
                           r"pour |lorsqu|toutefois|ou |et |mais |إلا|باستثناء|بشرط|إذا|أو )",re.I)
_NEGATION = re.compile(r"\b(?:ne|non|ni|pas|sauf|excepté|interdit|aucun[es]*|لا|ليس|دون|يمنع|إلا)\b",re.I)
_COMPARISON = re.compile(r"\b(?:supérieur\w*|inférieur\w*|plus de|moins de|أقل من|أكثر من)\b|[<>]",re.I)


_FRACTION = re.compile(r"(?<![.\d/])\d{1,2}/\d{1,2}(?:ème|e|me|°)?(?![\d/])")
_DAYLIGHT = re.compile(r"(?:fen[êèe]tre|éclair|baie|vitrée|lumière|نافذة|إضاءة)", re.I)


# Exact isolated building-detail clauses. Never reinterpret a riser as a
# building height, a rough width as glazing, or a scope as a global limit.
DETAILS = {
    "stair_width": "minimum", "stair_going": "minimum",
    "stair_rise": "maximum", "window_width": "minimum",
}
_DETAIL = re.compile(
    r"(?:(?P<stair_width>largeur minimale de (?:la )?volée)|"
    r"(?P<stair_going>giron minimal)|"
    r"(?P<stair_rise>hauteur maximale de marche)|"
    r"(?P<window_width>largeur brute minimale de baie de fenêtre))"
    r"\s*(?::|de|=)?\s*\d{1,5}(?:[.,]\d{1,3})?\s*(?:mm|cm|m)\s*\.?", re.I,
)


def heading(line):
    """Explicit head marks only. A numbered paragraph is not an article."""
    m = _ARTICLE.match(line)
    if m and not re.match(r"(?:[%٪]|[.-]\d)", line[m.end():]):
        return "article", m[2], m.start(2)
    m = _SUBSECTION.match(line)
    if m:
        return "section", m[1], 0
    if _SECTION.match(line) or re.match(r"^[«“\s]*(?:art(?:icle)?[.,]?|المادة|الفصل)\s+",line,re.I):
        return "reset", "", 0
    return None


def _qualifier(sentence, value, flags):
    """A literal cue, never an inferred inequality or statement of law."""
    if _NEGATION.search(sentence):
        flags.add("NEGATION")
    if _COMPARISON.search(sentence):
        flags.add("COMPARISON")
    if not value or flags & {"NEGATION", "COMPARISON", "UNALIGNED", "UNIT_CONFLICT"}:
        return "unknown"
    if _RANGE.search(value):
        return "range"
    if not flags & {"TABLE", "CONDITIONAL"} and _SIMPLE.fullmatch(sentence):
        low, high = _MIN.search(sentence), _MAX.search(sentence)
        if bool(low) != bool(high):
            return "minimum" if low else "maximum"
    return "unknown"


def _risk(field, match, sentence):
    # Keep malformed legacy notation visible in the excerpt. Never turn
    # "2 m. 50" into 2 metres or the OCR string "300 m?" into a length.
    flags = set()
    pre, post = sentence[:match.start()],sentence[match.end():]
    unit = match["unit"]
    if (re.search(r"(?:\d[ \u00a0\u202f٬]|[{#])$",pre)
            or re.match(r"^[.,]?[ \t]{0,2}\d",post)
            or re.search(r"[.]\d{3}\b",match["value"])):
        flags.add("NUMBER_RISK")
    # A measurement and a topic in separate sentences do not form a pair.
    current_start = re.split(r"[.!?]\s+(?=[A-ZÉÈÀ])", pre)[-1]
    current_end = re.split(r"[.!?]\s+(?=[A-ZÉÈÀ])", post, maxsplit=1)[0]
    if (current_start != pre or current_end != post) and _topics(sentence):
        if not _topics(current_start + match[0] + current_end):
            flags.add("UNALIGNED")
    is_area = bool(_DIMENSION.fullmatch(unit))
    if field=="court":
        if ((_COURT_AREA.search(sentence) and not is_area)
                or (re.search(r"\b(?:petit côté|largeur|dimension)\b",sentence,re.I) and is_area)):
            flags.add("UNIT_CONFLICT")
    if (re.match(r"^[?’'°*£³]|^\s*/",post)
            or field=="area" and not (is_area or unit in ("%", "٪"))
            or field in ("height","setback","projection","street") and
               (is_area or unit in ("%", "٪"))):
        flags.add("UNIT_CONFLICT")
    return flags


def _lost_grids(lines):
    """Mark flattened courtyard/solar tables for comparison with the PDF.

    A dense numeric run after a specific caption is only a location. OCR
    does not preserve empty cells, order, or reliable values in these grids.
    """
    until = -1
    for i, raw in enumerate(lines):
        if i <= until or not _GRID.search(raw):
            continue
        start = end = None
        for j in range(i+1, min(i+36,len(lines))):
            row=lines[j].strip()
            if len(row)>110 or _ARTICLE.match(row) or (_SPLIT.search(row) and start is not None):
                break
            if len(re.findall(r"\d+(?:[.,]\d+)?",row)) >= 3 and not re.search(r"[a-zA-Z]{5}",row):
                if start is None:
                    start=j
                end=j
            elif start is not None or j-i>6:
                break
        if start is not None and end-start>=2:
            until=end
            yield start, (i,end)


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
    if _THERMAL.search(s) and "%" in s:
        return ["glazing_ratio"]
    s = _MARKS.sub("", s)
    fields = list(dict.fromkeys(m.lastgroup for m in _FIELDS.finditer(s)))
    if set(fields)=={"area","court"} and _COURT_AREA.search(s):
        return ["court"]
    return fields


def prescriptions(text, page=None, source="text"):
    """Find literal FR/AR quantitative clues, with explicit uncertainty.

    Keep an unresolved row as one excerpt when labels cannot be associated
    reliably. Never guess a missing unit or stitch different pages together.
    """
    hints = []
    article = section = header = previous = None
    lines = text.splitlines(keepends=True)
    grids = dict(_lost_grids(lines))
    grid_end = -1
    offset = 0
    for line_no, raw in enumerate(lines, 1):
        line = raw.strip()
        start = offset + len(raw) - len(raw.lstrip())
        offset += len(raw)
        if line_no <= grid_end:
            continue
        marker=heading(line)
        if marker:
            kind, label, skip = marker
            article = (label,line_no,start+skip) if kind=="article" else None
            section = (label,line_no,start+skip) if kind=="section" else None
            previous = header = None
        if not line or len(line) > 360:
            header = previous = None
            continue

        def add(field, value="", unit="", flags=(), *, context=None, column=None, stop=None):
            if len(hints) >= MAX_HINTS:
                return
            flags = set(flags)
            index, pos = context or (line_no, start)
            end = stop or start+len(line)
            excerpt = text[pos:end]
            if not article:
                flags.add("NO_ARTICLE")
            if source == "ocr":
                flags.add("OCR")
            if _CONDITIONAL.search(excerpt) or _RANGE.search(excerpt):
                flags.add("CONDITIONAL")
            if line_no < len(lines) and _CONTINUATION.match(lines[line_no].strip()):
                flags.add("CONDITIONAL")
            if article and article[1] < index:
                # An exception or scope on a separate line is material. Check
                # a bounded neighbourhood, never attribute another page.
                lower = max(article[1]-1, index-4)
                upper = min(len(lines), line_no+3)
                for k in range(lower,upper):
                    if index-1 <= k < line_no:
                        continue
                    if k >= line_no and heading(lines[k].strip()):
                        break
                    if _CONDITIONAL.search(lines[k]) or _NEGATION.search(lines[k]):
                        flags.add("CONDITIONAL")
                        break
            if index>1 and lines[index-2].rstrip().endswith((",", "،", ":")):
                if _CONDITIONAL.search(lines[index-2]) or _NEGATION.search(lines[index-2]):
                    flags.add("CONDITIONAL")
            qualifier = _qualifier(excerpt, value, flags)
            if field in DETAILS and value and not flags:
                qualifier = DETAILS[field]
            page_context = max(pos-150,0)
            hints.append(dict(field=field, value=value, unit=unit, line=index,
                              page=page, source=source, offset=pos, excerpt=excerpt,
                              context_offset=page_context, context=text[page_context:end+150],
                              nearby_article=article[0] if article else None,
                              article_line=article[1] if article else None,
                              article_offset=article[2] if article else None,
                              nearby_section=section[0] if section else None,
                              section_line=section[1] if section else None,
                              section_offset=section[2] if section else None,
                              qualifier=qualifier, warnings=sorted(flags), column=column,
                              header=header[0] if column and header else None,
                              header_line=header[1] if column and header else None,
                              verified=False))

        def measure(field, match, sentence, flags=(), **kwargs):
            risk=_risk(field,match,sentence)
            if ("WRAPPED" in flags and re.search(r"\d\s*$",lines[line_no-2])
                    and match.start()==0):
                risk.add("NUMBER_RISK")
            if "WRAPPED" in flags and re.match(r"[-•]\s+\d",sentence):
                risk.add("UNALIGNED")
            add(field, "" if risk else match["value"], "" if risk else match["unit"],
                set(flags) | risk, **kwargs)

        if line_no-1 in grids:
            caption,last=grids[line_no-1]
            grid_end=last+1
            add("table", flags=["LOST_COLUMNS","UNALIGNED"],
                stop=offset+sum(map(len,lines[line_no:grid_end])))
            hints[-1].update(header=lines[caption].strip(),header_line=caption+1)
            header=previous=None
            if len(hints) >= MAX_HINTS:
                break
            continue
        detail = _DETAIL.fullmatch(line)
        if detail:
            quantity = _MEASURE.search(line)
            if quantity:
                measure(detail.lastgroup, quantity, line)
            else:
                add(detail.lastgroup, flags=["UNALIGNED"])
            header = previous = None
            if len(hints) >= MAX_HINTS:
                break
            continue
        fields = _topics(line)
        fraction = _FRACTION.search(line)
        if fraction and ("area" in fields or "court" in fields):
            before = (lines[line_no-2] if line_no>1 and not marker
                      and len(lines[line_no-2])<=360 else "")
            if _DAYLIGHT.search(before+line):
                ref = (line_no-1, offset-len(raw)-len(before)) if before else None
                # Keep the adjacent opening and the literal fraction together.
                # A ratio of areas is not a measurement of illuminance.
                add("opening_ratio",fraction[0],flags=["RATIO_REVIEW"],context=ref)
                if len(hints) >= MAX_HINTS:
                    break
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
                        measure(topics[0], match, cell, flags, column=i)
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
            parts = [(c, _topics(c), list(_MEASURE.finditer(c))) for c in cells]
            unresolved = False
            for fragment,labels,vals in parts:
                if len(labels)==1 and len(vals)==1:
                    measure(labels[0],vals[0],fragment)
                elif vals:
                    unresolved = True
            if unresolved:
                add(fields[0] if len(fields)==1 and len(parts)==1 else "table", flags=["UNALIGNED"])
        elif previous and measures and not fields and len(cells)==1 and len(measures)==1 and previous[2]!="table":
            idx, pos, topic = previous
            if measures[0].start() <= 45 and not re.search(r"[.!?؟]",line[:measures[0].start()]):
                measure(topic,measures[0],line,["WRAPPED"],context=(idx,pos))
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
        if len(hints)==MAX_HINTS and h["qualifier"] in ("minimum","maximum"):
            h["warnings"].append("TRUNCATED")
        if h["warnings"] and h["qualifier"] in ("minimum","maximum"):
            h["qualifier"] = "unknown"
        h["ambiguous"] = bool(h["warnings"])
    return hints
