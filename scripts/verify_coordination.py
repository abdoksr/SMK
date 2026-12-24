"""Regenerate evidence from synthetic engine inputs only.

Run from a checkout with backend dependencies installed:
    python scripts/verify_coordination.py path/to/new-directory

No login, network, DB or project. Diagnostic PNGs are labelled in the
file names. Only models returned by the coordinator produce PDF and DXF.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import architecture_files
from architecture_brief import interpret
from architecture_engine import evaluate
from brief_interpreter import analyse
from preview_check import replay_coordination


def run(folder):
    folder.mkdir(parents=True, exist_ok=False)
    cases = json.loads((BACKEND / "tests" / "circulation.json").read_text(encoding="utf-8"))
    expected, text, width, depth = cases[0]
    parsed = analyse(text, "fr")
    rules = interpret(text, "fr")["program"]["requirements"]
    env = dict(width=width, depth=depth, wall=.25, partition=.1, min_door=.8)
    evidence = {}
    for mode in ("standard", "balanced"):
        drafts = {}

        def record(before, after, journal):
            drafts[journal["model_revision"]] = before

        report, plans = evaluate(text, parsed["rooms"], env, balanced=mode == "balanced", observer=record)
        if expected != "plan" or len(plans) != 3 or not report["feasible"]:
            raise ValueError("Missing synthetic apartment")
        chosen = plans[0]
        initial = drafts[chosen["coordination"]["model_revision"]]
        source = deepcopy(chosen)
        obstacle, result = replay_coordination(source, rules)
        if source != chosen:
            raise ValueError("Source changed")
        for name, before, accepted in (("wc", initial, chosen), ("rollback", obstacle, result.plan)):
            key = f"{mode}-{name}"
            journal = accepted["coordination"]
            if not journal["checked"] or journal["outcome"] != "REPAIRED":
                raise ValueError("No verified repair")
            evidence[key] = journal
            # Same sheet renderer as in the app. Never save the invalid
            # intermediate drawing as a selectable study or measured file.
            (folder / f"{key}-before-diagnostic.png").write_bytes(architecture_files.png(before))
            for ext in ("png", "pdf", "dxf"):
                renderer = getattr(architecture_files, ext)
                (folder / f"{key}-after.{ext}").write_bytes(renderer(accepted))
            print(key, dict(Counter(e["action"] for e in journal["events"])))
    (folder / "coordination.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    run(parser.parse_args().destination)
