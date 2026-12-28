"""Synthetic parcel cross-checks through the real PDF, guide and drawing flows."""
from copy import deepcopy
import secrets

from fastapi import HTTPException
import guide_service as gs
from verify_local18 import brief, form, local_pdf, plot


def parcel():
    return dict(plot(), zone="B2", reference="Essai fictif 11, p. 1")


def review():
    return dict(plan="other", act="Essai 11", approved_on="2025-01-01", note_date="2025-02-03",
                checked_on="2026-01-04", note_zone="B2", note_lot="42", confirmed=True)


def page(minimum="12", extra=()):
    # Every threshold in these examples is invented, irrespective of city.
    return local_pdf([
        "Commune : Marrakech", "Article 7",
        "Zone | Hauteur maximale (m) | Emprise maximale (%) | Surface minimale de cour (m²)",
        "B1 | 10 | 60 | 20",
        f"B2 | 15 | 85 | {minimum}",
        *extra,
    ])


def exercise():
    secret, scope = secrets.token_hex(32), dict(owner_id="test", project_id="simulated")
    def read(raw):
        return gs.read_regulation(raw, 1, 1, "fra", secret, scope)["pages"][0]

    selected = []
    for cap in ("12", "12,001"):
        grid = read(page(cap)).get("zone_rows", [])
        rows = [r for r in grid if r.get("local") and r["zone"] == "B2"]
        receipts = []
        for hint in rows:
            f = form(hint, hint["target"], plot=parcel(), zoning=review())
            receipts.append(gs.link_clause(f, secret, scope)["receipt"])
        selected.append(receipts)
    exception = read(page(extra=["Sauf en secteur particulier."]))
    no_exception_link = bool(exception.get("link_cautions")) and not any(
        r.get("local") for k in ("zone_rows", "prescriptions") for r in exception.get(k, [])
    )
    for b in (False, True):
        mode = "balanced" if b else "standard"
        for i, receipts in enumerate(selected):
            case = "strict" if i else "exact"
            payload = brief(b, **deepcopy(parcel()), zoning=review(), local_rules=receipts)
            report, choices = gs.evaluate(payload, secret, scope)
            rows = [c for c in report["regulation"]["checks"] if c["code"].startswith("local_")]
            checked = sum(r["status"] == "checked" for r in rows)
            blocked = sum(r["blocking"] for r in rows)
            anchored = len(rows) == 9 and all(
                c["evidence"]["table"]["zone"] == "B2" and c["evidence"]["line"] == 5
                and c["evidence"]["zoning"]["note_lot"] == "42" for c in rows
            )
            passed = anchored and (len(choices), checked, blocked, bool(report.get("token"))) == (
                (0, 6, 3, False) if i else (3, 9, 0, True)
            )
            yield dict(mode=mode, case=case, passed=passed, measured=len(rows), blocked=blocked)
        yield dict(mode=mode, case="exception", passed=no_exception_link)
        changed = dict(review(), note_lot="43")
        try:
            gs.evaluate(brief(b, **parcel(), zoning=changed, local_rules=selected[0]), secret, scope)
        except HTTPException as exc:
            stopped = exc.status_code == 422
        else:
            stopped = False
        yield dict(mode=mode, case="changed_lot", passed=stopped)


if __name__ == "__main__":
    import json
    rows = list(exercise())
    print(json.dumps(rows, ensure_ascii=False))
    if not all(r["passed"] for r in rows):
        raise SystemExit(1)
