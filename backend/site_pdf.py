"""Printable French minutes generated only from a saved visit snapshot."""
from html import escape
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table


def render(mid, report):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title="SMK | PV de chantier", author="Studio Madaji Khaoula",
                            leftMargin=40, rightMargin=40, topMargin=72, bottomMargin=62)
    story = []
    wine, gold, ink = "#451119", "#94632F", "#332D2C"
    status = "VALIDÉ EN INTERNE" if report["final"] else "BROUILLON"
    ref = "PV-" + mid[:8].upper() + " / V" + str(report["revision"])

    def frame(canvas, _doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(wine))
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(46, 796, "SMK    /    Studio Madaji Khaoula")
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawRightString(549, 796, status)
        canvas.setStrokeColor(colors.HexColor(gold))
        canvas.line(46, 782, 549, 782)
        canvas.line(46, 48, 549, 48)
        canvas.setFont("Helvetica", 9)
        canvas.drawString(46, 32, ref + "    |    " + report["saved_at"][:16].replace("T", " ") + " UTC")
        canvas.drawRightString(549, 32, "Page " + str(canvas.getPageNumber()))
        canvas.restoreState()

    def line(value, size=10, color=ink, bold=False, keep=False):
        if value:
            style = ParagraphStyle("smk", fontName="Helvetica-Bold" if bold else "Helvetica",
                                   fontSize=size, leading=size + 4, textColor=colors.HexColor(color),
                                   spaceAfter=5, keepWithNext=keep)
            story.append(Paragraph(escape(str(value)).replace("\n", "<br/>"), style))

    def heading(text):
        story.append(Spacer(1, 8))
        line(text, 13, wine, True, True)

    h = report["header"]
    line("Procès-verbal de chantier", 20, wine, True)
    line(" · ".join(filter(None, [h["reference"], h["project"], h["title"]])), 13, gold, True)
    line("  |  ".join(filter(None, [h["date"], h["time"], h["location"], report["phase"]])))
    line("Rédaction : " + report["author"] + "   /   Chargé de mission : " + (h["lead"] or "—"))
    line("Présents : " + (report["participants"] or "—"))
    line("Synthèse : " + (report["summary"] or "—"))
    if report["prior"]:
        heading("Suivi des réserves antérieures")
        for key, item in report["prior"].items():
            follow = report["follow"][key]
            line(item["date"] + " · " + item["label"] + " · " + ("Levée" if follow["closed"] else "Ouverte"), 10, wine, True)
            line(item["note"] + " / " + item["assignee"] + " / " + item["due"])
            line("Vérification : " + (follow["note"] or "—"))
    labels = {"": "À vérifier", "ok": "Vérifié", "issue": "Réserve", "na": "Sans objet", "unverified": "Non vérifié"}
    for phase, title in [("before", "01   Avant la visite"), ("during", "02   Sur le chantier"), ("after", "03   Après la visite")]:
        heading(title)
        for section, key, caption, _ in report["points"]:
            if section != phase:
                continue
            check = report["checks"][key]
            issue = check["result"] == "issue"
            line(labels[check["result"]] + "   /   " + caption, 10, gold if issue else ink, True, bool(check["note"]))
            line(check["note"])
            if issue:
                line("Responsable : " + check["assignee"] + "   /   Échéance : " + check["due"], 10, wine)
    if h["notes"] or h["decisions"] or h["actions"]:
        heading("Notes, décisions et actions")
        line(h["notes"])
        line(h["decisions"])
        for action in h["actions"]:
            line("• " + action)
    heading("Suite de la mission")
    line("Prochaine visite : " + (report["next_date"] or "À convenir"))
    story.append(Table([["Visa de l’architecte", "Visa des intervenants"]], colWidths=[250, 250],
                        rowHeights=[56], style=[("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor(wine)),
                        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                        ("LINEABOVE", (0, 0), (-1, 0), 0.5, colors.HexColor(gold))]))
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
