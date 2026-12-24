"""Frozen offline benchmark. Run with the tested backend on PYTHONPATH.

A contains reconstructions using the published envelopes and reference room
areas, B is held out, P tests interpretation of a natural-language clause
with the same complete flat brief. A refusal does not count as a generated
drawing. No user data, persistence, remote service or billed model.
"""
import json
from pathlib import Path

from architecture_brief import interpret
import architecture_engine as engine
from plan_quality import audit

SOURCE = Path(__file__).resolve().parent / "tests" / "bench212.json"


def phrase(source, phrase, wanted):
    text = source.split("Contraintes")[0].replace("Cuisine ouverte", "Cuisine")
    parsed = interpret(text + "Contraintes :\n- " + phrase)
    rules = parsed["program"]["requirements"]
    found = [" ".join(str(r[k]) for k in ("kind", "subject", "target", "direction", "value_mm")
                      if r.get(k) is not None) for r in rules]
    return {"ok": found == [wanted], "received": found}


def exercise(txt, count, direction):
    parsed = interpret(txt)
    r, drawings = engine.evaluate(txt, parsed["rooms"], parsed["envelope"], balanced=True)
    if not drawings:
        return {"ok": False, "issues": r["issues"][:3]}
    for plan in drawings:
        assert not any(e["severity"] == "critical" for e in audit(plan))
        assert len(plan["cells"]) == count and all(
            abs(c["area_mm2"] / 1e6 - c["requested"]) <= c["requested"]*.05+.000001
            for c in plan["cells"])
        assert all(plan[k] == parsed["envelope"][k] for k in ("width", "depth"))
        assert all(i["status"] == "applied" or not i["mandatory"] for i in plan["requirements"])
        entry = next(c["number"] for c in plan["cells"] if c["role"] == "entry")
        coord, end = {"N":(3, plan["depth"]), "S":(1, 0), "E":(2, plan["width"]), "O":(0, 0)}[direction]
        assert any(o["kind"] == "door" and o["a"] == entry and not o["b"]
                   and o["box"][coord] == round(end*1000) for o in plan["openings"])
        if "Cuisine fermée" in txt:
            assert engine._check({"kind":"separate", "subject":"kitchen", "target":None}, plan)
        if "Bureau" in txt:
            assert any(c["role"] == "office" for c in plan["cells"])
        if "eau 2" in txt:
            assert sum(c["role"]=="bath" for c in plan["cells"]) == 2
    return {"ok": True, "drawings": len(drawings)}


def run():
    if not __debug__:
        raise RuntimeError("The plan checks require enabled assertions")
    bench = json.loads(SOURCE.read_text(encoding="utf-8"))
    results = {}
    for key, params in bench["programs"].items():
        results[key] = exercise(*params)
    for i, pair in enumerate(bench["phrases"], 1):
        results[f"P{i:02d}"] = phrase(bench["programs"]["A08"][0], *pair)
    return results


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
