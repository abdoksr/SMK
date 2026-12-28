"""Synthetic end-to-end regulation controls. No local thresholds embedded in SMK."""

from io import BytesIO
import secrets
from reportlab.pdfgen.canvas import Canvas

import guide_service as gs


def local_pdf(lines):
    out = BytesIO()
    pdf = Canvas(out)
    for i, row in enumerate(lines):
        pdf.drawString(40, 740 - 20 * i, row)
    pdf.save()
    return out.getvalue()


def plot():
    return dict(
        city="Marrakech",
        zone="Z-test",
        lot="42",
        phase="A",
        usage="R+2",
        note="Simulation de note",
        reference="Plan fictif, page 1",
    )


def form(hint, field, **kwargs):
    data = dict(
        proof=hint["local"]["proof"],
        plot=plot(),
        edition="Exercice fictif 2026",
        target=field,
        checked=True,
        readback=hint["value"],
    )
    return gs.LinkClause(**dict(data, **kwargs))


def brief(balanced, **context):
    return gs.Review(
        text="Maison marocaine R+2 à Marrakech, terrain 8 × 10 m, façade sur rue de 8 m, "
        "cour 3 × 4 m au fond à droite, séjour moderne, entrée protégée, cuisine fermée, 2 chambres.",
        answers=[dict(key="use", value="home"), dict(key="section", value="yes")],
        territory=dict(plot(), **context),
        balanced=balanced,
    )


def documents():
    # The two fictitious sources deliberately disagree on the same minimum.
    for limit in ("12", "12,001"):
        yield local_pdf(
            [
                "Commune : Marrakech",
                "Zone : Z-test",
                "Article 8",
                f"Cour minimale de {limit} m².",
                "Hauteur maximale 15 m.",
                "Emprise maximale 85 %.",
                "Recul minimal 3 m.",
            ]
        )


def example():
    key = secrets.token_hex(32)
    scope = dict(owner_id="test", project_id="synthetic")
    links = []
    for data in documents():
        result = gs.read_regulation(data, 1, 1, "fra", key, scope)
        hints = result["pages"][0]["prescriptions"]
        links.append(
            {
                h["field"]: gs.link_clause(form(h, h["local"]["targets"][0]), key, scope)["receipt"]
                for h in hints
                if h.get("local")
            }
        )
    return key, scope, links


def exercise():
    key, scope, (a, b) = example()
    cases = {
        "exact": [a["court"], a["height"], a["coverage"]],
        "below": [b["court"]],
        "conflict": [a["court"], b["court"]],
    }
    for balanced in (False, True):
        for case, tokens in cases.items():
            review, plans = gs.evaluate(brief(balanced, local_rules=tokens), key, scope)
            rows = [r for r in review["regulation"]["checks"] if r["code"].startswith("local_")]
            measured = sum(r["status"] == "checked" for r in rows)
            warnings = sum(r["blocking"] for r in rows)
            anchored = all(
                len(r["evidence"]["fingerprint"]) == 64
                and r["evidence"]["line"] >= 4
                and r["evidence"]["page"] == 1
                for r in rows
            )
            goal = {"exact": (3, 9, 0), "below": (0, 0, 3), "conflict": (0, 0, 2)}
            passed = (
                anchored
                and (len(plans), measured, warnings) == goal[case]
                and bool(review.get("token")) == bool(plans)
            )
            yield dict(
                mode="balanced" if balanced else "standard",
                case=case,
                passed=passed,
                alternatives=len(plans),
                compared=measured,
                warnings=warnings,
                trace=anchored,
            )


if __name__ == "__main__":
    import json

    runs = list(exercise())
    print(json.dumps(runs, indent=2))
    if not all(row["passed"] for row in runs):
        raise SystemExit(1)
