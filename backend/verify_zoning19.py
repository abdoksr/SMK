"""Frozen French/Arabic stress test of zoned local text and linking.

All values are fictitious. Synthetic text is injected after PDF reading.
This measures source attribution, precision and abstentions, independently
of the drawing/search mode. It cannot assess OCR or regulatory compliance.
To rerun the reference, copy this file and tests/zoning19.json to the P18
backend and run python verify_zoning19.py P18. No network or database.
"""

import json
import re
import secrets
import sys
import traceback
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import guide_service as gs
import regulation_catalog as rc
import regulation_local as rl
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent
bank = (ROOT / "tests" / "zoning19.json").read_bytes()
expected = "4919e41b2d9a309f4666a4a13f5bc84073aa272115d9d06f0c7a6f36311e751f"
if sha256(bank).hexdigest() != expected:
    raise RuntimeError("Changed P19 zoning fixtures")
protocol = json.loads(bank)


def proposal_rows(page, version):
    yield from page["prescriptions"]
    if version == "P19":
        for table in page.get("zone_rows", []):
            yield {**table, "_from_zone_rows": True}


def form_data(row, t, protocol, version):
    data = {
        "proof": row["local"]["proof"],
        "target": t,
        "checked": True,
        "plot": protocol["plot"],
        "edition": protocol["edition"],
        "readback": str(row["value"]),
    }
    if version == "P19" and row.get("_from_zone_rows"):
        data["zoning"] = {
            "plan": "other",
            "act": "Acte fictif 2025",
            "approved_on": "2025-01-01",
            "note_date": "2026-02-10",
            "checked_on": "2026-12-28",
            "note_zone": protocol["plot"]["zone"],
            "note_lot": protocol["plot"]["lot"],
            "confirmed": True,
        }
    return data


def tup(v):
    return (
        v["target"],
        str(Decimal(v["value"].replace(",", ".").replace("٫", ".")).normalize()),
        v["unit"],
        v["line"],
    )


def register(c, version, secret, scope):
    raw = c["text"]
    pn = protocol["page"]
    page = {
        "page": pn,
        "text": raw,
        "source": c["source"],
        "signals": rc.signals(raw),
        "rows": rc.row_hints(raw),
        "prescriptions": rc.prescriptions(raw, pn, c["source"]),
    }
    digest = sha256(raw.encode()).hexdigest()
    batch = {
        "matches": ([rc.items()[0]] if c["indexed"] else []),
        "revision": rc.REVISION,
        "fingerprint": digest,
        "pages": [page],
        "total": pn,
        "next": None,
        "partial": False,
    }
    rl.decorate(batch, gs.cipher(secret, scope, "local-excerpt"))
    values = []
    bad = []
    attempts = 0
    for hint in proposal_rows(page, version):
        if not hint.get("local"):
            continue
        for t in hint["local"]["targets"]:
            attempts += 1
            form = gs.LinkClause(**form_data(hint, t, protocol, version))
            try:
                r = gs.link_clause(form, secret, scope)
            except HTTPException as err:
                if err.status_code != 422:
                    raise
                continue
            article = re.findall(r"^(?:Article|المادة)\s+(\d+)", raw, re.MULTILINE)
            line = r["line"]
            if (
                r["fingerprint"] != digest
                or r["page"] != pn
                or not article
                or re.findall(r"\d+", r["article"]) != article
                or r["plot"] != protocol["plot"]
                or not r["receipt"]
                or not (1 <= line <= len(raw.splitlines()))
            ):
                bad.append(t)
            values.append(tup(r))
    match = set(map(tup, c["expected"]))
    actual = set(values)
    ok = match == actual and not bad
    return {
        "id": c["id"],
        "group": c["group"],
        "lang": c["lang"],
        "attempts": attempts,
        "ok": ok,
        "required": len(match),
        "correct": len(match & actual),
        "extra": sorted(actual - match),
        "missing": sorted(match - actual),
        "trace_issues": bad,
    }


def stats(rows):
    return {
        "pages": len(rows),
        "passed": sum(r["ok"] for r in rows),
        "refused_unsafe": sum(not r["required"] and r["ok"] for r in rows),
        "unsafe_accepted": sum(bool(r["extra"]) and not r["required"] for r in rows),
        "eligible": sum(bool(r["required"]) for r in rows),
        "exact_valid": sum(bool(r["required"]) and r["ok"] for r in rows),
        "required": sum(r["required"] for r in rows),
        "correct": sum(r["correct"] for r in rows),
        "extra": sum(len(r["extra"]) for r in rows),
        "bad_trace": sum(len(r["trace_issues"]) for r in rows),
        "crashes": sum("crash" in r for r in rows),
    }


def exercise(version="P19"):
    if version not in ("P18", "P19"):
        raise ValueError("Use P18 or P19")
    secret = secrets.token_hex(32)
    scope = {"owner_id": "trial", "project_id": "synth-study"}
    out = []
    for c in protocol["cases"]:
        try:
            out.append(register(c, version, secret, scope))
        except Exception as e:  # noqa: BLE001 - every crash fails that page, continue the bank
            traceback.print_exc()
            out.append(
                {
                    "id": c["id"],
                    "group": c["group"],
                    "lang": c["lang"],
                    "ok": False,
                    "required": len(c["expected"]),
                    "correct": 0,
                    "crash": e.__class__.__name__,
                    "extra": [],
                    "trace_issues": [],
                }
            )
    fams = {k: stats([r for r in out if r["group"] == k]) for k in dict.fromkeys(r["group"] for r in out)}
    langs = {k: stats([r for r in out if r["lang"] == k]) for k in dict.fromkeys(r["lang"] for r in out)}
    obj = {
        "version": version,
        "revision": rc.REVISION,
        "digest": expected,
        "total": stats(out),
        "groups": fams,
        "languages": langs,
        "results": out,
    }
    return obj


if __name__ == "__main__":
    result = exercise(sys.argv[1] if len(sys.argv) > 1 else "P19")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["version"] == "P19" and result["total"]["pages"] != result["total"]["passed"]:
        raise SystemExit(1)
