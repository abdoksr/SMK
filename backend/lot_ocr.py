"""Offline recognition of ruled, upright lot tables.

Use OCR on the headers, zoning codes and block labels. For very small numbers
which Tesseract frequently joins across cells, recognise the glyphs inside each
cell separately. Only an actual raster can supply a digit. Ordering and gaps
are checked by the caller, never used to invent or renumber a parcel.
"""
from collections import Counter, defaultdict
from contextvars import ContextVar
from functools import lru_cache
import io
from itertools import product
import os
import re
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont


class OCRUnavailable(RuntimeError):
    """The page must be checked by hand or retried in isolation."""


def _tesseract(im, *, table):
    with io.BytesIO() as buf:
        im.save(buf, format="PNG", compress_level=1)
        command = ["tesseract", "stdin", "stdout", "-l", "eng" if table else "fra+eng",
                   "--psm", "6" if table else "3"]
        try:
            result = subprocess.run(command + (["tsv"] if table else []), input=buf.getvalue(),
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=8,
                                    check=True, env={"OMP_THREAD_LIMIT": "1", "LANG": "C.UTF-8",
                                                     "PATH": os.defpath})
        except (OSError, subprocess.SubprocessError) as error:
            raise OCRUnavailable from error
    return result.stdout.decode("utf-8", "replace")


def read_scan(im):
    """Fallback for full-page raster text without a recognised table."""
    im.thumbnail((1750, 2200))
    return _tesseract(im, table=False)


def _runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return list(zip(map(int, edges[::2]), map(int, edges[1::2])))


def _trim(ink):
    if not ink.any():
        return ink[:0, :0]
    ys, xs = ink.any(1), ink.any(0)
    return ink[ys.argmax():len(ys) - ys[::-1].argmax(), xs.argmax():len(xs) - xs[::-1].argmax()]


def _labels(labels):
    """Recognise a bounded contact sheet, keeping each word in its source cell."""
    w, h, cols = 360, 52, 4
    if len(labels) > 200:
        raise OCRUnavailable
    keys = list(labels)
    sheet = Image.new("L", (cols*w, ((len(keys)+cols-1)//cols)*h), 255)
    for i, key in enumerate(keys):
        ink = _trim(labels[key])
        if not ink.size:
            continue
        image = Image.fromarray(255 - ink.astype(np.uint8)*255)
        image = image.resize((min(w-36, max(1, round(26*image.width/image.height))), 26),
                             Image.Resampling.LANCZOS)
        sheet.paste(image, ((i % cols)*w+(w-image.width)//2, (i//cols)*h+13))
    output = defaultdict(str)
    for row in _tesseract(sheet, table=True).splitlines():
        fields = row.split("\t", 11)
        if len(fields) != 12 or fields[0] != "5":
            continue
        x, y, dx, dy = map(int, fields[6:10])
        index = ((y+dy//2)//h)*cols + (x+dx//2)//w
        if 0 <= index < len(keys) and x//w == (x+dx-1)//w:
            output[keys[index]] += fields[-1].upper()
    return output


def _cells(ink):
    """Find long horizontal strokes, then the adjacent verticals per band."""
    if min(ink.shape) < 72:
        return
    # Stripe the projection to avoid a second full-size integer canvas.
    strokes = np.zeros(len(ink), dtype=bool)
    for start in range(0, len(ink), 128):
        sums = np.cumsum(ink[start:start+128], axis=1, dtype=np.int32)
        strokes[start:start+128] = np.any(sums[:, 70:] - sums[:, :-70] == 70, axis=1)
    bands = _runs(strokes)
    lines = []
    for y, bottom in bands:
        lines.extend((y, bottom, x, right) for x, right in _runs(ink[y:bottom].any(0))
                     if right-x >= 70)
        if len(lines) > 256:
            raise OCRUnavailable
    for i, (_, y, left, right) in enumerate(lines):
        for end, _, u, v in lines[i+1:]:
            if end-y > 140:
                break
            x, last = max(left, u), min(right, v)
            if end-y < 8 or last-x < 70:
                continue
            vertical = _runs(ink[y:end, x:last].mean(0) > .93)
            if last == ink.shape[1]:
                vertical.append((last-x, last-x))
            for (_, lo), (hi, _) in zip(vertical, vertical[1:]):
                if hi-lo < 18:
                    continue
                tile = ink[y:end, x+lo:x+hi]
                if tile.sum() >= 5 and tile.mean(1).max() <= .93:
                    yield (y, end), (x+lo, x+hi)


def _tables(ink):
    by_row, columns = defaultdict(list), Counter()
    for i, (row, col) in enumerate(_cells(ink)):
        if i > 2600:
            raise OCRUnavailable
        by_row[row].append(col)
    for cols in by_row.values():
        for a, b, c in zip(cols, cols[1:], cols[2:]):
            if 0 <= b[0]-a[1] < 6 and 0 <= c[0]-b[1] < 6:
                columns[a, b, c] += 1
    if len(columns) > 128:
        raise OCRUnavailable
    for cols, count in columns.items():
        if count < 3:
            continue
        # One broken line is common on scans. Use the other two columns
        # as witnesses, retaining the exact row bounds of this same table.
        spans = sorted(row for row, positions in by_row.items()
                       if sum(col in positions for col in cols) >= 2)
        for i, row in enumerate(spans):
            if i and row[0]-spans[i-1][1] <= 8:
                continue
            block = [row]
            for top, bottom in spans[i+1:]:
                if top-block[-1][1] > 8:
                    break
                block.append((top, bottom))
            if len(block) < 3:
                continue
            broken_head = any(cols[-1] in positions and 0 < row[0]-y[1] < 6
                              for y, positions in by_row.items())
            if broken_head:
                block.insert(0, next(y for y, positions in by_row.items()
                                     if cols[-1] in positions and 0 < row[0]-y[1] < 6))
            yield cols, block


def _drawing_digit(digit):
    """Independent stroke examples for geometric, monoline CAD fonts."""
    im = Image.new("L", (80, 110))
    pen = ImageDraw.Draw(im)

    def line(*points):
        pen.line(points, fill=255, width=9, joint="curve")

    def arc(x, y, w, h, start=0, stop=360):
        pen.arc((x, y, x+w, y+h), start, stop, fill=255, width=9)

    if digit == "0":
        arc(5, 5, 70, 100)
    elif digit == "1":
        line((25, 10), (41, 10), (41, 105))
    elif digit == "2":
        arc(5, 5, 65, 58, 175, 398)
        line((62, 49), (10, 101), (74, 101))
    elif digit == "3":
        arc(7, 5, 62, 48, 190, 450)
        arc(5, 46, 70, 58, 265, 530)
    elif digit == "4":
        line((55, 5), (5, 74), (75, 74))
        line((55, 5), (55, 105))
    elif digit == "5":
        line((70, 10), (25, 10), (15, 46))
        arc(5, 37, 70, 68, 227, 520)
    elif digit == "6":
        line((56, 5), (13, 55))
        arc(5, 40, 70, 65)
    elif digit == "7":
        line((4, 10), (71, 10), (22, 105))
    elif digit == "8":
        arc(8, 5, 64, 48)
        arc(5, 46, 70, 60)
    else:
        return np.flip(_drawing_digit("6"))
    return _trim(np.asarray(im) > 127)


def _vector(ink):
    patch = Image.fromarray(ink.astype(np.uint8)*255).resize((16, 24), Image.Resampling.BILINEAR)
    arr = np.asarray(patch.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32)
    return arr.ravel() / max(1, np.linalg.norm(arr))


@lru_cache(maxsize=1)
def _templates():
    # Cache only synthetic glyphs. Source pixels never survive a request.
    glyphs = []
    font = ImageFont.load_default(32)
    for d in "0123456789":
        image = Image.new("L", (48, 48))
        ImageDraw.Draw(image).text((1, 0), d, 255, font=font)
        glyphs.extend((_vector(_trim(np.asarray(image) > 127)), _vector(_drawing_digit(d))))
    return np.stack(glyphs)


# The OCR subprocess receives one PDF. This cache is confined to one call
# (or to the current page for direct test calls) and compares exact pixels.
_glyphs = ContextVar("smk_ocr_glyphs", default=None)


def _digit(ink):
    a = _trim(ink)
    cache = _glyphs.get()
    if cache is None:
        return _classify(a)
    key = _key(a)
    if key not in cache:
        value = _classify(a)
        if len(cache) >= 4096:
            return value
        cache[key] = value
    return cache[key]


def _classify(a):
    h, w = a.shape
    if h < 5 or not w:
        return "", True
    # Distinguish easily confused strokes in low resolution drafting fonts.
    if w/h < .39:
        return "1", False
    if a[0].mean() > .85 and not a[int(.72*h):, int(w*.61):].any():
        return "7", False
    if a[0].mean() > .4 and a[0, -1] and not a[1:round(h*.43), round(w*.58):].any():
        return "5", False
    if a[0, -1] and a[:, -1].all() and a[h//2].sum() > 1:
        return "4", False
    scores = (_templates() @ _vector(a)).reshape(10, 2).max(1)
    second, best = scores.argsort()[-2:]
    return str(best), bool(scores[best] < .8 or scores[best]-scores[second] < .02)


def _number_tile(tile):
    ink = _trim(tile)
    if not ink.size:
        return ink, False
    # Separate the leading 'LOT' word only on a clear word boundary.
    cut = next((r for l, r in _runs(~ink.any(0))
                if l > 1.8*ink.shape[0] and r-l >= .3*ink.shape[0]), 0)
    return ink[:, cut:], bool(cut)


def _key(tile):
    return tile.shape, tile.tobytes()


def _digits(ink, isolated):
    """Split touching glyphs by recurrence of *isolated pixels*, never by IDs."""
    for left, right in _runs(ink.any(0)):
        n = max(1, round((right-left)/ink.shape[0]/.74))
        if n > 5:
            yield "", True
            return
        splits = [round(left+(right-left)*i/n) for i in range(1, n)]
        high, best = -float("inf"), []
        for offsets in product((0, 1, -1), repeat=n-1):
            points = [left] + [x+j for x, j in zip(splits, offsets)] + [right]
            parts = [ink[:, l:r] for l, r in zip(points, points[1:])]
            score = sum(min(isolated[_key(p)], 10) for p in parts) - sum(map(abs, offsets))*.01
            if score > high:
                high, best = score, parts
        for part in best:
            yield _digit(part)


def _numeric(ink, isolated):
    if not ink.size or ink.shape[1] > ink.shape[0]*7:
        return None, True
    digits = list(_digits(ink, isolated))
    if not digits or len(digits) > 6 or any(not d for d, _ in digits):
        return None, True
    return "".join(d for d, _ in digits), any(flag for _, flag in digits)


def _heading(ink, cols, top):
    left, right = cols[0][0], cols[-1][1]
    band = ink[max(0, top-145):max(0, top-2), max(0, left-12):right].copy()
    if not band.size:
        return band
    lines = _runs(band.mean(1) > .85)
    if lines:
        band = band[lines[-1][-1]:]
    if band.size:
        band[:, band.mean(0) > .85] = False
    return band


def _kind(ink, label):
    """Compare Tesseract's reading with independent shape recognition."""
    match = re.fullmatch(r"R\+([0-9]{1,2})(C?)", label)
    if match and len(match[1]) > 1:
        return "R+"+match[1]+(" C" if match[2] else ""), True
    runs = _runs(ink.any(0))
    if len(runs) in (3, 4) and label.startswith("R"):
        left, right = runs[1]
        plus = ink[:, left:right]
        left, right = runs[2]
        level, weak = _digit(ink[:, left:right])
        if len(runs) == 4 and not label.endswith("C"):
            return None, True
        if level and plus.mean(1).max() > .7 and plus.mean(0).max() > .3:
            suffix = " C" if len(runs) == 4 else ""
            if not match and weak:
                return None, True
            return "R+"+level+suffix, weak or not match or match.group(1) != level
    if match:
        return "R+"+match.group(1)+(" C" if match.group(2) else ""), True
    return None, True


def _block_number(title, label, digits):
    block = re.search(r"BLOC([A-Z])$", title)
    if not block or not label.startswith(block[1]):
        return label
    # The letter is independently attested by the header and the cell.
    # Radiused or joined letters can look like digits when OCR reads "B1".
    spans = _runs(digits.any(0))
    if len(spans) == 2:
        offset = spans[1][0]
    elif len(spans) == 1:
        offset = digits.shape[1] // 2
    else:
        return label
    suffix, weak = _digit(digits[:, offset:])
    if suffix and not weak:
        return block[1] + suffix
    return label


def _stage(label, tile):
    stage = re.search(r"TRANCHE([0-9]{1,3})", label)
    if stage:
        return stage[1]
    if label.startswith("TRANCHE"):
        ink = _trim(tile)
        spans = _runs(ink.any(0))
        if len(spans) == len("TRANCHE")+1:
            digit, weak = _digit(ink[:, spans[-1][0]:])
            if digit and not weak:
                return digit
    return None


def _zone_labels(labels, words):
    # A bottom grid line sometimes cuts off a stroke. Compare the visible
    # fragment against complete cells in the *same image*. A tie abstains.
    results = {}
    for key, tile in labels.items():
        if not isinstance(key[0], tuple):
            continue
        value, weak = _kind(tile, words[key])
        if weak and tile.size:
            matches = {_kind(other, words[i])[0] for i, other in labels.items()
                       if isinstance(i[0], tuple) and other.shape == (len(tile)+1, tile.shape[1])
                       and np.array_equal(other[:-1], tile)}
            matches.discard(None)
            if matches:
                value = matches.pop() if len(matches) == 1 else None
        results[key] = value, weak
    return results


def read_tables(image):
    """Return (lot candidates, unread rows); discard source-derived cache."""
    token = _glyphs.set({})
    try:
        return _read_tables(image)
    finally:
        _glyphs.reset(token)


def _read_tables(image):
    ink = np.asarray(image) < 125
    tables = list(_tables(ink))
    if not tables:
        return [], 0
    if sum(len(rows) for _, rows in tables) > 550:
        raise OCRUnavailable
    labels, data, isolated = {}, [], Counter()
    full_lines = _runs(ink.mean(1) > .85)
    for i, (cols, rows) in enumerate(tables):
        y, end = rows[0]
        labels[i, "title"] = _heading(ink, cols, y)
        for index, (x, right) in enumerate(cols):
            labels[i, index] = ink[y:end, x:right]
        for top, bottom in rows[1:]:
            initial, area, kind = (ink[top:bottom, x:right] for x, right in cols)
            number, prefix = _number_tile(initial)
            if not prefix:
                labels[i, top] = initial
            for lo, hi in _runs(number.any(0)):
                if hi-lo <= number.shape[0]*.9:
                    isolated[_key(number[:, lo:hi])] += 1
            kind = _trim(kind)
            labels[_key(kind)] = kind
            data.append((i, (cols[0][0], top, cols[-1][1], bottom), number,
                         prefix, _trim(area), kind))
    # A spanning title can precede a separate block label.
    for i, (cols, rows) in enumerate(tables):
        if cols[-1][1] - cols[0][0] < ink.shape[1] * .6:
            continue
        top = rows[0][0]
        prior = [(a, b) for a, b in full_lines if top-250 <= a < top-5]
        if len(prior) >= 2 and top-prior[-1][1] > 10:
            band = ink[prior[-2][1]:prior[-1][0]].copy()
            if band.size:
                band[:, band.mean(0) > .9] = False
                labels[i, "section"] = band
    words = _labels(labels)
    zones = _zone_labels(labels, words)
    titles, valid, blocks = {}, set(), set()
    for i, (cols, rows) in enumerate(tables):
        label = words[i, "title"]
        stage = _stage(label, labels[i, "title"])
        if not stage and label.startswith("BLOC") and (i, "section") in labels:
            stage = _stage(words[i, "section"], labels[i, "section"])
        if stage:
            titles[i] = stage
        number, area, height = (words[i, k] for k in range(3))
        if "LOT" in number and ("SURF" in area or "HAUT" in height):
            valid.add(i)
        if "DESIG" in number and "HAUT" in height:
            blocks.add(i)
    result, missed = [], 0
    for i, box, digits, prefix, area, kind in data:
        if i not in valid | blocks:
            missed += 1
            continue
        phase = titles.get(i)
        if not phase and i in valid:
            top = tables[i][1][0][0]
            candidates = {phase for j, phase in titles.items() if j in valid and tables[j][1][0][0] == top}
            if len(candidates) == 1:
                phase = candidates.pop()
        if prefix and i in valid:
            identifier, weak_id = _numeric(digits, isolated)
        else:
            identifier, weak_id = words[i, box[1]], True
        if i in blocks:
            identifier = _block_number(words[i, "title"], identifier, digits)
        if not identifier or not re.fullmatch(r"[A-Z]?[0-9]{1,6}", identifier):
            missed += 1
            continue
        surface, weak_area = _numeric(area, Counter())
        height, weak_height = zones[_key(kind)]
        flags = ["ocr"]
        if weak_id or weak_area or weak_height or not phase:
            flags.append("uncertain")
        if surface and not int(surface):
            surface = None
        if not surface or not height:
            flags.append("incomplete")
        result.append(dict(number=identifier, area=float(surface) if surface else None,
                           phase=phase, kind=height, flags=flags, box=list(box),
                           source="ocr", evidence=" · ".join((identifier, surface or "?", height or "?"))))
    return result, missed
