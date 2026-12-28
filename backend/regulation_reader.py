"""Read a bounded slice of a reference PDF. PDFium only runs in a child.

The page number is the physical, 1-based PDF index, not the bulletin folio.
Only the selected pages are rendered, never links, attachments or forms.
No text derived from this reader constitutes a validated prescription.
"""
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

PDF_LIMIT = 16 * 1024**2
MAX_PAGES = 2000
MAX_CHARS = 32_000
CONTEXT_PAGES = 24
CONTEXT_CHARS = 96_000
CONTEXT_SECONDS = 12
# CPU limits are unchanged. A throttled worker needs a separate wall-clock
# allowance for scans. Yield after one OCR page so the UI can resume promptly.
OCR_SECONDS = 102
WORKER_SECONDS = 118
_LANGUAGES = ("fra", "ara", "fra+ara", "ara+fra")
_FORMAT = "PDF illisible ou protégé. Vérifiez le document."
_WATERMARK = re.compile(r"extrait du bulletin officiel|source\s*:\s*www\.sgg\.gov\.ma", re.I)


def read(data: bytes, start: int = 1, count: int = 3, ocr_lang: str = "fra+ara") -> dict:
    """Read up to three pages. Continue with next, including after a partial batch."""
    if not isinstance(data, bytes) or not data.startswith(b"%PDF-") or len(data) > PDF_LIMIT:
        raise ValueError("Un PDF lisible de 16 Mio maximum est requis.")
    if type(start) is not int or not 1 <= start <= MAX_PAGES or type(count) is not int or not 1 <= count <= 3:
        raise ValueError("Vérifiez le numéro et le nombre de pages (1 à 3 par lecture).")
    if ocr_lang not in _LANGUAGES:
        raise ValueError("Sélectionnez le français ou l’arabe pour la reconnaissance.")
    return _worker(data, start, count, ocr_lang, WORKER_SECONDS)


def native_context(data):
    """Internal text-only preflight. Never render, OCR or return unseen pages to a client."""
    if not isinstance(data, bytes) or not data.startswith(b"%PDF-") or len(data) > PDF_LIMIT:
        raise ValueError(_FORMAT)
    return _worker(data, 0, 0, "context", CONTEXT_SECONDS)


def _worker(data, start, count, ocr_lang, timeout):
    env = {"PATH": os.defpath, "LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"}
    if os.getenv("TESSDATA_PREFIX"):
        env["TESSDATA_PREFIX"] = os.environ["TESSDATA_PREFIX"]
    args = [sys.executable, "-IB", str(Path(__file__).resolve()), str(start), str(count), ocr_lang]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          start_new_session=True, env=env) as child:
        try:
            out, _ = child.communicate(data, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            if os.name == "posix":
                os.killpg(child.pid, signal.SIGKILL)
            else:
                child.kill()
            child.communicate()
            raise ValueError("Lecture trop longue. Réessayez sur une seule page.") from exc
        if child.returncode == 2:
            raise ValueError(out[:300].decode("utf-8", "replace") or _FORMAT)
        if child.returncode or not out or len(out) > 700_000:
            raise ValueError(_FORMAT)
        return json.loads(out)


def _scan(sheet, lang, deadline):
    """Render the whole page so rotation, tiles, overlays and columns stay aligned."""
    import pypdfium2 as pdfium

    width, height = sheet.get_size()
    if not (10 <= width <= 8000 and 10 <= height <= 8000):
        return "", "PAGE_LIMIT"
    pixels = 0
    for i, obj in enumerate(sheet.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE], max_depth=6)):
        w, h = obj.get_px_size()
        pixels += w*h
        if i >= 256 or max(w, h) > 12000 or pixels > 32_000_000:
            return "", "IMAGE_LIMIT"
    bitmap = sheet.render(scale=1680/max(width, height), grayscale=True, may_draw_forms=False)
    try:
        with bitmap.to_pil() as image:
            text, reason = _recognise(image, lang, deadline)
            # Oversized glyphs on title pages can defeat automatic segmentation.
            if not reason and not _body(text):
                image.thumbnail((1008, 1008))
                text, reason = _recognise(image, lang, deadline)
            return text, reason
    finally:
        bitmap.close()


def _recognise(image, lang, deadline):
    with io.BytesIO() as buf:
        image.save(buf, format="PNG", compress_level=1)
        data = buf.getvalue()
    remaining = deadline - time.monotonic()
    if remaining < 0.5:
        return "", "OCR_TIMEOUT"
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", lang, "--psm", "3"],
            input=data, capture_output=True, timeout=remaining, check=True)
    except subprocess.TimeoutExpired:
        return "", "OCR_TIMEOUT"
    except (OSError, subprocess.CalledProcessError):
        return "", "OCR_UNAVAILABLE"
    # Tesseract can succeed with just one of several requested languages.
    if b"Failed loading language" in result.stderr:
        return "", "OCR_LANGUAGE_MISSING"
    return result.stdout.decode("utf-8", "replace").strip(), None


def _body(text):
    # Some scans carry only a selectable masthead or a folio number.
    return sum(ch.isalpha() for ch in _WATERMARK.sub("", " ".join(text.split()))) >= 3


def _page(sheet, number, lang, deadline):
    item = {"page": number, "source": "unreadable", "text": ""}
    tp = sheet.get_textpage()
    try:
        if tp.count_chars() > MAX_CHARS:
            return dict(item, reason="TEXT_LIMIT")
        text = tp.get_text_bounded().replace("\r\n", "\n").strip()
    finally:
        tp.close()
    source = "text"
    if not _body(text):
        source = "ocr"
        text, reason = _scan(sheet, lang, deadline)
        if reason or not _body(text):
            return dict(item, reason=reason or "NO_TEXT")
    if len(text) > MAX_CHARS:
        return dict(item, reason="TEXT_LIMIT")
    return dict(item, source=source, text=text)


def _native_context(data):
    """All pages or no permission to use excerpts. Do not trust a scanned
    page with a token amount of selectable text or a graphical annotation.
    Limit even the cumulative native text inside the isolated child.
    """
    import pypdfium2 as pdfium
    pages = []
    size = 0
    with pdfium.PdfDocument(data) as doc:
        if not 1 <= len(doc) <= CONTEXT_PAGES:
            raise ValueError(_FORMAT)
        for i in range(len(doc)):
            page = doc[i]
            try:
                item = None
                if not pdfium.raw.FPDFPage_GetAnnotCount(page):
                    tp = page.get_textpage()
                    try:
                        if tp.count_chars() <= MAX_CHARS:
                            raw = tp.get_text_bounded().replace("\r\n", "\n").strip()
                            if _body(raw) and len(raw) <= MAX_CHARS:
                                item = raw
                    finally:
                        tp.close()
                if item:
                    # Scanned overlays or image-only marginal notes are not
                    # certified as text, even with a selectable masthead.
                    images = page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE], max_depth=6)
                    if next(images, None) is not None:
                        item = None
                    images.close()
                size += len(item or "")
                if size > CONTEXT_CHARS:
                    raise ValueError(_FORMAT)
                pages.append(item)
            finally:
                page.close()
    return pages


def _batch(data, start, count, lang):
    import pypdfium2 as pdfium

    pages = []
    deadline = time.monotonic() + OCR_SECONDS
    with pdfium.PdfDocument(data) as doc:
        total = len(doc)
        if total > MAX_PAGES:
            raise ValueError("Isolez un extrait de 2 000 pages maximum.")
        if start > total:
            raise ValueError("Cette page ne figure pas dans le PDF.")
        end = min(total+1, start+count)
        for n in range(start, end):
            if pages and deadline - time.monotonic() < 2:
                break
            try:
                sheet = doc[n-1]
                try:
                    item = _page(sheet, n, lang, deadline)
                finally:
                    sheet.close()
            except (pdfium.PdfiumError, OSError, ValueError, OverflowError):
                item = dict(page=n, text="", source="unreadable", reason="PAGE_READ")
            # Retry this page with a fresh budget on continuation, without
            # repeating a failed first page forever.
            if pages and item.get("reason") == "OCR_TIMEOUT":
                break
            pages.append(item)
            if item["source"] == "ocr":
                break
    following = start + len(pages)
    return dict(pages=pages, total=total, next=following if following <= total else None,
                partial=following < end or any(p["source"] == "unreadable" for p in pages))


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2,)*2)
        resource.setrlimit(resource.RLIMIT_CPU, (20, 21))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    data = sys.stdin.buffer.read(PDF_LIMIT + 1)
    try:
        if sys.argv[3] == "context":
            result = _native_context(data)
        else:
            result = _batch(data, int(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
    except ValueError as exc:
        sys.stdout.buffer.write(str(exc).encode())
        sys.exit(2)
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode())
