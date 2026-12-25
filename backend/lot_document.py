"""Read subdivision specifications from bytes in an isolated worker.

No file, URL, script, attachment or form is opened from within the PDF.
Only page text, bounded image tiles and explicitly requested previews
are decoded. Coordinates are relative to the top left of the displayed page.
All lots are candidates to confirm against their source, not planning rules.
"""
from collections import defaultdict
from contextlib import contextmanager
import io
import re

import pypdfium2 as pdfium

from lot_ocr import OCRUnavailable, read_scan, read_tables

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 60
MAX_PIXELS = 16_000_000
MAX_SCAN_PIXELS = 42_000_000
MAX_LOTS = 3000
MAX_TEXT = 280_000

_PHASE = re.compile(r"\bTRANCHE\s*(?:N[°º]?\s*)?([0-9]{1,3})\b", re.I)
_ROW = re.compile(
    r"\bLOT\s*(?:N[°ºO]?\s*)?([A-Z]?[0-9]{1,6})\b[\s|:=;,–—-]*(?:DE\s+)?"
    r"(?:(?:SURF(?:ACE)?|CONTENANCE)\.?\s*[:=]?\s*)?"
    r"(\d{1,6}(?:[.,]\d{1,3})?)(?![\d.,])\s*(M[²2])?[\s|:;,–—-]*"
    r"(?:(?:HAUTEUR|TYPE)\s*[:=]?\s*)?(?:R\s*\+\s*(\d{1,2})(?:[ \t/]*(C)\b)?\b)?", re.I)


class DocumentError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def _limit():
    raise DocumentError("PDF_LIMIT", "PDF trop complexe. Importez un extrait plus court ou de résolution réduite.")


@contextmanager
def _open(pdf, page):
    if not isinstance(pdf, bytes) or not pdf.startswith(b"%PDF-"):
        raise DocumentError("PDF_FORMAT", "Choisissez un document PDF.")
    if len(pdf) > MAX_BYTES:
        _limit()
    try:
        with pdfium.PdfDocument(pdf) as doc:
            if not 1 <= len(doc) <= MAX_PAGES:
                _limit()
            if page is not None and (type(page) is not int or page < 1 or page > len(doc)):
                raise DocumentError("PDF_PAGE", "Cette page ne figure pas dans le PDF.")
            yield doc
    except DocumentError:
        raise
    except (pdfium.PdfiumError, UnicodeError, ValueError, OverflowError, OSError) as error:
        raise DocumentError("PDF_READ", "PDF illisible ou protégé. Importez une copie lisible.") from error


def _page_size(page):
    w, h = page.get_size()
    if not (10 <= w <= 8000 and 10 <= h <= 8000):
        _limit()
    return w, h


def _images(page):
    total = 0
    for i, obj in enumerate(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE], max_depth=6)):
        width, height = obj.get_px_size()
        total += width*height
        if i >= 128 or total > MAX_PIXELS or max(width, height) > 10000:
            _limit()
        if min(width, height) >= 72:
            yield obj, width, height


def _parse_native(text, number, source):
    phase = None
    for line in text.splitlines():
        title = _PHASE.search(line)
        if title:
            phase = title[1]
        for m in _ROW.finditer(line):
            if not m[3] and not m[4]:
                continue
            kind = ("R+"+m[4]+(" C" if m[5] else "")) if m[4] else None
            flags = ["ocr"] if source == "ocr" else []
            if not kind:
                flags.append("incomplete")
            yield dict(number=m[1].upper(), area=float(m[2].replace(",", ".")), kind=kind,
                       page=number, source=source, phase=phase, box=None,
                       evidence=m[0].strip()[:180], flags=flags)


def _mark(lots):
    by_id = defaultdict(list)
    by_table = defaultdict(list)
    for item in lots:
        by_id[item["number"]].append(item)
        if item["number"].isdigit() and item["box"]:
            by_table[item["page"], item["phase"]].append(item)
    for items in by_id.values():
        if len(items) > 1:
            distinct = {(i["area"], i["kind"], i["phase"]) for i in items}
            for item in items:
                item["flags"].append("duplicate")
                if len(distinct) > 1:
                    item["flags"].append("conflicting")
    for items in by_table.values():
        ordered = sorted(items, key=lambda item: int(item["number"]))
        for a, b in zip(ordered, ordered[1:]):
            if int(b["number"]) - int(a["number"]) > 1:
                for item in (a, b):
                    if "sequence_gap" not in item["flags"]:
                        item["flags"].append("sequence_gap")


def extract_document(pdf: bytes, *, page: int | None = None) -> dict:
    """Read native text on all pages, optionally limiting raster work to one."""
    pages, lots, warnings = [], [], []
    scanned = chars = 0
    with _open(pdf, page) as doc:
        for n in range(1, len(doc)+1):
            sheet = doc[n-1]
            try:
                w, h = _page_size(sheet)
                ox, oy, _, _ = sheet.get_bbox()
                tp = sheet.get_textpage()
                if tp.count_chars() > 32000:
                    _limit()
                native = tp.get_text_bounded().replace("\r", "").strip()
                tp.close()
                text, has_ocr = native, False
                lots.extend(_parse_native(native, n, "text"))
                for image, width, height in _images(sheet):
                    if page is not None and n != page:
                        continue
                    scanned += width*height
                    if scanned > MAX_SCAN_PIXELS:
                        _limit()
                    x0, y0, x1, y1 = image.get_bounds()
                    x0, x1, y0, y1 = x0-ox, x1-ox, y0-oy, y1-oy
                    matrix = image.get_matrix()
                    if (sheet.get_rotation() or abs(matrix.b) > .001 or abs(matrix.c) > .001
                            or matrix.a <= 0 or matrix.d <= 0 or not
                            (-.5 <= x0 < x1 <= w+.5 and -.5 <= y0 < y1 <= h+.5)):
                        warnings.append(dict(page=n, code="IMAGE_ORIENTATION"))
                        continue
                    bitmap = image.get_bitmap()
                    im = bitmap.to_pil().convert("L")
                    del bitmap
                    try:
                        rows, missed = read_tables(im)
                        if missed:
                            warnings.append(dict(page=n, code="UNREAD_ROWS"))
                        for lot in rows:
                            l, t, r, b = lot["box"]
                            # All projections use the *actual* image to page transform.
                            lot["box"] = [round(max(0., min(1., v)), 6) for v in (
                                (x0+l/width*(x1-x0))/w, 1-(y1-t/height*(y1-y0))/h,
                                (x0+r/width*(x1-x0))/w, 1-(y1-b/height*(y1-y0))/h)]
                            lot["page"] = n
                            lots.append(lot)
                        if rows:
                            has_ocr = True
                        elif len(native) < 100:
                            body = read_scan(im).strip()
                            text = (text+"\n"+body).strip()
                            has_ocr |= bool(body)
                            lots.extend(_parse_native(body, n, "ocr"))
                        else:
                            warnings.append(dict(page=n, code="IMAGE_NOT_PARSED"))
                    except OCRUnavailable:
                        warnings.append(dict(page=n, code="OCR_UNAVAILABLE"))
                    finally:
                        im.close()
                chars += len(text)
                if chars > MAX_TEXT or len(lots) > MAX_LOTS:
                    _limit()
                source = ("hybrid" if native else "ocr") if has_ocr else ("text" if native else "empty")
                pages.append(dict(page=n, text=text, source=source))
            finally:
                sheet.close()
    _mark(lots)
    return dict(pages=pages, lots=lots, warnings=warnings, count=len(pages))


def crop(pdf: bytes, page: int, box: list[float]) -> bytes:
    """A bounded page excerpt with neighbouring rows, rendered from the PDF."""
    if (type(page) is not int or not isinstance(box, list) or len(box) != 4 or
            any(type(v) not in (int, float) or not 0 <= v <= 1 for v in box)
            or box[2]-box[0] < .001 or box[3]-box[1] < .001):
        raise DocumentError("PDF_CROP", "Zone de relecture incorrecte.")
    with _open(pdf, page) as doc:
        sheet = doc[page-1]
        try:
            w, h = _page_size(sheet)
            list(_images(sheet))
            left, top, right, bottom = box
            margin = (bottom-top)*.65
            x0, x1 = max(0., left-.012)*w, min(1., right+.012)*w
            y0, y1 = max(0., top-margin)*h, min(1., bottom+margin)*h
            scale = min(12., 1024/(x1-x0), 420/(y1-y0), 24000/max(w, h))
            if min(x1-x0, y1-y0)*scale < 4:
                raise DocumentError("PDF_CROP", "Zone trop petite pour être affichée.")
            bm = sheet.render(scale=scale, crop=(x0, h-y1, w-x1, y0), may_draw_forms=False)
            with io.BytesIO() as buf:
                bm.to_pil().save(buf, "PNG")
                bm.close()
                return buf.getvalue()
        finally:
            sheet.close()
