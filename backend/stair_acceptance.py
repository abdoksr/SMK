"""Optional preproduction check. Entirely synthetic, with no accounts or database."""
import json
import os
import re
from secrets import token_hex

from stair_design import compare
from stair_service import Choice, Request, export, review
from stair_sheet import layout
from verify_stairs20 import BASE, check_dxf, check_pdf, exercise, project_reference, require


def acceptance():
    """Include the signed study used for the example in the release check."""
    ref = os.environ["SMK_P15_BENCH"]
    require(re.fullmatch("stairs:[a-f0-9]{40}", ref), "Missing preproduction reference")
    corpus = exercise(all_exports=True)
    witness = project_reference()["project"]
    for mode, counts in corpus["modes"].items():
        require(not counts["failures"], str(counts["failures"]))
        require(counts["pairs"] == counts["checked"], "Unverified output")
        params = dict(BASE, width=3960, depth=3960, height=3150, flight=1500,
                      going=250, risers=18, mode=mode)
        scope, key = {"project": "synthetic"}, token_hex(32)
        preview = review(Request(**params), key, scope)
        sheet = next(row for row in preview["options"] if row["kind"] == "l")
        require(sheet["ok"] and "<svg" in sheet["svg"], "No quarter-turn preview")
        option = next(row for row in compare(params) if row["kind"] == "l")
        require((option["width"], option["depth"], option["rise"]) == (3500, 3500, 175),
                "Reference geometry")
        accepted = Choice(**params, token=preview["token"], kind="l", confirmed=True)
        for fmt, check in (("pdf", check_pdf), ("dxf", check_dxf)):
            check(export(accepted, key, scope, fmt), option, layout(params, option))
        summary = dict(revision=ref, suite=corpus["digest"], mode=mode, stairs=counts,
                       project=witness[mode], quarter_turn="svg-pdf-dxf")
        print("SMK-P20", json.dumps(summary, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    acceptance()
