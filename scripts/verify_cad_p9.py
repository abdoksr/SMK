"""Offline comparison of SMK single-storey benchmark DXF/IFC pairs.

Run from the repository root. Requires the backend and IfcOpenShell (QA only).
The second pass reserializes both models in memory with independent readers.
This does not run a native CAD application or alter an SMK project.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from io import StringIO
from math import isclose
from pathlib import Path

import ezdxf
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.unit
from shapely import LineString, Polygon, box, union_all
from shapely.ops import polygonize_full

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
import architecture_files
import spatial_ifc


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(actual, target, label):
    require(isclose(actual, target, rel_tol=0, abs_tol=1e-6), f"{label}: {actual} != {target}")


def equal_shape(a, b, label):
    require(a.is_valid and b.is_valid and a.equals(b), f"Geometry mismatch: {label}")


def grouped(parts, label):
    pieces = list(parts)
    result = union_all(pieces)
    same(result.area, sum(p.area for p in pieces), f"{label} overlap (mm²)")
    return result


def dxf_polygon(item):
    require(
        item.dxftype() == "LWPOLYLINE" and item.closed and not item.has_arc,
        "Expected a closed linear contour",
    )
    points = list(item.vertices_in_wcs())
    require(all(v.z == 0 for v in points), "DXF contour outside ground plane")
    poly = Polygon([(v.x, v.y) for v in points])
    require(poly.is_valid and poly.area > 0, "Invalid DXF contour")
    return poly


def strokes(items):
    for item in items:
        if item.dxftype() == "LINE":
            pts = (item.dxf.start, item.dxf.end)
        else:
            require(item.dxftype() == "LWPOLYLINE" and not item.has_arc, "Unexpected opening symbol")
            pts = list(item.vertices_in_wcs())
            if item.closed:
                pts.append(pts[0])
        require(all(p.z == 0 for p in pts), "DXF symbol outside ground plane")
        yield LineString([(p.x, p.y) for p in pts])


def check_pockets(plan, partition, symbols):
    """Measure the panel return in the actual wall and read the arrow head."""
    pockets = [op for op in plan["openings"] if op.get("pocket")]
    if not pockets:
        return
    arrows = []
    for path in strokes(symbols):
        points = list(path.coords)
        if len(points) == 5 and points[1] == points[3] and points[0] != points[-1]:
            tip = points[1]
            if min(points[2][0], points[4][0]) > tip[0]:
                arrows.append((tip, "left"))
            elif max(points[2][0], points[4][0]) < tip[0]:
                arrows.append((tip, "right"))
    returns = []
    for op in pockets:
        x, y, r, t = op["box"]
        directions = [d for (u, v), d in arrows if x < u < r and y - (t - y) < v < t + (t - y)]
        require(directions == [op["pocket"]], "Missing or reversed pocket arrow")
        depth = op["clear"] + 50
        reserve = box(x - depth, y, x, t) if directions[0] == "left" else box(r, y, r + depth, t)
        require(partition.covers(reserve), "Pocket has insufficient return")
        returns.append(reserve)
    grouped(returns, "Door pockets")


def read_dxf(doc, plan):
    require(doc.header.get("$INSUNITS") == 4, "DXF unit must be mm")
    audit = doc.audit()
    require(not audit.errors and not audit.fixes, "DXF damaged or repaired")
    layers = doc.modelspace().groupby("layer")
    rooms = {}
    for item in layers["SMK-SURFACES"]:
        contour = dxf_polygon(item)
        label, value, unit = item.get_xdata("SMK")
        require(label.value not in rooms and unit.value == "m²", "Room name or unit lost")
        same(value.value, contour.area / 1e6, "DXF net area (m²)")
        rooms[label.value] = contour
    require(
        Counter(rooms.keys()) == Counter(c["name"] for c in plan["cells"]),
        "DXF room names or accents changed",
    )
    sheet = doc.layouts.get("SMK-A3")
    labels = Counter(e.dxf.text for e in sheet.query('TEXT[layer=="SMK-TABLEAU"]'))
    require(not (Counter(rooms.keys()) - labels), "Names or accents changed on the A3 sheet")
    for cell in plan["cells"]:
        equal_shape(rooms[cell["name"]], Polygon(cell["polygon"]), cell["name"])
    walls = {}
    for key, layer in (("walls", "SMK-MURS"), ("partitions", "SMK-CLOISONS")):
        walls[key] = grouped((dxf_polygon(i) for i in layers[layer]), layer)
        equal_shape(walls[key], union_all([Polygon(p) for p in plan["geometry"][key]]), layer)
    for key, layer in (("doors", "SMK-PORTES"), ("windows", "SMK-FENETRES")):
        # Set equality is independent of stroke direction or splitting. The
        # production preflight also checks the complete original stroke list.
        expected = union_all([LineString(p) for p in plan["geometry"][key]])
        equal_shape(union_all(list(strokes(layers[layer]))), expected, layer)
    check_pockets(plan, walls["partitions"], layers["SMK-PORTES"])
    dims = layers["SMK-COTES"]
    require(
        all(i.dxftype() == "DIMENSION" and i.dxf.text in ("", "<>") for i in dims),
        "Exploded or overridden dimension",
    )
    measured = Counter(round(i.get_measurement(), 4) for i in dims)
    require(
        measured == Counter(round(abs(end - start), 4) for _, start, end, *_ in plan["dimensions"]),
        "Native DXF dimensions lost or rescaled",
    )
    return rooms, walls


def section(settings, element, level=1500, *, vertical=None):
    """Intersect the actual world-space mesh in SI metres with an XY plane.

    1.50 m is within both door and window voids in SMK's single-storey model.
    No inference from area quantities, insert points or bounding boxes.
    """
    mesh = ifcopenshell.geom.create_shape(settings, element)
    xyz, indices = mesh.geometry.verts, mesh.geometry.faces
    points = [tuple(x * 1000 for x in xyz[i : i + 3]) for i in range(0, len(xyz), 3)]
    if vertical is not None:
        same(min(p[2] for p in points), vertical[0], "Threshold or sill (mm)")
        same(max(p[2] for p in points), vertical[1], "Lintel (mm)")
    edges = []
    for i in range(0, len(indices), 3):
        a, b, c = (points[index] for index in indices[i : i + 3])
        cross = []
        for u, v in ((a, b), (b, c), (c, a)):
            if (u[2] <= level) != (v[2] <= level):
                w = (level - u[2]) / (v[2] - u[2])
                cross.append(tuple(round(u[j] + w * (v[j] - u[j]), 5) for j in (0, 1)))
        if len(cross) == 2 and cross[0] != cross[1]:
            edges.append(LineString(cross))
    faces, cuts, dangles, invalid = polygonize_full(edges)
    require(
        not faces.is_empty and cuts.is_empty and dangles.is_empty and invalid.is_empty,
        f"Broken or empty IFC section: {element.Name}",
    )
    # SMK extrusions in this corpus are simple solids. A void in a wall at the
    # section height is full thickness and splits the positive section in two.
    return grouped(faces.geoms, element.Name)


def quantity(element, key):
    values = [
        q[3]
        for r in element.IsDefinedBy
        if r.RelatingPropertyDefinition.is_a("IfcElementQuantity")
        for q in r.RelatingPropertyDefinition.Quantities
        if q.Name == key
    ]
    require(len(values) == 1, f"Missing or ambiguous {key}")
    return values[0]


def read_ifc(model, plan, rooms, walls):
    require(
        model.schema == "IFC4" and ifcopenshell.util.unit.calculate_unit_scale(model) == 0.001,
        "IFC4 length unit must be mm",
    )
    require(len(model.by_type("IfcBuildingStorey")) == 1, "Single-storey proof only")
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    spaces = model.by_type("IfcSpace")
    require(Counter(x.Name for x in spaces) == Counter(rooms.keys()), "IFC room names or accents changed")
    for obj in spaces:
        equal_shape(section(settings, obj), rooms[obj.Name], obj.Name)
        same(quantity(obj, "NetFloorArea"), rooms[obj.Name].area / 1e6, "IFC net area (m²)")
    width, depth = round(plan["width"] * 1000), round(plan["depth"] * 1000)
    extent = box(0, 0, width, depth)
    (slab,) = model.by_type("IfcSlab")
    equal_shape(section(settings, slab, -100), extent, "slab vs brief")
    layers = {"PARTITIONING": [], "STANDARD": []}
    for obj in model.by_type("IfcWall"):
        layers[obj.PredefinedType].append(section(settings, obj))
    for kind, layer in (("PARTITIONING", "partitions"), ("STANDARD", "walls")):
        equal_shape(grouped(layers[kind], kind), walls[layer], f"IFC cut vs DXF {layer}")
    expected = {box(*op["box"]).bounds: op for op in plan["openings"] if op["kind"] in ("window", "door")}
    require(
        len(expected) == sum(op["kind"] in ("window", "door") for op in plan["openings"]),
        "Duplicate source opening",
    )
    doors, windows = model.by_type("IfcDoor"), model.by_type("IfcWindow")
    widths = []
    for obj in doors + windows:
        (rel,) = obj.FillsVoids
        void = rel.RelatingOpeningElement
        (host,) = void.VoidsElements
        require(host.RelatingBuildingElement.is_a("IfcWall"), "Opening has no wall")
        # SMK's schematic vertical assumptions, not a regulatory criterion.
        vertical = (0 if obj.is_a("IfcDoor") else 900, 2100)
        same(obj.OverallHeight, vertical[1] - vertical[0], "Infill height (mm)")
        hole = section(settings, void, vertical=vertical)
        op = expected.pop(hole.bounds, None)
        require(
            op is not None and op["kind"] == ("door" if obj.is_a("IfcDoor") else "window"),
            "IFC opening moved, extra or wrong kind",
        )
        equal_shape(hole, box(*op["box"]), void.Name)
        panel = section(settings, obj, vertical=vertical)
        x, y, r, t = hole.bounds
        require(
            hole.covers(panel) and panel.centroid.distance(hole.centroid) <= 1e-6,
            "Infill shifted outside centre",
        )
        same(obj.OverallWidth, max(r - x, t - y), "IFC opening width (mm)")
        x, y, r, t = panel.bounds
        same(max(r - x, t - y), obj.OverallWidth, "IFC infill width (mm)")
        if obj.is_a("IfcDoor"):
            clear = quantity(obj, "ClearWidth")
            require(800 <= clear <= obj.OverallWidth, "Invalid IFC door clearance")
            same(clear, op["clear"], "IFC clear width (mm)")
            widths.append(clear)
    require(not expected and widths, "Missing openings")
    # Include physical passages through partitions but never count contact
    # lines between open rooms as floor or wall area.
    cuts = [box(*op["box"]) for op in plan["openings"] if box(*op["box"]).area > 0]
    complete = grouped([*rooms.values(), *walls.values(), *cuts], "source floor and wall cuts")
    equal_shape(complete, extent, "unallocated footprint")
    return {
        "width_mm": width,
        "depth_mm": depth,
        "rooms": len(rooms),
        "area_m2": round(sum(x.area for x in rooms.values()) / 1e6, 6),
        "doors": len(doors),
        "windows": len(windows),
        "min_clear_mm": min(widths),
    }


def verify_pair(plan, dxf, ifc):
    """Imported bytes, then a second read after a lossless library round-trip."""
    doc = ezdxf.readfile(dxf)
    model = ifcopenshell.open(str(ifc))
    first = read_ifc(model, plan, *read_dxf(doc, plan))
    stream = StringIO()
    doc.write(stream)
    stream.seek(0)
    reopened = ezdxf.read(stream)
    reread = ifcopenshell.file.from_string(model.to_string())
    second = read_ifc(reread, plan, *read_dxf(reopened, plan))
    require(first == second, "Round-trip altered counts or areas")
    return first


def generate_pair(plan, prefix, express=False):
    """Save synthetic source geometry, re-open both exports from disk."""
    reference = {k: plan[k] for k in ("cells", "width", "depth", "geometry", "openings", "dimensions")}
    prefix.with_suffix(".json").write_text(json.dumps(reference, ensure_ascii=False), encoding="utf-8")
    dxf, ifc = prefix.with_suffix(".dxf"), prefix.with_suffix(".ifc")
    dxf.write_bytes(architecture_files.dxf(plan, "fr"))
    ifc.write_bytes(spatial_ifc.export([plan], "fr"))
    prefix.with_suffix(".pdf").write_bytes(architecture_files.pdf(plan, "fr"))
    result = verify_pair(reference, dxf, ifc)
    if express:
        from scripts.check_ifc import verify

        verify(ifc)
    return result


def benchmark(folder, cases, mode, plans, express):
    from scripts.verify_diversity import CASES, load

    items = {i: case for i, case in enumerate(CASES, 1) if case[2] == "plan"}
    require(not cases or set(cases) <= items.keys(), f"Only drawing cases supported: {sorted(items)}")
    require(not plans or plans.is_dir(), "Expected a synthetic benchmark directory")
    folder.mkdir(parents=True, exist_ok=False)
    fields = [
        "program",
        "mode",
        "variant",
        "status",
        "reason",
        "express",
        "width_mm",
        "depth_mm",
        "rooms",
        "area_m2",
        "doors",
        "windows",
        "min_clear_mm",
    ]
    counts = Counter()
    with (folder / "cad.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fields, delimiter=";")
        writer.writeheader()
        for index, (name, _, _, text, width, depth) in items.items():
            if cases and index not in cases:
                continue
            for balanced in (False, True):
                group = "balanced" if balanced else "standard"
                if mode not in (group, "both"):
                    continue
                prefix = f"{index:02}{group[0]}"
                if plans:
                    series = {
                        i: json.loads(p.read_text(encoding="utf-8"))
                        for i in (1, 2, 3)
                        if (p := plans / f"{prefix}{i}.json").is_file()
                    }
                    issues = ["Missing source file"]
                else:
                    generated, issues = load(None, prefix, text, width, depth, balanced)
                    series = dict(enumerate(generated, 1))
                for i in sorted(set(series) | {1, 2, 3}):
                    stem = prefix + str(i)
                    row = {"program": name, "mode": group, "variant": stem, "express": express}
                    if i not in series:
                        row.update(status="MISSING", reason=" ".join(issues))
                    else:
                        try:
                            plan = series[i]
                            require(
                                (plan["width"], plan["depth"]) == (width, depth),
                                "Source dimensions differ from the brief",
                            )
                            data = generate_pair(plan, folder / stem, express)
                            row.update(status="OK", **data)
                        except (
                            ValueError,
                            RuntimeError,
                            KeyError,
                            TypeError,
                            OSError,
                            ezdxf.DXFError,
                        ) as exc:
                            # A failed pair never counts. Preserve evidence and test the others.
                            row.update(status="FAILED", reason=f"{type(exc).__name__}: {exc}")
                    writer.writerow(row)
                    fh.flush()
                    counts[row["status"]] += 1
                    print(stem, row["status"], row.get("reason", ""), flush=True)
    print(dict(counts))
    return int(bool(counts["MISSING"] or counts["FAILED"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Generate a synthetic campaign in a new directory")
    run.add_argument("output", type=Path)
    run.add_argument("--case", dest="cases", type=int, action="append", help="1-based benchmark index")
    run.add_argument("--mode", choices=("both", "standard", "balanced"), default="both")
    run.add_argument("--plans", type=Path, help="Saved synthetic JSONs from the SMK benchmark only")
    run.add_argument("--express", action="store_true", help="Also run scripts/check_ifc.py")
    check = sub.add_parser("compare", help="Strict read-back against a saved SMK reference")
    for key in ("reference", "dxf", "ifc"):
        check.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.command == "compare":
        reference = json.loads(args.reference.read_text(encoding="utf-8"))
        print(json.dumps(verify_pair(reference, args.dxf, args.ifc), ensure_ascii=False))
        return 0
    return benchmark(args.output, args.cases, args.mode, args.plans, args.express)


if __name__ == "__main__":
    raise SystemExit(main())
