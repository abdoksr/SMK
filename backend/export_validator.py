"""Independent read-back of generated SMK A3 vector sheets, in memory.

This is a postcondition on our own output, not an importer for arbitrary PDFs
or user-supplied DXFs. No edits to a draft, no recovery of damaged exports.
"""
from base64 import a85decode
from collections import Counter
from io import StringIO
from math import isclose
import re
import zlib

import ezdxf
from reportlab.lib.rl_accel import fp_str
from reportlab.lib.units import mm
from shapely.errors import GEOSException

import architecture_cad as cad
from sheet_annotations import presentation


class ExportValidationError(ValueError):
    """A rejected artifact never changes the model or becomes a proposal."""

    def __init__(self, kind, issues, *, tickets=None):
        super().__init__(f"{kind.upper()} validation failed")
        self.issues = issues
        self.tickets = tickets if tickets is not None else [
            dict(issue_id=f"SMK-E{i:03}", category=issue["id"], severity="CRITICAL",
                 owner="export_validator", location=issue["location"], conflict_with="APPROVED_MODEL",
                 description=issue["message"], proposed_action=issue["suggestion"],
                 status="HUMAN_REVIEW_REQUIRED", attempt=1,
                 history=["DETECTED", "ASSIGNED", "HUMAN_REVIEW_REQUIRED"])
            for i, issue in enumerate(issues, 1)
        ]


def require_valid(plan, payload, kind, lang="fr"):
    issues = validate(plan, payload, kind, lang)
    if issues:
        raise ExportValidationError(kind, issues)
    return payload


def validate(plan, payload, kind, lang="fr"):
    """Compare the serialized bytes with an original plan or a prepared sheet."""
    issues = []

    def report(code, fr, en):
        issues.append(dict(id=code, location=kind.upper(), severity="critical",
                           message=fr if lang == "fr" else en,
                           suggestion="Bloquer le fichier et vérifier le rendu de cette variante."
                           if lang == "fr" else "Block the file and check the rendering of this option."))

    if kind not in ("dxf", "pdf"):
        raise ValueError("Expected dxf or pdf")
    try:
        # Normal export already computed the placement copy. A standalone check
        # starts from the original preview and reproduces its annotations.
        sheet = plan if "stroke_mask" in plan else presentation(plan, lang)
        if kind == "dxf":
            _dxf(sheet, payload, lang, report)
        else:
            _pdf(sheet, payload, lang, report)
    except (ezdxf.DXFError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            ArithmeticError, GEOSException, zlib.error):
        report("EXPORT_INVALID", "Fichier incomplet ou illisible.", "Incomplete or unreadable file.")
    return issues


def _size(plan):
    w, h = (round(plan[k] * 1000, 6) for k in ("width", "depth"))
    return w, h, cad.denominator(w, h)


def _rows(plan, lang):
    def area(value):
        text = f"{value:.2f}"
        return text.replace(".", ",") if lang == "fr" else text

    for c in plan["cells"]:
        yield (f'{c["number"]:02d}', c["name"], "—" if c.get("automatic") else area(c["requested"]),
               area(c["area"]))
    yield ("—" if any(c.get("automatic") for c in plan["cells"]) else area(plan["requested_area"]),
           area(plan["area"]))


def _dxf(plan, data, lang, report):
    doc = ezdxf.read(StringIO(data.decode("utf-8")))
    audit = doc.audit()
    if audit.errors or audit.fixes:
        report("DXF_AUDIT", "Le DXF a nécessité une réparation.", "DXF required repairs.")
        return
    # Reuse the mandatory CAD check, including hatches, 1:1 coordinates,
    # measured areas, door symbols, block transformations and native dimensions.
    if not cad._matches(doc, plan):
        report("DXF_GEOMETRY", "Le DXF diffère du plan coté.", "DXF differs from the dimensioned plan.")
        return
    sheet = doc.layouts.get(cad.SHEET)
    _, _, scale = _size(plan)
    frame, = sheet.query('INSERT[name=="SMK-CARTOUCHE"]')
    if (frame.get_attrib_text("ECHELLE") != f"1/{scale}" or
            frame.get_attrib_text("INDICE") != cad.revision(plan)):
        report("DXF_FRAME", "Échelle ou indice de cartouche incohérent.", "Incorrect scale or revision.")
    labels = [e.dxf.text for e in sheet.query('TEXT[layer=="SMK-TABLEAU"]')]
    entries = list(_rows(plan, lang))
    count = 4 * len(plan["cells"])
    totals = 6 + count + (len(cad.stairs_note(plan["level"], lang)) if plan.get("level") else 0)
    if (labels[3:5] != (["Demandé", "Obtenu"] if lang == "fr" else ["Target", "Drawn"]) or
            labels[5:5+count] != [s for row in entries[:-1] for s in row] or
            tuple(labels[totals:totals+2]) != entries[-1]):
        report("DXF_SCHEDULE", "Tableau des surfaces incohérent.", "Incorrect area schedule.")
    notes = Counter((e.dxf.text, *tuple(e.dxf.align_point)[:2])
                    for e in doc.modelspace().query('TEXT[layer=="SMK-TEXTES"]'))
    expected = Counter((s, x, y) for c in plan["cells"] for x, y, s, _ in c["annotation"]["lines"])
    if expected - notes:
        report("DXF_ANNOTATIONS", "Nom ou surface mal placé sur le DXF.", "Missing or misplaced DXF label.")


def _stream(data):
    """Read the one ReportLab canvas, checking the final xref and the stream length."""
    tail = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*\Z", data)
    if not data.startswith(b"%PDF-") or not tail or not data.startswith(b"xref", int(tail[1])):
        raise ValueError("Missing PDF trailer")
    header, separator, rest = data.partition(b"\nstream\n")
    if not separator or len(re.findall(rb"/Type /Page\b", header)) != 1:
        raise ValueError("Expected one drawing")
    block = header.rsplit(b" obj", 1)[-1]
    size = int(re.search(rb"/Length\s+(\d+)", block)[1])
    if not rest.startswith(b"endstream", size):
        raise ValueError("Incomplete stream")
    raw = rest[:size]
    if b"/ASCII85Decode" in block:
        raw = a85decode(raw, adobe=True)
    if b"/FlateDecode" in block:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(raw, 16 * 1024 * 1024)
        if not decoder.eof or decoder.unused_data:
            raise ValueError("Invalid drawing stream")
    return header, raw.decode("latin-1")


def _pdf_text(content):
    # Rotation/translation matrices are emitted just before each text object.
    marks = Counter()
    for matrix, point, text in re.findall(
            r"\nq\n(1 0 0 1|0 1 -1 0) ([.\d-]+ [.\d-]+) cm\n[^\n]*\n"
            r"BT /F\d+ [^\n]*\nBT [^\n]*? Tm \((.*)\) Tj T\* ET", content):
        value = re.sub(r"\\([0-7]{3}|[()\\])", lambda m: chr(int(m[1], 8)) if len(m[1]) == 3 else m[1], text)
        # WinAnsi maps code 127 to the bullet glyph in the base PDF fonts.
        decoded = value.encode("latin-1").decode("cp1252").replace("\x7f", "•")
        marks[(decoded, point, matrix.startswith("0"))] += 1
    return marks


def _pdf_schedule(plan, lang, marks):
    """Bind amounts to their printed room number, even on two-column sheets."""
    def printed(x, y, value):
        return (value, fp_str(x*mm, y*mm), False) in marks

    *rows, total = _rows(plan, lang)
    compact = len(rows) > 13
    height = 100 if plan.get("level") or plan.get("courtyard") else 110
    n = (len(rows)+1)//2 if compact else len(rows)
    pitch = min(10, height/n)
    for i, (number, _, requested, drawn) in enumerate(rows):
        column, row = divmod(i, n)
        y = 227-pitch*row
        left, right = (311+49*column, 356+49*column) if compact else (311, 405)
        if not (printed(left, y, number) and printed(right-(12 if compact else 19), y, requested)
                and printed(right, y, drawn)):
            return False
    y = 225-pitch*n
    return printed(386, y, total[0]) and printed(405, y, total[1])


def _pdf(plan, data, lang, report):
    header, content = _stream(data)
    box, = re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", header)
    if (any(not isclose(float(pt)/mm, target, abs_tol=.001) for pt, target in zip(box, (420, 297)))
            or b"/Rotate 0" not in header or b"/UserUnit" in header or b"/CropBox" in header):
        report("PDF_A3", "Format ou orientation A3 incorrect.", "Wrong A3 size or orientation.")
    w, h, scale = _size(plan)

    def point(x, y):
        # The source is in model millimetres. Compare in unrounded PDF points
        # up to the numeric precision used by the ReportLab stream writer.
        return fp_str((158-w/(2*scale)+x/scale)*mm, (145-h/(2*scale)+y/scale)*mm)

    shapes = Counter(re.findall(r"^n ([.\d ml-]+(?: h)?)\n(S|B\*|f\*)$", content, re.M))
    for layer in ("cells", "walls", "partitions", "windows", "doors", "fixtures", "sanitary",
                  "stair_treads", "stair_rails", "stair_route"):
        paths = ([c["polygon"] for c in plan["cells"]] if layer == "cells"
                 else plan["geometry"].get(layer, ()))
        for pts in paths:
            fill = layer in ("walls", "partitions", "cells") or pts[0] == pts[-1]
            path = " ".join(point(*p) + (" l" if i else " m") for i, p in enumerate(pts))
            key = (path + (" h" if fill else ""), "f*" if layer == "cells" else "B*" if fill else "S")
            if not shapes[key]:
                report("PDF_" + layer.upper(), "Tracé ou échelle incohérente sur le PDF.",
                       "Missing or incorrectly scaled PDF linework.")
                break
            shapes[key] -= 1

    marks = _pdf_text(content)
    # A global scale or translation would change even numerically correct paths.
    # Only the initial identity and the per-label transforms are permitted.
    transforms = re.findall(r"^[.\d -]+ cm\b", content, re.M)
    if transforms[:1] != ["1 0 0 1 0 0 cm"] or len(transforms) != 1+sum(marks.values()):
        report("PDF_TRANSFORM", "Transformation inattendue sur la feuille.", "Unexpected sheet transformation.")
    texts = Counter()
    for (label, _, _), n in marks.items():
        texts[label] += n
    required = [f"1/{scale} · A3 · mm", "Programme" if lang == "fr" else "Schedule",
                "Esquisse préliminaire • Hors exécution" if lang == "fr" else "Preliminary sketch • Not for construction"]
    if plan.get("revision"):
        required.append(("PLAN COTÉ" if lang == "fr" else "DIMENSIONED PLAN") + " · " + cad.revision(plan))
    if Counter(required) - texts:
        report("PDF_LEGEND", "Échelle, indice ou légende incohérente.", "Wrong scale, revision or caption.")
    labels = Counter((label, point(x, y), c["annotation"]["vertical"])
                     for c in plan["cells"] for x, y, label, _ in c["annotation"]["lines"])
    if labels - marks:
        report("PDF_ANNOTATIONS", "Nom ou surface mal placé sur le PDF.", "Missing or misplaced PDF label.")
    dims = Counter(f"{abs(end-start):,.0f}".replace(",", " ") for _, start, end, _, _ in plan["dimensions"])
    if dims - texts:
        report("PDF_DIMENSIONS", "Cotes imprimées incohérentes.", "Printed dimensions do not match.")
    if not _pdf_schedule(plan, lang, marks):
        report("PDF_SCHEDULE", "Tableau des surfaces incohérent.", "Incorrect area schedule.")
