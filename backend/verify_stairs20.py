"""Independent stair checks on synthetic briefs. No network, project or CAD session.

Run from backend with python verify_stairs20.py. By default the five forms
of the right-hand study are exported in both modes. Use --all-exports for
every fit. To compare the original U core, copy this script to each backend
and run it with --project instead. Results describe this corpus only.
The model limits exercised here are not a regulatory standard.
"""
from collections import Counter
from hashlib import sha256
from io import StringIO
import json
from math import atan2, degrees, dist, isclose

import ezdxf
from ezdxf.lldxf.const import VSF_LOCK_ZOOM
import pypdfium2 as pdfium
from shapely import LineString, Point, Polygon, box


FORMS = ("straight", "l", "u", "winder", "spiral")
BASE = dict(width=5800, depth=5800, height=3000, flight=1000, going=280, gap=100,
            slab=180, guard=1000, clearance=2100, turn="right", lang="fr",
            risers=None, landing=None, opening_width=None, opening_depth=None, elevation=0)

# case, input overrides, forms that must fit, forms that must be rejected.
# Other returned candidates still undergo every geometry check.
CASES = (
    ("all-right", {}, FORMS, ()),
    ("all-left", dict(turn="left"), FORMS, ()),
    ("straight-exact", dict(width=1000, depth=4760, risers=18), ("straight",), ()),
    ("straight-minus-1", dict(width=1000, depth=4759, risers=18), (), ("straight",)),
    ("offset-landing", dict(width=3600, depth=3600, risers=18, landing=1290,
                            turn="left", elevation=3550), ("l",), ()),
    ("D01", dict(width=2100, depth=4000, risers=18, landing=1660), ("u",), ()),
    ("U-minus-1", dict(width=2099, depth=4000, risers=18), (), ("u",)),
    ("winder", dict(width=4380, depth=4430, height=2880, flight=1050), ("winder",), ()),
    ("spiral", dict(width=3040, depth=3040, height=2840, flight=900,
                    going=270, turn="left"), ("spiral",), ()),
    ("wide-run", dict(height=3200, risers=18, flight=1200, going=300,
                      width=5200, depth=6200, lang="en"), ("straight", "l", "u"), ()),
    ("too-small", dict(width=900, depth=1200, flight=1200), (), FORMS),
    ("high-rise", dict(risers=10), (), FORMS),
    ("low-clearance", dict(height=2720, slab=240, clearance=2600), (), FORMS),
    ("small-opening", dict(opening_width=600, opening_depth=950), (), FORMS),
)
DIGEST = sha256(json.dumps([BASE, CASES], sort_keys=True).encode()).hexdigest()


def require(ok, cause):
    if not ok:
        raise ValueError(cause)


def check_model(spec, option):
    """Measure projected surfaces and trace the walk from riser to riser."""
    n = option["risers"]
    if spec["risers"] is not None:
        require(n == spec["risers"], "forced riser count")
    h, g = spec["height"]/n, spec["going"]
    require(all(option[k] == spec[k] for k in ("flight", "height", "going")), "input changed")
    require(isclose(option["rise"], h, abs_tol=.001), "rise")
    require(isclose(option["pitch"], degrees(atan2(h, g)), abs_tol=.051), "pitch")
    width, depth = option["width"], option["depth"]
    require(0 < width <= spec["width"] and 0 < depth <= spec["depth"], "reservation")
    bounds = box(0, 0, width, depth).buffer(.02)
    opening = box(*option["opening"]).buffer(.02)
    steps = option["steps"]
    require(len(steps) == n-1, "tread count")
    edges = [LineString(s["nose"]) for s in steps]+[LineString(option["exit"])]
    require(all(e.length+.02 >= spec["flight"] for e in edges), "flight width")
    require(sum(s["landing"] for s in steps) == int(option["kind"] in ("l", "u")), "landing count")
    vectors = []
    prior = []
    high = spec["height"]-spec["slab"]
    limits = [high]
    for i, step in enumerate(steps):
        z = (i+1)*h
        require(step["number"] == i+1 and isclose(z, step["z"], abs_tol=.01), "number or elevation")
        poly = Polygon(step["polygon"])
        require(poly.is_valid and poly.area > 0 and bounds.covers(poly), "invalid or outside")
        require(poly.contains(Point(step["label"])), "label outside tread")
        margin = poly.buffer(.02)
        require(margin.covers(edges[i]) and margin.covers(edges[i+1]), "tread disconnected")
        walk = LineString(step["walk"])
        require(walk.is_simple and walk.length > 0 and margin.covers(walk), "walk outside tread")
        start, end = Point(walk.coords[0]), Point(walk.coords[-1])
        require(start.distance(edges[i]) < .02 and end.distance(edges[i+1]) < .02, "walk detached")
        if i:
            require(start.distance(last) < .02, "walk gap")
        last = end
        if not step["landing"]:
            require(abs(walk.length-g) < .21, "measured going")
        elif spec["landing"] is not None:
            a, b, c, d = poly.bounds
            require(min(c-a, d-b) >= spec["landing"], "landing too short")
        points = list(walk.coords)
        for a, b in zip(points, points[1:]):
            vectors.append((b[0]-a[0], b[1]-a[1]))
        # Shared edges have zero area. Overlapping stacked turns must be
        # checked vertically rather than rejected solely on their projection.
        if not opening.covers(poly):
            limits.append(high-z)
        for other, lower in prior:
            if poly.intersection(other).area > .1:
                limits.append(z-lower-spec["slab"])
        prior.append((poly, z))
    require(min(limits)+.02 >= spec["clearance"], "insufficient vertical clearance")
    if option["clearance"] is not None:
        require(spec["clearance"] <= option["clearance"] <= min(limits)+.51, "clearance overstated")
    turn = sum(degrees(atan2(ax*by-ay*bx, ax*bx+ay*by))
               for (ax, ay), (bx, by) in zip(vectors, vectors[1:]))
    degrees_turned = turn if spec["turn"] == "left" else -turn
    kind = option["kind"]
    if kind == "spiral":
        # A large central void may legitimately allow less than a half turn.
        center = width/2, depth/2
        radius = (width-spec["flight"])/2
        require(width == depth and radius > 0 and all(abs(dist(pt, center)-radius) < .02
                for step in steps for pt in step["walk"]), "spiral radius")
        angle = degrees((n-1)*g/radius)
        require(0 < angle < 360 and abs(degrees_turned-angle) < 3, "spiral turn")
    else:
        goal = {"straight": 0, "l": 90, "u": 180, "winder": 90}[kind]
        require(abs(degrees_turned-goal) < 1, "turning angle")


def _numbers(option):
    return Counter(f"{n:02d}" for n in range(1, option["risers"]+1))


def _check_profiles(option, elevation, section, tolerance):
    """A projection of the tread and a developed cut must agree at every rise."""
    axis = 1 if option["kind"] in ("straight", "u") else 0
    developed = [(0, 0)]
    for step in option["steps"]:
        z = step["z"]
        extent = [p[axis] for p in step["polygon"]]
        a, b = (min(extent), z), (max(extent), z)
        require(any(len(path) == 2 and dist(path[0], a) < tolerance and dist(path[1], b) < tolerance
                    for path in elevation), "projected tread")
        x = developed[-1][0]
        developed.extend([(x, z), (x+LineString(step["walk"]).length, z)])
    developed.append((developed[-1][0], option["height"]))
    require(any(len(path) == len(developed) and all(dist(p, q) < tolerance for p, q in zip(path, developed))
                for path in section), "unfolded profile")


def check_dxf(raw, option, layout):
    """Read back 1:1 plan coordinates, independent of native DXF dimensions."""
    doc = ezdxf.read(StringIO(raw.decode("utf-8")))
    audit = doc.audit()
    require(doc.units == 4 and not audit.errors and not audit.fixes, "DXF units or audit")
    layers = doc.modelspace().groupby("layer")
    for landing, key in ((False, "SMK-MARCHES"), (True, "SMK-PALIERS")):
        drawn = []
        for item in layers.get(key, ()):
            require(item.dxftype() == "LWPOLYLINE" and item.closed and not item.has_arc, "DXF contour")
            shape = Polygon(item.get_points("xy"))
            require(shape.is_valid and shape.area > 0, "DXF polygon")
            drawn.append(shape)
        for step in option["steps"]:
            if step["landing"] == landing:
                target = Polygon(step["polygon"])
                hit = next((p for p in drawn if target.hausdorff_distance(p) < .01), None)
                require(hit is not None, "DXF tread position")
                drawn.remove(hit)
        require(not drawn, "DXF extra contours")
    labels = Counter(e.dxf.text for e in layers["SMK-NUMEROS"] if e.dxftype() == "TEXT")
    require(labels == _numbers(option), "DXF numbers")
    sheet = doc.layouts.get("SMK-A3")
    views = [p for p in sheet.query("VIEWPORT") if p.dxf.layer == "SMK-VUES"]
    require(len(views) == 3, "DXF viewport count")
    paths = {}
    for name, layer in (("plan", "SMK-MARCHES"), ("elev", "SMK-ELEVATION"), ("section", "SMK-COUPE")):
        x, y, scale = layout[name]
        vp = next(v.dxf for v in views if abs(x-v.dxf.center.x) < v.dxf.width/2 and
                  abs(y-v.dxf.center.y) < v.dxf.height/2)
        require(vp.flags & VSF_LOCK_ZOOM and isclose(vp.view_height/vp.height, scale), "DXF viewport")
        dx = vp.view_center_point.x + (x-vp.center.x)*scale
        dy = vp.view_center_point.y + (y-vp.center.y)*scale
        if name == "plan":
            require(abs(dx)+abs(dy) < .01, "DXF origin")
        else:
            paths[name] = [[(a-dx,b-dy) for a,b in e.get_points("xy")]
                           for e in layers[layer] if e.dxftype() == "LWPOLYLINE"]
    _check_profiles(option, paths["elev"], paths["section"], .01)
    dimensions = [d.get_measurement() for d in layers["SMK-COTES"] if d.dxftype() == "DIMENSION"]
    for key in ("width", "depth", "height"):
        require(any(isclose(v, option[key], abs_tol=.01) for v in dimensions), "DXF "+key)


def _paper_paths(page):
    """Recover linear PDF paths in mm on paper, including the page matrix."""
    from ctypes import byref, c_float
    from pypdfium2 import raw

    for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH]):
        size = raw.FPDFPath_CountSegments(obj)
        if size < 2:
            continue
        m = obj.get_matrix()
        u, v = c_float(), c_float()
        points = []
        for i in range(size):
            seg = raw.FPDFPath_GetPathSegment(obj, i)
            if raw.FPDFPathSegment_GetType(seg) != (raw.FPDF_SEGMENT_LINETO if i else raw.FPDF_SEGMENT_MOVETO):
                break
            require(raw.FPDFPathSegment_GetPoint(seg, byref(u), byref(v)), "PDF vector")
            a, b = m.on_point(u.value, v.value)
            points.append((a*25.4/72, b*25.4/72))
        else:
            yield bool(raw.FPDFPathSegment_GetClose(seg)), points


def check_pdf(raw, option, layout):
    with pdfium.PdfDocument(raw) as doc:
        require(len(doc) == 1, "PDF page count")
        page = doc[0]
        w, h = page.get_size()
        require(abs(w*25.4/72-420) < .01 and abs(h*25.4/72-297) < .01 and not page.get_rotation(), "A3")
        content = page.get_textpage()
        labels, scales = Counter(), Counter()
        for o in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_TEXT], textpage=content):
            text = o.extract().strip()
            if text.startswith("1/"):
                scales[text] += 1
            left, bottom, _, _ = o.get_bounds()
            if left * 25.4/72 < 188 and 82 < bottom * 25.4/72 < 253:
                labels[text] += 1
        require(scales == Counter("1/"+str(v[2]) for v in layout.values()), "PDF scales")
        require(not (_numbers(option)-labels), "PDF numbers")
        paper = list(_paper_paths(page))

        def projected(name, closed):
            x, y, scale = layout[name]
            return [[((u-x)*scale, (v-y)*scale) for u,v in path]
                    for filled, path in paper if filled == closed]

        _check_profiles(option, projected("elev", False), projected("section", False), .15)
        paths = [Polygon(p) for p in projected("plan", True) if len(p) >= 3]
        for step in option["steps"]:
            target = Polygon(step["polygon"])
            hit = next((p for p in paths if p.is_valid and target.hausdorff_distance(p) < .15), None)
            require(hit is not None, "PDF position or scale")
            paths.remove(hit)


def _case(name, spec, wanted, refused, counts, all_exports):
    import stair_design
    import stair_sheet

    original = dict(spec)
    options = stair_design.compare(spec)
    require(spec == original, "input mutation")
    require(Counter(o["kind"] for o in options) == Counter(FORMS), "missing or duplicate forms")
    for option in options:
        kind = option["kind"]
        if option["ok"]:
            require(kind not in refused, kind+" should not fit")
            check_model(spec, option)
            counts["checked"] += 1
            if name == "all-right":
                counts["forms"].append(kind)
            if all_exports or name == "all-right":
                layout = stair_sheet.layout(spec, option)
                check_dxf(stair_sheet.dxf(spec, option), option, layout)
                counts["dxf"] += 1
                check_pdf(stair_sheet.pdf(spec, option), option, layout)
                counts["pdf"] += 1
                counts["pairs"] += 1
        else:
            require(kind not in wanted, kind+" should fit")
            require(not option.get("steps") and any(s.strip() for s in option["reasons"]), "bad decline")
            counts["declines"] += 1


def exercise(*, all_exports=False):
    """One result per input, with model and paired export counts kept separate."""
    modes = {}
    for mode in ("standard", "balanced"):
        counts = modes[mode] = dict(cases=len(CASES), passed=0, forms=[], checked=0, declines=0,
                                    dxf=0, pdf=0, pairs=0, failures=[])
        for name, changes, wanted, refused in CASES:
            spec = {**BASE, **changes, "mode": mode}
            try:
                _case(name, spec, wanted, refused, counts, all_exports)
            except Exception as error:
                counts["failures"].append(f"{name}: {type(error).__name__} {str(error)[:100]}")
            else:
                counts["passed"] += 1
    return {"digest": DIGEST, "modes": modes}


def project_reference():
    """Like-for-like U in the first R+1 of a synthetic R+2, in P19 and P20."""
    import guide_files
    from stepped_levels import propose

    result = {}
    for mode in ("standard", "balanced"):
        project = propose(width=8, depth=10, court_width=3, court_depth=4, side="right",
                          balanced=mode == "balanced", heights=(3, 3, 3),
                          profile=dict(reception="modern", kitchen="open", privacy=False))
        variants = project["variants"]
        require(len(variants) == 3, "missing R+2 variants")
        floor = variants[0]["floors"][1]
        s = floor["level"]["stairs"]
        x, y, r, top = s["box"]
        require((r-x, top-y, s["risers"], s["going_mm"], s["landing_mm"]) ==
                (2100, 4000, 18, 280, 1660), "project stairs changed")
        with pdfium.PdfDocument(guide_files.pdf(floor)) as pdf:
            w, h = pdf[0].get_size()
            require(len(pdf) == 1 and abs(w*25.4/72-420) < .01 and abs(h*25.4/72-297) < .01, "PDF A3")
        doc = ezdxf.read(StringIO(guide_files.dxf(floor).decode("utf-8")))
        audit = doc.audit()
        require(doc.units == 4 and not audit.errors and not audit.fixes, "project DXF")
        groups = doc.modelspace().groupby("layer")
        steps = groups["SMK-MARCHES"]
        require(len(steps) == s["risers"] and len(groups["SMK-REPERES-ESCALIER"]) == 2,
                "project stair projection")
        result[mode] = dict(variants=len(variants), reservation=[r-x, top-y], risers=len(steps),
                            going=s["going_mm"], pdf_a3=True, dxf_mm=True,
                            stair_numbers=len(groups.get("SMK-NUMEROS", [])),
                            elevation="SMK-ELEVATION" in groups, section="SMK-COUPE" in groups)
    return {"project": result}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--project", action="store_true", help="Check the pre-existing R+2 exports")
    group.add_argument("--all-exports", action="store_true", help="Read back files for every accepted option")
    args = parser.parse_args()
    result = project_reference() if args.project else exercise(all_exports=args.all_exports)
    print(json.dumps(result, ensure_ascii=False))
    if any(m["failures"] for m in result.get("modes", {}).values()):
        raise SystemExit(1)
