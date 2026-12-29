"""Sheet-to-review pipeline, called only inside the bounded PDF worker."""

import json

from sheet_dimensions import Layout, overlay
from sheet_geometry import checks, metric, recognise
from sheet_reader import PT, SCALES, SheetError, infer_scale, load


def analyse(data, scale="auto"):
    if scale != "auto" and scale not in {str(n) for n in SCALES}:
        raise SheetError("Échelle non prise en charge.")
    reader, paths, words, _ = load(data)
    inferred, votes, mixed = infer_scale(paths, words)
    chosen = None if scale == "auto" else int(scale)
    used = inferred or chosen
    source = "dimensions" if inferred else ("manual" if chosen else "unknown")
    issues = []
    report = dict(
        ready=False,
        scale=used,
        scale_source=source,
        scale_matches=votes,
        issues=issues,
        views=[],
        dimensions=0,
    )

    def stop(reason):
        issues.append(dict(severity="error", message=reason))
        return reader, report, []

    if not paths:
        return stop(
            "Aucun tracé vectoriel exploitable. Fournissez un export CAO vectoriel d’un seul feuillet."
        )
    if mixed:
        report.update(scale=None, scale_source="unknown")
        return stop("Plusieurs échelles concordent avec les cotes. Isolez une seule échelle sur la feuille.")
    if inferred and chosen and inferred != chosen:
        return stop(
            f"Les cotes indiquent une échelle 1/{inferred}, différente du 1/{chosen} choisi. Contrôlez la sortie d’impression."
        )
    if not used:
        return stop(
            "Échelle non établie. Choisissez manuellement une échelle vérifiée sur deux longueurs connues."
        )
    if inferred:
        issues.append(
            dict(
                severity="info",
                message=f"{votes} repères de cotation concordent avec le 1/{used}. Contrôler deux distances sur chaque vue.",
            )
        )
    else:
        issues.append(
            dict(
                severity="warning",
                message="Échelle manuelle. Aucune confirmation automatique suffisante par les cotes du dessin.",
            )
        )
    paths, words = metric(paths, words, used)
    views = recognise(paths, words)
    page = reader.pages[0]
    ratio = used / (1000 * PT)
    layout = Layout(
        float(page.mediabox.width) * ratio, float(page.mediabox.height) * ratio, paths, words, data
    )
    if not any(v.kind == "floor" for v in views):
        return stop(
            "Aucun niveau avec murs et titre exploitable (PLAN RDC ou PLAN 1er ÉTAGE). Vérifiez les calques et la position des titres sous le dessin."
        )
    issues.extend(checks(views))
    if any(v.kind in ("facade", "section") for v in views):
        issues.append(
            dict(
                severity="info",
                message="En élévation et en coupe, les étendues du dessin peuvent inclure les fondations ou débords. Vérifier les hauteurs.",
            )
        )
    if used > 125:
        issues.append(
            dict(
                severity="warning",
                message="Tirage réduit. Examinez les cotes en zoomant ou imprimez une copie agrandie après contrôle de l’échelle.",
            )
        )
    for view in views:
        report["views"].append(view.summary(layout.add(view)))
    if not any(v["kind"] == "floor" and v["dimensions"] for v in report["views"]):
        return stop("Les faces repérées ne permettent pas de placer une cote de niveau suffisamment dégagée.")
    skipped = [v["label"] for v in report["views"] if v["kind"] == "floor" and not v["dimensions"]]
    if skipped:
        issues.append(
            dict(
                severity="warning",
                message="Aucune nouvelle cote sur "
                + ", ".join(skipped)
                + ". Vérifier les murs obliques et les cotes déjà présentes.",
            )
        )
    if any(v.slab_rows for v in views):
        issues.append(
            dict(
                severity="info",
                message="Les cotes en coupe suivent les horizontales de dalle repérées. Vérifier les faces finies avant toute utilisation.",
            )
        )
    report.update(ready=True, dimensions=len(layout.used))
    return reader, report, layout.used


def process(data, scale, action, confirmed):
    if action == "pdf" and (not confirmed or scale == "auto"):
        raise SheetError("Confirmez une échelle numérique avant la cotation.")
    reader, report, marks = analyse(data, scale)
    if action == "review":
        return json.dumps(report, ensure_ascii=False).encode("utf8")
    if action == "checklist":
        from sheet_checklist import pdf

        return pdf(report)
    if action != "pdf" or not report["ready"]:
        raise SheetError(
            next((i["message"] for i in report["issues"] if i["severity"] == "error"), "Cotation bloquée.")
        )
    return overlay(reader, report["scale"], marks)
