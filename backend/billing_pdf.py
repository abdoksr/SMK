"""French PDF quotes and invoices built from the Finance service's own totals.

SMK_STUDIO_ADDRESS and SMK_STUDIO_ICE are optional issuer information. Keep a
visible notice on incomplete documents. Do not add default tax or payment terms.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
from html import escape
from io import BytesIO
import os
from pathlib import Path
import re

from fastapi import HTTPException
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table

from config import COMPANY_NAME
from money import money


WINE = colors.HexColor("#451119")
GOLD = colors.HexColor("#94632F")
INK = colors.HexColor("#302727")
MUTED = colors.HexColor("#68605B")
RULE = colors.HexColor("#DED4C6")
PAPER = colors.HexColor("#F9F6EF")
WIDTH, HEIGHT = A4
EDGE = 44
BODY = WIDTH - 2 * EDGE
LOGO = Path(__file__).with_name("logo-smk.png")
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
REGULAR, BOLD, DISPLAY = "Helvetica", "Helvetica-Bold", "Times-Roman"
# The Docker image ships DejaVu. Keep a portable fallback for local previews.
if (FONT_DIR / "DejaVuSans.ttf").is_file() and (FONT_DIR / "DejaVuSans-Bold.ttf").is_file():
    REGULAR, BOLD = "SMKText", "SMKStrong"
    pdfmetrics.registerFont(TTFont(REGULAR, str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont(BOLD, str(FONT_DIR / "DejaVuSans-Bold.ttf")))
if (FONT_DIR / "DejaVuSerif.ttf").is_file():
    DISPLAY = "SMKSerif"
    pdfmetrics.registerFont(TTFont(DISPLAY, str(FONT_DIR / "DejaVuSerif.ttf")))


def _text(value):
    content = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(value or "").replace("\r\n", "\n").replace("\r", "\n"))
    if len(content) > 20000 or content.count("\n") > 500:
        raise HTTPException(422, "Texte trop long pour le PDF. Raccourcissez la fiche.")
    return content.strip()


def _number(value):
    try:
        number = Decimal(str(value))
        if (not number.is_finite() or number.as_tuple().exponent < -32
                or number.adjusted() >= 18 or len(number.as_tuple().digits) > 34):
            raise ValueError
        return number
    except (ValueError, InvalidOperation):
        raise HTTPException(422, "Montant ou taux illisible. Vérifiez la pièce.") from None


def _money(value):
    return f"{money(_number(value)):,.2f}".replace(",", " ").replace(".", ",") + " DH"


def _date(value):
    try:
        return date.fromisoformat(str(value)).strftime("%d/%m/%Y")
    except ValueError:
        raise HTTPException(422, "Vérifiez les dates de la pièce.") from None


def _paragraph(value, size=10, color=INK, font=REGULAR, *, right=False):
    style = ParagraphStyle("SMK", fontName=font, fontSize=size, leading=size * 1.42,
                           textColor=color, spaceAfter=3, splitLongWords=True,
                           alignment=TA_RIGHT if right else 0)
    return Paragraph(escape(_text(value)).replace("\n", "<br/>"), style)


def _label(text):
    return _paragraph(text.upper(), 8, GOLD, BOLD)


def _frame(title, reference):
    # Palette transparency in the source logo requires RGBA for ReportLab's mask.
    with Image.open(LOGO) as source:
        logo = ImageReader(source.convert("RGBA"))

    def draw(canvas, _doc):
        canvas.saveState()
        canvas.setFillColor(WINE)
        canvas.rect(EDGE, HEIGHT - 96, 90, 63, fill=1, stroke=0)
        canvas.drawImage(logo, EDGE + 9, HEIGHT - 86, 72, 44, mask="auto", preserveAspectRatio=True)
        canvas.setFont(DISPLAY, 15)
        canvas.drawString(EDGE + 104, HEIGHT - 60, COMPANY_NAME)
        canvas.setFont(REGULAR, 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(EDGE + 104, HEIGHT - 76, "Architecture  /  Urbanisme  /  Design intérieur")
        canvas.setFillColor(WINE)
        canvas.setFont(DISPLAY, 29)
        canvas.drawRightString(WIDTH - EDGE, HEIGHT - 62, title)
        canvas.setFont(BOLD, 10)
        canvas.setFillColor(GOLD)
        canvas.drawRightString(WIDTH - EDGE, HEIGHT - 82, reference)
        canvas.setStrokeColor(RULE)
        canvas.line(EDGE, HEIGHT - 115, WIDTH - EDGE, HEIGHT - 115)
        canvas.line(EDGE, 56, WIDTH - EDGE, 56)
        canvas.setFont(REGULAR, 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(EDGE, 36, COMPANY_NAME + "   /   " + title + " " + reference)
        canvas.drawRightString(WIDTH - EDGE, 36, "Page " + str(canvas.getPageNumber()))
        canvas.restoreState()
    return draw


def _columns(columns):
    """Small fixed metadata only. Long editable fields flow outside tables."""
    width = BODY / len(columns)
    return Table([[[_label(key), _paragraph(value, 10, WINE, BOLD)] for key, value in columns]],
                 colWidths=[width] * len(columns),
                 style=[("BACKGROUND", (0, 0), (-1, -1), PAPER),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 12),
                        ("TOPPADDING", (0, 0), (-1, -1), 10),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 10)])


def _amounts(doc, invoice):
    rate = format(_number(doc.get("tva_pct")).normalize(), "f").replace(".", ",")
    entries = [("Montant HT", doc.get("montant_ht")), (f"TVA ({rate} %)", doc.get("montant_tva")),
               ("Total TTC", doc.get("montant_ttc"))]
    if invoice and doc.get("montant_encaisse") is not None and doc.get("solde_du") is not None:
        balance = _number(doc["solde_du"])
        entries.extend([("Déjà encaissé", doc["montant_encaisse"]),
                        ("Reste à payer" if balance >= 0 else "Trop-perçu", abs(balance))])
    rows = []
    for index, (label, value) in enumerate(entries):
        total = index == 2
        shade = colors.white if total else WINE
        font = BOLD if total or index == 4 else REGULAR
        size = 12 if total else 10
        rows.append([_paragraph(label, size, shade, font), _paragraph(_money(value), size, shade, font, right=True)])
    return Table(rows, colWidths=[BODY * .44, BODY * .56], style=[
        ("LINEABOVE", (0, 0), (-1, 1), .5, RULE),
        ("LINEBELOW", (0, 3), (-1, -1), .5, RULE),
        ("BACKGROUND", (0, 2), (-1, 2), WINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ])


def render(kind, doc, client, project):
    """Return an A4 document. All amounts come from the same source as the UI."""
    title = {"devis": "Devis", "factures": "Facture"}[kind]
    invoice = kind == "factures"
    ref = _text(doc.get("numero"))
    if not ref or "\n" in ref or pdfmetrics.stringWidth(ref, BOLD, 10) > 155:
        raise HTTPException(422, "Vérifiez le numéro de la pièce.")
    buf = BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, title=f"{title} {ref}", author=COMPANY_NAME,
                            leftMargin=EDGE - 6, rightMargin=EDGE - 6, topMargin=127, bottomMargin=70)
    meta = [("Date d’émission", _date(doc.get("date_emission" if invoice else "date")))]
    if invoice and doc.get("date_echeance"):
        meta.append(("Échéance", _date(doc["date_echeance"])))
    if invoice and doc.get("devis_numero"):
        source = _text(doc["devis_numero"])
        if len(source) > 64 or "\n" in source:
            raise HTTPException(422, "Vérifiez le numéro du devis lié.")
        meta.append(("Devis d’origine", source))
    if not invoice:
        meta.append(("Devise", "Dirham marocain (MAD)"))
    story = [_columns(meta), Spacer(1, 18)]

    issuer = doc.get("emetteur") or {}
    address = _text(issuer.get("adresse", os.getenv("SMK_STUDIO_ADDRESS")))
    ice = _text(issuer.get("ice", os.getenv("SMK_STUDIO_ICE")))
    sender = [COMPANY_NAME, address, f"ICE {ice}" if ice else ""]
    recipient = [_text(client.get(k)) for k in ("raison_sociale", "adresse", "ville")]
    recipient[0] = recipient[0] or "Client non renseigné"
    if client.get("ice"):
        recipient.append("ICE " + _text(client["ice"]))

    def party(label, fields, missing=False):
        content = [_label(label), _paragraph(fields[0], 11, WINE, BOLD)]
        content.extend(_paragraph(field, 9, MUTED) for field in fields[1:] if field)
        if missing:
            content.append(_paragraph("Coordonnées du studio à compléter", 9, GOLD))
        return content

    parties = [party("Émetteur", sender, not (address and ice)), party("Client", recipient)]
    # A table row cannot be split across pages. Fall back to flowing paragraphs
    # for unusually long client names, addresses and historic imports.
    if all(sum(len(v) + v.count("\n") * 40 for v in fields) <= 300 for fields in (sender, recipient)):
        story.append(Table([parties], colWidths=[BODY / 2] * 2, style=[
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 15)]))
    else:
        story.extend(parties[0] + [Spacer(1, 8), CondPageBreak(58)] + parties[1])
    story.append(Spacer(1, 18))
    if project.get("nom"):
        story.extend([CondPageBreak(58), _label("Projet"), _paragraph(project["nom"], 15, WINE, BOLD), Spacer(1, 7)])
    if invoice and doc.get("type_facture"):
        story.extend([CondPageBreak(58), _label("Type de facture"), _paragraph(doc["type_facture"]), Spacer(1, 7)])
    if doc.get("objet"):
        story.extend([CondPageBreak(58), _label("Objet"), _paragraph(doc["objet"], 10)])
    story.append(KeepTogether([Spacer(1, 16), _amounts(doc, invoice)]))
    frame = _frame(title, ref)
    pdf.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
