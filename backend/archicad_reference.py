"""Minimal reference for a *local* workstation DXF check, after sketch consent.

Use model-space coordinates in mm, before any print layout. No source document,
conversation, project, owner, BIM properties or uploaded CAD file passes through.
"""
from hashlib import sha256
import json


def drawing_reference(plan):
    if plan.get("kind") not in ("architecture", "studio") or not plan.get("cells"):
        return None
    if any(i.get("severity") in {"critical", "blocked", "error", "blocking"}
           for i in plan.get("issues", [])):
        return None
    if any(t.get("severity") == "CRITICAL" and t.get("status") != "RESOLVED"
           for t in (plan.get("coordination") or {}).get("tickets", ())):
        return None
    geometry = plan.get("geometry") or {}
    if not geometry.get("walls") or not geometry.get("partitions"):
        return None
    paths = {k: geometry.get(k, []) for k in ("walls", "partitions", "doors", "windows", "limits")}
    for key in ("stair_treads", "stair_rails", "stair_route"):
        if key in geometry:
            paths[key] = geometry[key]
    paths["court"] = []
    if plan.get("court_mm"):
        x, y, right, top = plan["court_mm"]
        paths["court"].append([[x, y], [right, y], [right, top], [x, top]])
    result = dict(kind=plan["kind"], width=plan["width"], depth=plan["depth"], geometry=paths,
                  cells=[dict(name=c["name"], polygon=c["polygon"]) for c in plan["cells"]])
    # The extension origins are invariant across technical/presentation
    # layouts. Leave out the print baseline, which may move outside the plan.
    if plan.get("dimensions"):
        result["dimension_anchors"] = [
            [int(vertical), start, end, ref] for vertical, start, end, _, ref in plan["dimensions"]
        ]
    if isinstance(plan.get("openings"), list):
        result["quantities"] = {
            "Door": sum(o["kind"] == "door" for o in plan["openings"]),
            "Window": sum(o["kind"] == "window" for o in plan["openings"]),
            "Zone": len(plan["cells"]),
            "area_m2": sum(abs(sum(x*v-y*u for (x, y), (u, v) in zip(path, path[1:]+path[:1])))
                           for path in (c["polygon"] for c in plan["cells"])) / 2_000_000,
        }
    level = plan.get("level") or {}
    if level:
        result["level"] = dict(label=plan.get("label") or level["label"],
                               elevation_mm=level.get("elevation_mm", plan.get("elevation_mm")))
    # A local record identifier, not a signature or authorization token.
    result["id"] = sha256(json.dumps(result, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
    return result
