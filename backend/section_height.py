"""Evidence carried from a guided height check to each plan and the roof section.

No municipal default. A figure on a plate is always a measured stack with a
known or assumed datum. A margin is an arithmetic difference only.
"""
from decimal import Decimal

from regulation_checks import _section


def bind(report, stacks, rise_mm, balanced):
    checks = report["regulation"]["checks"]
    for i, stack in enumerate(stacks):
        top = _section(stack)
        if not top:
            if any(p.get("level", {}).get("section") for p in stack):
                raise ValueError("Broken vertical chain")
            continue
        rows = [r for r in checks if r.get("variant")==i and r["code"] in ("height","local_height")]
        checked = [r for r in rows if r["status"]=="checked" and r.get("limit_mm")]
        caps = {Decimal(r["limit_mm"]) for r in checked}
        measured = top + (rise_mm or 0)
        if len(caps)>1 or any(c < measured for c in caps):
            raise ValueError("Unresolved height limit")
        limit = next(iter(caps), None)
        record = dict(variant=chr(65+i), mode="balanced" if balanced else "standard",
                      total_mm=measured, ground_rise_mm=rise_mm, built_mm=top,
                      limit_mm=format(limit.normalize(), "f") if limit else None,
                      remaining_mm=format((limit-measured).normalize(), "f") if limit else None,
                      source=checked[0]["source"] if checked else None,
                      levels_mm=[p["height_mm"] for p in stack])
        report["choices"][i]["height_check"] = record
        for j,p in enumerate(stack):
            p["height_check"] = dict(record, floor=j)
        verify(stack)


def verify_floor(p):
    record = p.get("height_check")
    if not record:
        return
    hs = record["levels_mm"]
    i = record["floor"]
    base = sum(hs[:i])
    measured = sum(hs)+(record["ground_rise_mm"] or 0)
    section = p.get("level", {}).get("section")
    if (not 0 <= i < len(hs) or p.get("height_mm")!=hs[i] or p.get("elevation_mm")!=base
            or record["built_mm"]!=sum(hs) or record["total_mm"]!=measured
            or (section and (section["base_mm"],section["top_mm"])!=(base,base+hs[i]))):
        raise ValueError("Floor differs from reviewed section")
    if record["limit_mm"] is not None:
        margin = Decimal(record["limit_mm"])-measured
        if margin < 0 or margin != Decimal(record["remaining_mm"]):
            raise ValueError("Stale or exceeded ceiling")


def verify(stack):
    if not any(p.get("height_check") for p in stack):
        return
    first = stack[0].get("height_check", {})
    if _section(stack)!=first.get("built_mm") or len(stack)!=len(first.get("levels_mm",[])):
        raise ValueError("Incomplete height record")
    for i,p in enumerate(stack):
        if p.get("height_check")!=dict(first, floor=i):
            raise ValueError("Mixed sections")
        verify_floor(p)


def heading(p, lang):
    record = p.get("height_check")
    if not record:
        return ""
    mode = "Standard" if record["mode"]=="standard" else ("Équilibré" if lang=="fr" else "Balanced")
    return mode+("  /  Variante " if lang=="fr" else "  /  Option ")+record["variant"]


def caption(p, lang):
    check = p.get("height_check")
    if not check:
        return ""
    verify_floor(p)
    fr = lang=="fr"

    def metres(x):
        digits = format(Decimal(x)/1000, "f")
        number, _, frac = digits.partition(".")
        return number+("," if fr else ".")+frac.rstrip("0").ljust(2,"0")+" m"

    value = ("Hauteur " if fr else "Height ")+metres(check["total_mm"])
    if check["limit_mm"] is not None:
        margin = check["remaining_mm"]
        if fr:
            margin = margin.replace(".", ",")
        value += ("   /   plafond " if fr else "   /   limit ")+metres(check["limit_mm"])
        value += ("   /   marge " if fr else "   /   margin ")+margin+" mm"
    else:
        value += "   /   plafond non vérifié" if fr else "   /   limit unverified"
    return value


def datum(p, lang):
    rise = p["height_check"]["ground_rise_mm"]
    if rise is None:
        return ("RDC supposé au niveau du repère de hauteur. Relevé à confirmer." if lang=="fr"
                else "Ground floor assumed at the height datum. Confirm by survey.")
    return (f"RDC à +{rise} mm du repère de hauteur indiqué. À vérifier." if lang=="fr"
            else f"Ground floor +{rise} mm above indicated datum. Check on site.")
