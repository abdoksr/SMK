"""Printable review of a measured sheet. No drawings or project records are stored."""

from io import BytesIO
from math import isfinite
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    LongTable,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

INK, WINE, GREEN, GOLD, MUTED = "#342E2D", "#561F2E", "#285C56", "#895428", "#645F59"
EDGE, TINT = "#DCD2C6", "#F8F5EF"
MARGIN = 17 * mm
WIDTH = A4[0] - 2 * MARGIN
SOURCES = {"dimensions": "d’après les cotes imprimées", "manual": "saisie manuelle"}
KINDS = {
    "floor": "Niveau",
    "roof": "Toiture",
    "foundation": "Fondations",
    "section": "Coupe",
    "facade": "Façade",
}
SEVERITIES = {"error": ("Blocage", WINE), "warning": ("À vérifier", GOLD), "info": ("Indication", GREEN)}
CHECKS = (
    (
        "Terrain et implantation",
        "Vérifier les limites, l’alignement sur rue, les retraits, la cour et l’orientation sur le plan d’impact et le relevé du terrain.",
    ),
    (
        "Échelle et cotes",
        "Mesurer deux longueurs connues dans des directions différentes sur chaque vue. Distinguer dimensions entre murs et dimensions hors tout.",
    ),
    (
        "Plans et fondations",
        "Superposer les niveaux. Repérer les décalages de murs et d’appuis, les saillies et les vides. Transmettre les écarts de structure au bureau d’études.",
    ),
    (
        "Pièces et circulations",
        "Recalculer les surfaces utiles. Vérifier le passage libre des portes, le débattement des vantaux et les accès à l’escalier et à la terrasse.",
    ),
    (
        "Façades et baies",
        "Reporter chaque porte et fenêtre sur la façade correspondante. Vérifier les distances aux angles, les appuis et les ouvertures sur cour.",
    ),
    (
        "Coupes et hauteurs",
        "Fixer un même repère de départ. Comparer les altitudes, les hauteurs libres, les dalles, les trémies et le sommet de toiture.",
    ),
    (
        "Prescriptions du projet",
        "Identifier les documents applicables à la parcelle. Consigner leurs références, les points en attente et les éventuels écarts.",
    ),
    (
        "Planche finale",
        "Vérifier le cartouche, les indices de révision et la lisibilité à l’impression. Contrôler la liste des pièces avec l’architecte avant toute transmission.",
    ),
)


def _text(value, size=10, font="Helvetica", color=INK, heading=False, align=0):
    # A label may contain PDF text. Do not let Paragraph interpret it as markup.
    clean = escape(" ".join(str(value).split()))
    return Paragraph(
        clean,
        ParagraphStyle(
            "sheet",
            fontName=font,
            fontSize=size,
            leading=size * 1.34,
            textColor=HexColor(color),
            alignment=align,
            spaceBefore=10 if heading else 0,
            spaceAfter=6 if heading else 0,
            keepWithNext=heading,
        ),
    )


def _header(page, doc):
    left, right, top = MARGIN, A4[0] - MARGIN, A4[1] - MARGIN
    page.setFont("Helvetica-Bold", 9)
    page.setFillColor(HexColor(WINE))
    page.drawString(left, top, "SMK     /     STUDIO MADAJI KHAOULA")
    page.drawRightString(right, top, "ASSISTANT PLANS")
    page.setStrokeColor(HexColor(EDGE))
    page.line(left, top - 10, right, top - 10)
    page.line(left, MARGIN, right, MARGIN)
    page.setFont("Helvetica", 9)
    page.drawString(left, MARGIN - 15, "Document de travail     /     Hors dépôt et exécution")
    page.drawRightString(right, MARGIN - 15, f"{doc.page:02d}")


def _span(view):
    try:
        values = [float(view[key]) for key in ("width_m", "depth_m")]
    except (KeyError, TypeError, ValueError):
        return "—"
    if not all(isfinite(x) and x > 0 for x in values):
        return "—"
    return " × ".join(f"{x:.2f}".replace(".", ",") for x in values)


def _inventory(views):
    rows = [["Vue", "Étendue (m)", "Murs", "Portes", "Fenêtres", "Cotes"]]
    for view in views:
        title = view.get("label") or KINDS.get(view.get("kind"), "Vue")
        rows.append(
            [_text(title, 9.5), _span(view)]
            + [
                str(view[k]) if view.get(k) is not None else "—"
                for k in ("walls", "doors", "windows", "dimensions")
            ]
        )
    return LongTable(
        rows,
        colWidths=[n * mm for n in (62, 37, 17, 18, 23, 19)],
        repeatRows=1,
        splitInRow=1,
        style=TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), TINT),
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
                ("TEXTCOLOR", (0, 0), (-1, 0), GREEN),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, EDGE),
            ]
        ),
    )


def _manual():
    rows = []
    for label, instruction in CHECKS:
        box = Drawing(12, 12)
        box.add(Rect(0, 0, 10, 10, fillColor=None, strokeColor=HexColor(GREEN)))
        rows.append(
            [box, [_text(label, 10.5, "Helvetica-Bold", GREEN), Spacer(1, 2), _text(instruction, 10)]]
        )
    return Table(
        rows,
        colWidths=[24, WIDTH - 24],
        style=TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, EDGE),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        ),
    )


def pdf(report):
    """Build a French A4 worksheet from the server-side review, including blocked cases."""
    output = BytesIO()
    doc = BaseDocTemplate(
        output,
        pagesize=A4,
        title="SMK | Relecture de la planche",
        author="Studio Madaji Khaoula",
        invariant=1,
    )
    doc.addPageTemplates(
        PageTemplate(
            id="review",
            onPage=_header,
            frames=[
                Frame(
                    MARGIN,
                    MARGIN + 10,
                    WIDTH,
                    A4[1] - 2 * MARGIN - 32,
                    leftPadding=0,
                    rightPadding=0,
                    topPadding=0,
                    bottomPadding=0,
                )
            ],
        )
    )
    views = report.get("views", [])
    scale = report.get("scale")
    origin = SOURCES.get(report.get("scale_source"), "origine à confirmer")
    factor = f"1/{scale}  ·  {origin}" if scale else "à déterminer"
    status = "Cotation proposée" if report.get("ready") else "Cotation en attente"
    count = report.get("dimensions", 0)
    story = [
        _text("Relecture de la planche", 25, "Times-Roman", WINE),
        _text(f"{status}     /     Échelle {factor}", 11, "Helvetica-Bold", GREEN, True),
        _text(
            f"{len(views)} vue{'s' if len(views) != 1 else ''}     ·     {count} cote{'s' if count != 1 else ''}",
            10,
            color=MUTED,
        ),
    ]
    if views:
        story.extend(
            [
                _text("Relevé automatique", 15, "Times-Roman", WINE, True),
                _inventory(views),
                Spacer(1, 8),
                _text(
                    "Les étendues sont des projections du dessin. Les murs, vantaux et fenêtres sont estimés à partir des tracés. "
                    "Un zéro ne prouve pas l’absence d’un élément. Les cotes ajoutées sont en bleu et en mètres.",
                    9,
                    color=MUTED,
                ),
            ]
        )
    else:
        story.append(_text("Aucune vue identifiée. Vérifier le PDF source et l’échelle.", 10, color=GOLD))
    story.append(_text("Observations du moteur", 15, "Times-Roman", WINE, True))
    for issue in report.get("issues", []):
        name, color = SEVERITIES.get(issue.get("severity"), SEVERITIES["info"])
        message = escape(" ".join(str(issue["message"]).split()))
        story.append(
            Paragraph(
                f'<font color="{color}"><b>{name}</b></font>   ·   {message}',
                ParagraphStyle(
                    "notice",
                    fontName="Helvetica",
                    fontSize=9.5,
                    leading=12.3,
                    textColor=HexColor(INK),
                    spaceAfter=6,
                ),
            )
        )
    if not report.get("issues"):
        story.append(_text("Aucun écart signalé par les contrôles automatiques réalisés.", 10))
    story.extend(
        [
            Spacer(1, 6),
            _text(
                "Cette analyse ne vaut ni validation architecturale ni attestation de conformité.",
                10,
                color=WINE,
            ),
            PageBreak(),
            _text("Avant la demande d’autorisation", 24, "Times-Roman", WINE),
            _text("Contrôles manuels de l’architecte", 11, "Helvetica-Bold", GREEN, True),
            _text(
                "Cocher chaque point après vérification sur les pièces du projet. Noter les écarts à reprendre ci-dessous.",
                10,
                color=MUTED,
            ),
            _manual(),
            _text("Écarts et décisions à reporter sur la planche", 13, "Times-Roman", WINE, True),
            Table(
                [[""]] * 3,
                colWidths=[WIDTH],
                rowHeights=19,
                style=[("LINEBELOW", (0, 0), (-1, -1), 0.4, EDGE)],
            ),
        ]
    )
    doc.build(story)
    return output.getvalue()
