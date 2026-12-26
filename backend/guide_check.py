"""Offline acceptance on a supplied PDF. No accounts, external services or database.

A staging run can be armed for one exact private packet on one build. Never
install a public diagnostic, or allow a caller to submit arbitrary documents.
"""
from hashlib import sha256
import hmac
from io import BytesIO
import json
import re
import secrets
from time import monotonic

from fastapi import BackgroundTasks, HTTPException, Request
from starlette.concurrency import run_in_threadpool

import guide_service as svc
import guide_files


def _synthetic_review(key, scope, balanced):
    """A fabricated labelled drawing exercises the new receipt and revision path."""
    from reportlab.pdfgen.canvas import Canvas
    buf = BytesIO()
    pdf = Canvas(buf)
    for n, line in enumerate(("Terrain rectangulaire", "Façade sur rue : 8 m",
                              "Profondeur du terrain : 10 m", "Cour arrière gauche (vue depuis la rue)",
                              "Cour largeur : 3 m", "Cour profondeur : 4 m")):
        pdf.drawString(40, 760-22*n, line)
    pdf.showPage()
    pdf.save()
    site = svc.impact(buf.getvalue(), key, scope)
    base = dict(text="logement résidentiel R+2 avec cour au fond à gauche de 3 x 4 m. Terrain : 8 x 10 m",
                impact=site["impact"], balanced=balanced,
                answers=[dict(key="street",value="8"),dict(key="side",value="left")])
    report, plans = svc.evaluate(svc.Review(**base), key, scope)
    if plans or report.get("question", {}).get("key") != "impact_source" or report.get("impact_comparison", {}).get("status") != "match":
        raise ValueError("Impact comparison mismatch")
    base["answers"].extend([dict(key="impact_source",value="yes"),dict(key="rooms",value="3")])
    # A different courtyard must be blocked despite the old source approval.
    revised = svc.revise(svc.Revision(**base, change="cour 4 x 4 m"), key, scope)
    if (revised["report"].get("impact_comparison", {}).get("status") != "conflict"
            or revised["report"]["ready"] or revised["report"]["token"]):
        raise ValueError("Conflicting revision was not blocked")
    revised = svc.revise(svc.Revision(**base, change="Je veux deux chambres"), key, scope)
    if (revised["adjustments"].get("rooms") != "2" or revised["report"].get("question", {}).get("key") != "section"
            or revised["report"]["ready"] or revised["report"]["token"]):
        raise ValueError("Revision did not require approval")
    return dict(impact_match=True, conflicting_revision_blocked=True, room_revision_requires_consent=True)


def verify(packet):
    """Only return counters. Compare independent expected plate areas and court starts."""
    header, pdf = packet.split(b"\n", 1)
    spec = json.loads(header)
    key, scope = secrets.token_hex(32), {"run": secrets.token_hex(12)}
    start = monotonic()
    result = svc.document(pdf, key, scope)
    base = svc.Review(text=spec["text"], document=result["document"])
    evidence = svc.evidence(base, key, scope)
    totals = dict(pages=evidence["pages"], rows=len(evidence["lots"]), rules=len(evidence["rules"]),
                  read_seconds=round(monotonic()-start, 2))
    if totals["pages"] != spec["pages"] or not 1 <= len(spec["cases"]) <= 8:
        raise ValueError("Invalid manifest or incomplete read")
    for balanced in (False, True):
        counters = dict(valid=0, duplicates=0, variants=0, plates=0, pdf=0, dxf=0, excerpts=0)
        start = monotonic()
        counters.update(_synthetic_review(key, scope, balanced))
        counters["housing_quality"] = []
        for case in spec["cases"]:
            number = str(case["number"])
            rows = [r for r in evidence["lots"] if r["number"] == number]
            if not rows or any(r["page"] != case["page"] for r in rows):
                raise ValueError("Row provenance mismatch")
            answers = []
            for _ in range(17):
                request = svc.Review(text=base.text, document=base.document, answers=answers, balanced=balanced)
                report, plans = svc.evaluate(request, key, scope)
                q = report["question"]
                if not q:
                    break
                answer = number if q["key"] == "lot" else case.get("answers", {})[q["key"]]
                answers.append(dict(key=q["key"], value=answer))
            if not balanced:
                for row in rows[:2]:
                    if row.get("box") and svc.worker(pdf, row["page"], row["box"]).startswith(b"\x89PNG"):
                        counters["excerpts"] += 1
            if case.get("duplicate"):
                if len(rows) < 2 or plans or report["token"] or q or report["rules"][0]["status"] != "blocked":
                    raise ValueError("Duplicate lot not blocked")
                counters["duplicates"] += 1
                continue
            if (len(rows) != 1 or rows[0]["area"] != case["area"] or rows[0]["kind"] != case["kind"]
                    or rows[0]["phase"] != case["phase"] or len(plans) != 3 or not report["ready"]
                    or not report["token"] or not any(r["status"] == "unknown" for r in report["rules"])):
                raise ValueError("Review mismatch")
            for stack in plans:
                if case["kind"] == "R+2":
                    counters["housing_quality"].append([dict(landing=p["quality"]["landing_m2"], wet=p["quality"]["wet_room_m2"],
                                                                   storage=p["quality"]["storage_m2"], daylight=len(p["quality"]["court_window_rooms"])) for p in stack[:3]])
                if (len(stack) != 4 or [p["footprint_area"] for p in stack] != case["footprints"]
                        or sum(p["height_mm"] for p in stack) > case["max_mm"]):
                    raise ValueError("Envelope mismatch")
                for i, p in enumerate(stack):
                    if (p["court_mm"] != (case["court"] if i >= case["start"] else None)
                            or not guide_files.svg(p, "fr").startswith("<svg")):
                        raise ValueError("Void mismatch")
                    counters["plates"] += 1
                    if not guide_files.pdf(p, "fr").startswith(b"%PDF"):
                        raise ValueError("PDF generation failed")
                    counters["pdf"] += 1
                    if b"AC1027" not in guide_files.dxf(p, "fr"):
                        raise ValueError("DXF generation failed")
                    counters["dxf"] += 1
                counters["variants"] += 1
            counters["valid"] += 1
        counters["seconds"] = round(monotonic()-start, 2)
        totals["balanced" if balanced else "standard"] = counters
    return totals


def arm(app, pin):
    """Called only by the existing pinned staging harness. No app identity.

    An operator supplies only the hashes of a random bearer and the exact
    payload through Render. Both must match, before any parsing. One use,
    ten minutes, no data returned, no credentials or fixtures in source.
    """
    from preview_check import selected
    if not selected() or not re.fullmatch(r"guide:[0-9a-f]{64}:[0-9a-f]{64}", pin):
        return
    _, expected, digest = pin.split(":")
    deadline = monotonic()+600
    state = {"status": "waiting"}

    def authenticate(request):
        token = request.headers.get("authorization", "")
        if (not selected() or monotonic() > deadline or not token.startswith("Bearer ")
                or not hmac.compare_digest(sha256(token[7:].encode()).hexdigest(), expected)):
            raise HTTPException(404)

    async def run(packet):
        try:
            result = await run_in_threadpool(verify, packet)
        except Exception as exc:
            state.update(status="failed", kind=type(exc).__name__)
        else:
            state.update(status="complete", metrics=result)

    @app.get("/api/_preview/guide", include_in_schema=False)
    async def status(request: Request):
        authenticate(request)
        return state.copy()

    @app.post("/api/_preview/guide", include_in_schema=False, status_code=202)
    async def check(request: Request, tasks: BackgroundTasks):
        authenticate(request)
        if state["status"] != "waiting":
            raise HTTPException(404)
        data = bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk) > svc.PDF_LIMIT+16384:
                raise HTTPException(413)
            data.extend(chunk)
        if (state["status"] != "waiting" or monotonic() > deadline
                or not hmac.compare_digest(sha256(data).hexdigest(), digest)):
            raise HTTPException(404)
        state["status"] = "running"
        tasks.add_task(run, bytes(data))
        return state.copy()
