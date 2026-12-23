"""Printable French minutes generated only from a saved visit snapshot."""
from html import escape
from fastapi import HTTPException
from site_photos import annotated
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, Image, KeepTogether


def render(mid, report, *, invariant=None):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, invariant=invariant, title="SMK | PV de chantier", author="Studio Madaji Khaoula",
                            leftMargin=40, rightMargin=40, topMargin=72, bottomMargin=62)
    story = []
    wine, gold, ink = "#451119", "#94632F", "#332D2C"
    status = "VALIDÉ EN INTERNE" if report["final"] else "BROUILLON"
    phases = report.get("specialties", [])
    if any(not item.get("approved_at") for item in phases):
        if report["final"]:
            raise HTTPException(409, "Checklist non validée")
        status = "BROUILLON · à valider par Khaoula"
    photos = report.get("photos", [])

    def photo_refs(target):
        ids = [str(i) for i, photo in enumerate(photos, 1) if photo["target"] == target]
        if ids:
            line("Photos en annexe : " + ", ".join(ids), 9, gold)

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
    for template in phases:
        review = template.get("approved_at")
        tag = ("Validée par Khaoula le " + review[:10]) if review else "Brouillon à valider par Khaoula"
        line(template["title"] + " · " + tag + " · " + template["version"][:10], 9, wine, True)
    if report["prior"]:
        heading("Suivi des réserves antérieures")
        for key, item in report["prior"].items():
            follow = report["follow"][key]
            line(item["date"] + " · " + item["label"] + " · " + ("Déjà levée dans un autre PV" if item.get("closed_elsewhere") else "Levée" if follow["closed"] else "Ouverte"), 10, wine, True)
            line(item["note"] + " / " + item["assignee"] + " / " + item["due"])
            line("Vérification : " + (follow["note"] or "—"))
            photo_refs(key)
    labels = {"": "À vérifier", "ok": "Vérifié", "issue": "Réserve", "na": "Sans objet", "unverified": "Non vérifié"}
    for phase, title in [("before", "01   Avant la visite"), ("during", "02   Sur le chantier"), ("special", "Contrôles par phase"), ("after", "03   Après la visite")]:
        if phase == "special" and not phases:
            continue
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
            photo_refs(key)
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
    if photos:
        from reportlab.platypus import PageBreak
        story.append(PageBreak())
        heading("Annexe photographique")
        captions = {key: title for _, key, title, _ in report["points"]}
        captions.update({k: "Suivi du " + v["date"] + " · " + v["label"] for k, v in report["prior"].items()})
        for i, photo in enumerate(photos, 1):
            photo_buf, w, height = annotated(photo)
            scale = min(480 / w, 265 / height)
            group = len(story)
            line("Photo " + str(i) + " · " + captions[photo["target"]], 11, wine, True)
            story.append(Image(photo_buf, width=w * scale, height=height * scale))
            story.append(Spacer(1, 5))
            line(photo["caption"], 10)
            line("Référence image " + photo["digest"][:16], 8, gold)
            story.append(Spacer(1, 6))
            story[group:] = [KeepTogether(story[group:])]
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
