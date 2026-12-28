"""Optional isolated acceptance run on the preproduction builder.

No connections to SMK, no credentials, no database. Only the 30 public
references from the frozen catalogue are eligible. A missing or changed
document must be independently supplied to the preproduction reader.
"""
import json
from pathlib import Path
import re
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, ProxyHandler

import regulation_catalog
import regulation_reader
import verify_p15
import verify_p16
import verify_edits16

REPORT = Path("/home/smk/acceptance-p15.json")


def allowed(url):
    parts = urlsplit(url)
    return (parts.scheme == "https" and parts.netloc in ("www.ordrearchicentre.org", "ordrearchicentre.org")
            and parts.path.startswith("/wp-content/uploads/") and not parts.query and not parts.fragment)


class PublicOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if allowed(newurl):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        return None


def fetch(key, url):
    if not allowed(url):
        raise ValueError("Unrecognised catalogue URL")
    opener = build_opener(ProxyHandler({}), PublicOnly())
    with opener.open(Request(url, headers={"Accept": "application/pdf"}), timeout=7) as response:
        data = response.read(regulation_reader.PDF_LIMIT+1)
    if len(data) > regulation_reader.PDF_LIMIT or regulation_catalog.identified(data) != key:
        raise ValueError("Unexpected PDF")
    return data


def summary(result):
    return {k: result[k] for k in ("mode", "case", "passed", "variants", "ground_networks",
                                   "seconds", "corpus")}


def observed_housing():
    """Read aggregates for the selected drawings, keeping frozen tests unchanged."""
    from residential_edit import measurement_log
    from residential_climate import diagnostics
    from archicad_reference import drawing_reference
    from verify_quality17 import opposed_doors
    capture = []
    token = measurement_log.set(capture)
    try:
        for row in verify_p16.housing():
            result = summary(row)
            if capture and len(capture[-1][0]) == row["variants"]:
                stats = []
                for measures, stack in zip(*capture[-1], strict=True):
                    q = measures["quality"]
                    stats.append(dict(
                        climate=diagnostics(stack)["summary"],
                        cad_levels=sum(drawing_reference(p) is not None for p in stack),
                        levels=len(stack), chosen=measures["preferred"], opposed=opposed_doors(stack), exposed=len(q["views"]),
                        blind=len(q["blind"]), light=q["light_min_cm_m2"],
                        circulation=q["circulation_pct"], night=len(q["night_offsets"]),
                        service=measures["service"], screened=measures["screened"]))
                result["comparison"] = stats
            capture.clear()
            yield result
    finally:
        measurement_log.reset(token)


def run(commit):
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("A pinned preproduction revision is required")
    results = {"commit": commit, "housing": [], "records": {}}
    for row in observed_housing():
        results["housing"].append(row)
        if len(results["housing"]) % 20 == 0:
            print("P19 housing", len(results["housing"]), flush=True)
    results["edits"] = list(verify_edits16.edits())
    print("P19 revisions", len(results["edits"]), flush=True)
    from verify_local18 import exercise
    results["linked_rules"] = list(exercise())
    print("P19 local documents", sum(x["passed"] for x in results["linked_rules"]), flush=True)
    from verify_zoning19 import exercise as zoning_exercise
    from verify_zoning_flow19 import exercise as zone_drawings
    results["zoning19"] = zoning_exercise()
    results["zone_drawings"] = list(zone_drawings())
    print("P19 zoning pages", results["zoning19"]["total"], flush=True)
    print("P19 zoning PDF", sum(x["passed"] for x in results["zone_drawings"]), flush=True)
    end = monotonic() + 540
    for record in regulation_catalog.items():
        key = record["id"]
        if key not in verify_p15.PAGES or monotonic() > end:
            continue
        try:
            data = fetch(key, record["url"])
            rows = [verify_p16.document(key, data, mode) for mode in (False, True)]
            results["records"][key] = {r["mode"]: r for r in rows}
            print("P19 reference", key, [r["read"] for r in rows], flush=True)
        except Exception as exc:
            print("P19 reference pending", key, type(exc).__name__, flush=True)
    REPORT.write_text(json.dumps(results), encoding="utf-8")


def built(commit):
    if not REPORT.is_file():
        return {}
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    return report if report["commit"] == commit else {}


if __name__ == "__main__":
    import os
    run(os.environ["SMK_P15_BENCH"])
