"""Complement to the original SMK benchmark. Run from the repository root.

    PYTHONPATH=.:backend:backend/tests python scripts/verify_wc.py

Only generated options have a WC to measure. Report missing options and
unexpected refusals separately. Never add a point to the original score.
"""

from test_wc_clearance import WCClearance

from test_puissance_smk import (
    CASES,
    architecture_engine,
    brief_interpreter,
    dimension_faults,
)


def check(balanced):
    mode = "équilibré" if balanced else "standard"
    measure = WCClearance().measure
    count = faults = incomplete = 0
    for name, _, expected, text, width, depth in CASES:
        if expected != "plan":
            continue
        parsed = brief_interpreter.analyse(text, "fr")
        if dimension_faults(parsed.get("envelope"), width, depth):
            raise ValueError(f"Enveloppe mal interprétée dans le cas {name}")
        report, plans = architecture_engine.evaluate(
            text,
            parsed["rooms"],
            {"width": width, "depth": depth, "wall": 0.25, "partition": 0.1, "min_door": 0.8},
            "fr",
            balanced=balanced,
        )
        if len(plans) != 3 or len({p["id"] for p in plans}) != 3:
            incomplete += 1
            print(mode, name, len(plans), "variante(s)", [i["id"] for i in report["issues"]])
        for i, plan in enumerate(plans, 1):
            count += 1
            try:
                measure(plan)
            except (AssertionError, ValueError, KeyError) as error:
                faults += 1
                print(mode, name, i, type(error).__name__, str(error)[:100])
    print(
        f"{mode} — zone WC vérifiée sur {count - faults}/{count} variantes, {incomplete} série(s) incomplète(s)"
    )
    return count > 0 and faults == 0 and incomplete == 0


if __name__ == "__main__":
    results = [check(balanced) for balanced in (False, True)]
    raise SystemExit(0 if all(results) else 1)
