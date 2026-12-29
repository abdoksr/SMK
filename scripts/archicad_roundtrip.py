"""Screen synthetic DXFs through the actual browser readers without Archicad.

python scripts/archicad_roundtrip.py [--baseline /path/to/a/trusted/P18-checkout]
Only the optional trusted JS reader from the old checkout is executed. Both
readers see the same floor references, DXF bytes and perturbations. No uploads.
"""
import argparse
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import ezdxf
from ezdxf.math import Matrix44

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from archicad_reference import drawing_reference


def cases():
    from guide_files import dxf
    from guide_service import evaluate, Review
    from verify_p16 import CASES
    for case in (c for c in CASES if c.space == "I"):
        for balanced in (False, True):
            answers = dict(street=str(case.w), side=case.side, section="yes", use="home",
                           rooms=str(case.beds), privacy="no")
            turns = []
            for _ in range(16):
                req = Review(text=case.text, answers=turns, balanced=balanced)
                report, stacks = evaluate(req, "synthetic", {"project_id": "acceptance"})
                if not report.get("question"):
                    break
                key = report["question"]["key"]
                turns.append(dict(key=key, value=answers[key]))
            if not report["ready"] or len(stacks) != 3:
                raise ValueError(f"Missing options for {case.key}, balanced={balanced}")
            for index, stack in enumerate(stacks):
                if len(stack) != case.level + 2:
                    raise ValueError("Missing floors")
                for floor, plan in enumerate(stack):
                    name = f"{case.key}-{int(balanced)}-{index}-{floor}"
                    yield name, drawing_reference(plan), dxf(plan).decode("utf-8")


def mutations(text):
    doc = ezdxf.read(io.StringIO(text))
    if doc.audit().errors or doc.units != 4:
        raise ValueError("Invalid original")
    model = doc.modelspace()

    def write():
        output = io.StringIO()
        doc.write(output)
        return output.getvalue()

    yield "reserialized", write()
    doc.units = 6
    yield "unit", write()
    doc.units = 4
    for layer in ("MURS", "CLOISONS", "SURFACES", "PORTES", "FENETRES", "COUR", "LIMITES"):
        entity = next((e for e in model if e.dxf.layer == "SMK-"+layer
                       and e.dxftype() in ("LWPOLYLINE", "LINE")), None)
        if entity is not None:
            entity.translate(17, 0, 0)
            yield layer, write()
            entity.translate(-17, 0, 0)
    label = next(e for e in model.query('TEXT[layer=="SMK-TEXTES"]') if not e.dxf.text.isnumeric())
    old = label.dxf.text
    label.dxf.text = old + "é"
    yield "label", write()
    label.dxf.text = old
    label.translate(2, 0, 0)
    yield "label_position", write()
    label.translate(-2, 0, 0)
    model_strokes = [e for e in model if e.dxftype() in ("LWPOLYLINE", "LINE")]
    for e in model_strokes:
        e.translate(120, -90, 0)
    yield "offset", write()
    for e in model_strokes:
        e.transform(Matrix44.z_rotate(1.5707963267948966))
    yield "turn", write()

    # Test CAD rewrites without moving any edges or losing the closure flag.
    doc = ezdxf.read(io.StringIO(text))
    model = doc.modelspace()
    room = next(iter(model.query('LWPOLYLINE[layer=="SMK-SURFACES"]')))
    pts = list(room.get_points("xy"))
    a, b = pts[:2]
    room.set_points([a, ((a[0]+b[0])/2, (a[1]+b[1])/2), *pts[1:]], format="xy")
    yield "collinear", write()
    room.closed = False
    yield "open_room", write()
    room.closed = True
    room.set_points(pts, format="xy")
    # Split an open leaf/swing path into model-space LINEs. Never explode
    # a closed contour. Deliberate defects affect just one segment.
    path = next((e for e in model.query('LWPOLYLINE[layer=="SMK-PORTES"]') if not e.closed), None)
    if path is not None:
        segments = list(path.explode())
        yield "exploded", write()
        first = segments[0]
        first.translate(0, 0.1, 0)
        yield "shift_segment", write()
        first.translate(0, -0.1, 0)
        model.add_line(first.dxf.start, first.dxf.end, dxfattribs={"layer":"SMK-PORTES"})
        yield "extra_segment", write()
        model.delete_entity(segments[-1])
        yield "gap_equal_count", write()
        model.delete_entity(first)
        yield "gap", write()

    # Preserve all model geometry and labels. Mutate only a native dimension
    # or its style to catch false passes based on contours alone.
    doc = ezdxf.read(io.StringIO(text))
    model = doc.modelspace()
    dim = model.query('DIMENSION[layer=="SMK-COTES"]')[0]
    original = dim.dxf.text
    dim.dxf.text = "1000000"
    yield "falseLabel", write()
    dim.dxf.text = original
    dim.translate(25, 0, 0)
    yield "falseAnchor", write()
    dim.translate(-25, 0, 0)
    style = doc.dimstyles.get(dim.dxf.dimstyle)
    original_factor = style.dxf.dimlfac
    style.dxf.dimlfac = .1
    yield "falseFactor", write()
    style.dxf.dimlfac = original_factor
    model.delete_entity(dim)
    yield "missingDimension", write()


def benchmark(root, baseline, examples):
    # All files are synthetic. Process one batch with Node to keep startup cheap.
    for label, repo in (("current", ROOT), ("baseline", baseline)):
        if repo:
            shutil.copyfile(repo / "frontend/src/org/components/ArchicadDxf.js", root / (label+".mjs"))
    for name, ref, original in examples:
        if not ref:
            raise ValueError("Missing reference for " + name)
        (root / (name+".json")).write_text(json.dumps(ref))
        (root / (name+".original.dxf")).write_text(original)
        for key, text in mutations(original):
            (root / (name+"."+key+".dxf")).write_text(text)
    shutil.copyfile(ROOT / "scripts/archicad_roundtrip.mjs", root / "test.mjs")
    subprocess.run(["node", "test.mjs"], cwd=root, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        benchmark(Path(d), args.baseline, cases())
