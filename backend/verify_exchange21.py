"""P21 readback of SMK-generated files. Does not invoke a workstation or a BIM translator."""
from collections import Counter, defaultdict
from io import BytesIO, StringIO
import json
import re
from zipfile import ZipFile

import ezdxf
import pypdfium2 as pdfium
from shapely import Polygon

import building_exchange as exchange
from building_readback import compare, signature


def _require(test, failure):
    if not test:
        raise ValueError(failure)


def validate_ifc(stack, raw):
    """Check the writer's IFC4 subset. Never parse an uploaded IFC here."""
    _require(b"FILE_SCHEMA(('IFC4'));" in raw and b".LENGTHUNIT.,.MILLI.,.METRE." in raw, "IFC units")
    rows = {}
    groups = defaultdict(list)
    for key, kind, value in re.findall(r"^#(\d+)=(\w+)\((.*)\);$", raw.decode("ascii"), re.M):
        _require(key not in rows, "Repeated IFC index")
        refs = re.findall(r"#(\d+)", value)
        _require(all(k in rows for k in refs), "Broken IFC reference")
        rows[key] = (kind, value, refs)
        groups[kind].append(key)

    def point(key):
        kind, value, _ = rows[key]
        _require(kind == "IFCCARTESIANPOINT", "Missing point")
        return tuple(float(v) for v in value.strip("()").split(","))

    def axis(key):
        _require(rows[key][0] == "IFCAXIS2PLACEMENT3D", "Missing axis")
        return point(rows[key][2][0])

    def placement(key):
        coord = [0., 0., 0.]
        while key:
            kind, _, refs = rows[key]
            _require(kind == "IFCLOCALPLACEMENT", "Missing placement")
            coord = [a+b for a, b in zip(coord, axis(refs[-1]), strict=True)]
            key = refs[0] if len(refs) == 2 else None
        return coord

    def solids(product):
        _, _, refs = rows[product]
        x, y, z = placement(refs[0])
        _require(x == y == 0, "XY model origin")
        body, = rows[refs[1]][2]
        for solid in rows[body][2][1:]:
            kind, value, (profile, pos, _) = rows[solid]
            _require(kind == "IFCEXTRUDEDAREASOLID", "Unexpected representation")
            poly, = rows[profile][2]
            ring = [point(k) for k in rows[poly][2]]
            _require(ring[0] == ring[-1], "Open IFC boundary")
            a, b, c = axis(pos)
            _require(a == b == 0, "Translated extrusion")
            yield Polygon(ring), z+c, float(value.rsplit(",",1)[1])

    count = len(stack)
    _require(len(groups["IFCBUILDINGSTOREY"]) == count, "Storey count")
    for plan, storey in zip(stack, groups["IFCBUILDINGSTOREY"]):
        _, text, refs = rows[storey]
        z = plan["elevation_mm"]
        _require(placement(refs[0]) == [0,0,z] and float(text.rsplit(",",1)[1]) == z, "Level mismatch")
    _require(len(groups["IFCSTAIR"]) == count-1, "Stair count")
    _require(len(groups["IFCSTAIRFLIGHT"]) == 2*(count-1), "Flight count")
    _require(len(groups["IFCRELVOIDSELEMENT"]) == len(groups["IFCOPENINGELEMENT"]), "Opening count")
    expected_doors = sum(op["kind"] == "door" for f in stack for op in f["openings"])
    expected_windows = sum(op["kind"] == "window" for f in stack for op in f["openings"])
    _require(len(groups["IFCDOOR"]) == expected_doors and len(groups["IFCWINDOW"]) == expected_windows,
             "Infill count")

    parts = {r[0]: r[1:] for r in (rows[k][2] for k in groups["IFCRELAGGREGATES"])}
    shafts = []
    for key in groups["IFCRELVOIDSELEMENT"]:
        host, cut = rows[key][2]
        if rows[host][0] == "IFCSLAB":
            shaft, = solids(cut)
            shafts.append(shaft)
    _require(len(shafts) == count-1, "Shaft count")
    steps = 0
    for i, key in enumerate(groups["IFCSTAIR"]):
        plan = stack[i]
        stair = plan["level"]["stairs"]
        a, b, landing = parts[key]
        _require(rows[a][0] == rows[b][0] == "IFCSTAIRFLIGHT" and ".LANDING." in rows[landing][1],
                 "Flight aggregation")
        blocks = [*solids(a), *solids(landing), *solids(b)]
        _require(len(blocks) == stair["risers"]-1, "Tread count")
        z = plan["elevation_mm"]
        if stair.get("kind") == "l":
            _require(".QUARTER_TURN_STAIR." in rows[key][1], "Turn type")
            for step, (poly, bottom, h) in zip(stair["steps"], blocks, strict=True):
                _require(Polygon(step["polygon"]).equals(poly), "IFC tread outline")
                _require(abs(z+step["z"]-bottom-h) < .01, "IFC tread altitude")
            upper = stack[i+1]
            opening = Polygon(upper["level"]["stairs"]["opening_polygon"])
            shape, bottom, depth = shafts[i]
            _require(opening.equals(shape) and abs(upper["elevation_mm"]-bottom-depth) < .01 and
                     depth == stair["slab_mm"], "IFC stair opening")
        steps += len(blocks)
    return dict(storeys=count, stairs=count-1, treads_including_landings=steps,
                voids=len(shafts), doors=expected_doors, windows=expected_windows)


def _check_stair_dxf(model, stair):
    """Check coordinates against the source, even if both DXFs contain the same omission."""
    def xy(v):
        return v.x, v.y

    nosings = model.query('LINE[layer=="SMK-MARCHES"]')
    traced = Counter((xy(line.dxf.start), xy(line.dxf.end)) for line in nosings)
    expected = [s["nose"] for s in stair["steps"]]+[stair["exit"]]
    _require(traced == Counter(tuple(map(tuple, line)) for line in expected), "DXF nosings")
    labels = model.query('TEXT[layer=="SMK-NUMEROS-ESCALIER"]')
    numbers = Counter((s.dxf.text, xy(s.dxf.align_point)) for s in labels)
    marks = [s["label"] for s in stair["steps"]]+[stair["arrival_label"]]
    _require(numbers == Counter((f"{i:02}", tuple(p)) for i, p in enumerate(marks, 1)), "DXF labels")
    openings = model.query('LWPOLYLINE[layer=="SMK-TREMIE"]')
    _require(len(openings) == int(stair["down"]), "DXF void count")
    if stair["down"]:
        actual = openings.first
        _require(actual.closed and Polygon(actual.get_points("xy")).equals(Polygon(stair["opening_polygon"])),
                 "DXF void")


def exercise(stack, lang="fr"):
    """Read and perturb a full real archive. Count each check once."""
    raw = exchange.package(stack, lang)
    report = exchange.check(stack, lang, raw)
    _require(report["ok"], str(report))
    quarter = stack[0]["level"]["stairs"].get("kind") == "l"
    rejected = 0
    with ZipFile(BytesIO(raw)) as archive:
        with pdfium.PdfDocument(archive.read("Planches.pdf")) as doc:
            pages = len(doc)
            _require(pages == len(stack)+int(quarter), "Sheet count")
            for i in range(pages):
                sx, sy = doc.get_page_size(i)
                _require(abs(sx*25.4/72-420)<.02 and abs(sy*25.4/72-297)<.02, "Sheet format")
        ifc = validate_ifc(stack, archive.read("Maquette.ifc"))
        manifest = json.loads(archive.read("Manifeste.json"))
        for plan, level in zip(stack, manifest["levels"], strict=True):
            _require(level["elevation_mm"] == plan["elevation_mm"], "Manifest elevation")
            data = archive.read(level["file"])
            expected = signature(data)
            layers = ["SMK-MARCHES", "SMK-SENS-ESCALIER"]
            model = ezdxf.read(StringIO(data.decode())).modelspace()
            if quarter:
                _check_stair_dxf(model, plan["level"]["stairs"])
                layers.append("SMK-NUMEROS-ESCALIER")
                if level["slab_opening"]:
                    layers.append("SMK-TREMIE")
            for layer in layers:
                entity = model.query(f'*[layer=="{layer}"]').first
                _require(entity is not None, "Missing "+layer)
                entity.translate(20, 0, 0)
                temporary = StringIO()
                model.doc.write(temporary)
                entity.translate(-20, 0, 0)
                errors = compare(expected, temporary.getvalue().encode(), False)
                _require("Changed layer "+layer in errors, "Undetected offset "+layer)
                rejected += 1
    return dict(pdf_pages=pages, returned_dxf=len(report["levels"]), rejected_offsets=rejected, ifc=ifc)
