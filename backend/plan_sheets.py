"""Approved geometry only. Styled views never enter a study token or history."""
from io import BytesIO
import json

from shapely.errors import GEOSException

import studio_sheets as sheets


def _prepare(plan, lang):
    if plan.get("kind") == "studio" and "objects" not in plan and "openings" not in plan:
        # Recreate only the symbol metadata of the old four-room studio.
        # Never transfer symbols onto a different wall, opening or fixture.
        from studio_plan import generate
        rooms = [dict(name=c["name"], count=1, group=c["group"], area=c["requested"])
                 for c in plan["cells"]]
        reference = generate(rooms, plan["envelope"], lang, sheet_metadata=True)
        for field in ("cells","dimensions","geometry","width","depth"):
            if json.dumps(plan[field], sort_keys=True) != json.dumps(reference[field], sort_keys=True):
                raise ValueError("Studio differs from the legacy model")
        return dict(plan, objects=reference["objects"], openings=reference["openings"])
    return plan


def _supported(plan):
    return (sheets.supports(plan)
            and isinstance(plan.get("objects"), list)
            and isinstance(plan.get("openings"), list))


def previews(plan, lang):
    """Send both or neither. A partial preview must not select the wrong export."""
    try:
        plan = _prepare(plan, lang)
        if not _supported(plan):
            return None
        return {style: sheets.svg(plan, lang, style) for style in sheets.STYLES}
    except (KeyError, IndexError, ValueError, TypeError, ArithmeticError, GEOSException):
        # Historical models can lack the details needed for styled sheets.
        return None


def _png(raw):
    # Use the exact PDF for the raster view. Share the existing PDFium mutex.
    from building_exchange import _PDF_LOCK, pdfium
    data = BytesIO()
    with _PDF_LOCK, pdfium.PdfDocument(raw) as doc:
        page = doc[0]
        bitmap = page.render(scale=2)
        try:
            bitmap.to_pil().save(data, format="PNG", dpi=(144, 144))
        finally:
            bitmap.close()
            page.close()
    return data.getvalue()


def export(plan, lang, style, fmt):
    if style not in sheets.STYLES or fmt not in ("pdf", "dxf", "png"):
        raise ValueError("Unsupported drawing or sheet format")
    try:
        plan = _prepare(plan, lang)
        if not _supported(plan):
            raise ValueError("Cannot draw this study")
        if fmt == "dxf":
            import studio_cad
            return studio_cad.dxf(plan, lang, style)
        raw = sheets.pdf(plan, lang, style)
        return raw if fmt == "pdf" else _png(raw)
    except (KeyError, IndexError, TypeError, ArithmeticError, GEOSException) as exc:
        raise ValueError("Incomplete sheet model") from exc


def dossier(floors, lang):
    """Two or three approved floors. Furnished plans first, dimensions second."""
    from level_review import validate_stack
    from building_exchange import _merge
    if len(floors) not in (2, 3):
        raise ValueError("Expected a two or three storey study")
    validate_stack(floors)
    return _merge([export(plan, lang, style, "pdf")
                   for style in sheets.STYLES for plan in floors])
