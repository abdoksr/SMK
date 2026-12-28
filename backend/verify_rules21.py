"""Cross-page caution benchmark and independent I01 witness. Synthetic inputs only.

Compare by copying just this file to the P20 backend and running the same
command there. The 90-case housing benchmark and its oracle stay unchanged.
"""
from hashlib import sha256
from io import BytesIO
import json
from secrets import token_hex

from reportlab.pdfgen.canvas import Canvas
from shapely import Polygon, box, union_all

import guide_service as gs
from verify_local18 import brief, form
from verify_p16 import CASES as HOUSING, inspect
from verify_zoning_flow19 import parcel, review


GRID = "Commune : Marrakech\nArticle 7\nZone | Hauteur maximale (m)\nB1 | 12\nB2 | 15"
SIMPLE = "Commune : Marrakech\nZone : B2\nArticle 7\nHauteur maximale 15 m."
SAFE = "Article 9\nTerminologie générale."
REF = "Zone : B2\nVoir article 7, page 1."
OTHER = "Zone : B20\nVoir article 9, page 3."
EXCEPTION = "Zone : B2\nDérogation pour les constructions sur rue."
# Case, pages, single source page requested, expect a confirmable B2 threshold.
CASES = (
    ("single", (GRID,), 1, True),
    ("two-clean", (GRID, SAFE), 1, True),
    ("distinct-zone", (GRID, OTHER, SAFE), 1, True),
    ("same-zone", (GRID, EXCEPTION), 1, False),
    ("before", (EXCEPTION, GRID), 2, False),
    ("outside-window", (GRID, SAFE, SAFE, SAFE, REF), 1, False),
    ("same-page", (GRID+"\nSous réserve des dispositions locales.",), 1, False),
    ("unscoped", (GRID, "Sauf dérogation au présent règlement."), 1, False),
    ("new-threshold", (GRID, GRID.replace("15", "14")), 1, False),
    ("same-threshold", (GRID, GRID.replace("15", "15,0")), 1, True),
    ("second-zone-only", (GRID, GRID.replace("B1 | 12", "B1 | 10")), 1, True),
    ("text-against-table", (SIMPLE, GRID.replace("15", "14")), 1, False),
    ("text-exception", (SIMPLE, REF), 1, False),
    ("text-other-zone", (SIMPLE, OTHER, SAFE), 1, True),
    ("unread-page", (GRID, ""), 1, False),
    ("over-limit", (GRID,)+(SAFE,)*24, 1, False),
)
DIGEST = sha256(json.dumps(CASES, ensure_ascii=False).encode()).hexdigest()


def document(pages):
    stream = BytesIO()
    pdf = Canvas(stream, invariant=1)
    for body in pages:
        for j, line in enumerate(body.splitlines()):
            pdf.drawString(25, 700-30*j, line)
        pdf.showPage()
    pdf.save()
    return stream.getvalue()


def rows(page, zone="B2"):
    if "zone_rows" in page:
        return [r for r in page["zone_rows"] if r.get("local") and r["zone"] == zone]
    return [r for r in page["prescriptions"] if r.get("local")]


def rules():
    secret, scope = token_hex(), {"project_id": "cross-page", "owner_id": "sample"}
    failures = []
    withheld = allowed = 0
    for name, pages, target, eligible in CASES:
        result = gs.read_regulation(document(pages), target, 1, "fra", secret, scope)
        page, = result["pages"]
        if page["page"] != target or result["total"] != len(pages):
            raise ValueError("Wrong page selection")
        proposed = rows(page)
        if eligible:
            ok = len(proposed) == 1
            if ok:
                f = form(proposed[0], "height", plot=parcel(), zoning=review())
                linked = gs.link_clause(f, secret, scope)
                ok = linked["page"] == target and linked["value"] == "15" and bool(linked["receipt"])
            allowed += int(ok)
        else:
            ok = not proposed and bool(page.get("link_cautions"))
            withheld += int(ok)
        if not ok:
            failures.append(name)
    return dict(cases=len(CASES), passed=allowed+withheld, allowed=allowed, withheld=withheld,
                failures=failures, corpus=DIGEST)


def i01(balanced):
    """Measure the old target and the built geometry independently on all floors."""
    case = next(c for c in HOUSING if c.key == "I01")
    answers = []
    values = dict(street=str(case.w), side=case.side, section="yes", use="home",
                  rooms=str(case.beds), privacy="no")
    for _ in range(16):
        request = gs.Review(text=case.text, answers=answers, balanced=balanced)
        result, stacks = gs.evaluate(request, "synthetic", {"project_id": "trap"})
        if not result.get("question"):
            break
        k = result["question"]["key"]
        answers.append({"key": k, "value": values[k]})
    if len(stacks) != 3 or not result.get("token"):
        raise ValueError("Expected three synthetic variants")
    w, d = case.w * 1000, case.d * 1000
    rear = w - 2000
    plot = Polygon([(0, 0), (w, 0), (rear, d), (0, d)])
    old_position = box(w-3000, d-4000, w, d)
    target = box(rear-3000, d-4000, rear, d)
    floors = 0
    areas = set()
    old_failures = set()
    for stack in stacks:
        old_failures.add(inspect(case, stack))
        if len(stack) != case.level+2:
            raise ValueError("Missing storey")
        for plan in stack:
            parts = [Polygon(c["polygon"]) for c in plan["cells"]]
            parts.extend(Polygon(path) for name in ("walls", "partitions") for path in plan["geometry"][name])
            parts.extend(box(*o["box"]) for o in plan["openings"] if o["kind"] != "open")
            actual = union_all(parts)
            void = box(*plan["court_mm"])
            if (not void.equals(target) or not plot.covers(void) or actual.intersection(void).area
                    or not plot.covers(actual) or actual.area != sum(p.area for p in parts)):
                raise ValueError("Court, overlap or parcel boundary mismatch")
            areas.add(actual.area)
            floors += 1
    if len(areas) != 1 or old_failures != {"contour ou recouvrement"}:
        raise ValueError("Historic discrepancy changed. Reassess both measurements.")
    built = areas.pop()
    return dict(historical_passed=False, historic_reason=old_failures.pop(),
                old_inside_m2=round(plot.intersection(old_position).area/1e6, 4),
                court_m2=target.area/1e6, plot_m2=plot.area/1e6, drawn_m2=built/1e6,
                other_open_m2=(plot.area-built-target.area)/1e6, checked_floors=floors)


# Deliberately invented dimensions for exercising the comparison chain,
# including a non-terminating fraction. None is an applicable code limit.
DETAIL_TEXT = (
    "Article 2\nLargeur minimale de volée : 1 m.\nGiron minimal : 28 cm.\n"
    "Hauteur maximale de marche : 166,667 mm.\nLargeur brute minimale de baie de fenêtre : 550 mm."
)


def details(balanced, *, strict=False):
    """Additional R+2 exercise, kept separate from the frozen 16 examples."""
    secret, scope = token_hex(), {"project_id": "l-stair", "owner_id": "sample"}
    text = DETAIL_TEXT.replace("166,667", "166,666") if strict else DETAIL_TEXT
    batch = gs.read_regulation(document((text, SAFE)), 1, 1, "fra", secret, scope)
    targets = {r["field"]: r for r in rows(batch["pages"][0])}
    required = {"stair_width", "stair_going", "stair_rise", "window_width"}
    if set(targets) != required:
        return {"passed": False, "recognized": len(targets)}
    proofs = [gs.link_clause(form(row, key), secret, scope)["receipt"] for key, row in targets.items()]
    request = brief(balanced, local_rules=proofs).model_copy(update={"stair_kind": "l"})
    report, plans = gs.evaluate(request, secret, scope)
    checks = [r for r in report["regulation"]["checks"] if r["code"].startswith("local_")]
    traced = {(r["code"], r.get("variant")) for r in checks if
              r["evidence"]["document_pages"] == 2 and r["evidence"]["fingerprint"] == batch["fingerprint"]}
    expected = {("local_"+name, i) for name in required for i in range(3)}
    blocked = [r["code"] for r in checks if r["blocking"]]
    passed = (
        traced == expected and len(checks) == 12 and
        blocked == (["local_stair_rise"] * 3 if strict else []) and
        all(r["status"] == ("warning" if r["blocking"] else "checked") for r in checks) and
        len(plans) == (0 if strict else 3) and bool(report.get("token")) != strict and
        all(stack[0]["level"]["stairs"].get("kind") == "l" for stack in plans)
    )
    return dict(passed=passed, recognized=len(targets), measured=len(checks), blocked=len(blocked),
                offered=len(plans), example=[r["detail"] for r in checks if r.get("variant") == 0])


def exercise():
    return dict(rules=rules(), i01={m: i01(m == "balanced") for m in ("standard", "balanced")})


if __name__ == "__main__":
    report = exercise()
    print(json.dumps(report, ensure_ascii=False))
    if report["rules"]["failures"]:
        raise SystemExit(1)
