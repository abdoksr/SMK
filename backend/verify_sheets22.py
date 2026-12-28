"""Offline acceptance on synthetic P21 data. No database or external service."""
import io
import json
import os
import re
from secrets import token_hex
from zipfile import ZipFile

import ezdxf
import pypdfium2 as pdfium

import guide_service as service
from building_readback import signature
from verify_building21 import inspect, study
from verify_stairs20 import require


def audit(raw, stack):
    files = exterior = 0
    with ZipFile(io.BytesIO(raw)) as z:
        require(z.testzip() is None, "ZIP")
        with pdfium.PdfDocument(z.read("Planches.pdf")) as pdf:
            pages = len(pdf)
            require(pages == 2*len(stack)+1, "Missing sheet")
            for index in range(pages):
                w, h = pdf.get_page_size(index)
                require(abs(w*25.4/72-420)<.02 and abs(h*25.4/72-297)<.02, "A3")
        for name in sorted(z.namelist()):
            if not name.endswith(".dxf"):
                continue
            content = z.read(name)
            doc = ezdxf.read(io.StringIO(content.decode("utf-8")))
            result = doc.audit()
            require(doc.units == 4 and not result.errors and not result.fixes, "DXF audit or unit")
            files += 1
            if "/" in name or name == "Coupe.dxf":
                continue
            plan = stack[int(name[:2])-1]
            require(signature(content)==signature(z.read("Presentation/"+name)), "Views diverged")
            dims = doc.modelspace().query('DIMENSION[layer=="SMK-COTES"]')
            require(len(dims)==len(plan["dimensions"]), "Missing dimension")
            for dim in dims:
                vert = dim.dxf.angle == 90
                position = dim.dxf.defpoint[0 if vert else 1]
                limit = plan["width" if vert else "depth"]*1000
                require(position < 0 or position > limit, "Interior dimension")
                exterior += 1
        # The low-rise through-living option adds native opening dimensions.
        # Keep the P21 floor and check the model's full, exact inventory.
        intended = sum(len(p["dimensions"]) for p in stack)
        require(files==pages and exterior==intended and exterior>=90, "P21 count")
    return dict(a3=pages, dxf=files, exterior=exterior)


def project(balanced, output=None):
    key, scope = token_hex(), dict(project_id="synthetic", owner_id="local")
    proposal = study(balanced, stair_kind="l")
    result, variants = service.evaluate(proposal, key, scope)
    require(len(variants)==3, "Variant count")
    for stack in variants:
        inspect(stack)
    choice = service.Choice(**proposal.model_dump(), token=result["token"], index=0, confirmed=True)
    for style in ("presentation", "technique"):
        choice = choice.model_copy(update={"sheet_style":style})
        view = service.serve(choice, key, scope, "preview")
        require(view["sheet_style"]==style and len(view["floors"])==4 and
                view["section_svg"] and all("<svg" in p["svg"] for p in view["floors"]), "Preview")
    data = service.serve(choice, key, scope, "building")
    counts = audit(data, variants[0])
    returned = service.serve(choice, key, scope, "check", data)
    require(returned["ok"] and len(returned["levels"])==4, "DXF return")
    if output is not None:
        label = "Equilibre" if balanced else "Standard"
        (output / f"SMK-P22-R2-{label}.zip").write_bytes(data)
        with ZipFile(io.BytesIO(data)) as z:
            (output / f"SMK-P22-R2-{label}.pdf").write_bytes(z.read("Planches.pdf"))
    return dict(variants=len(variants), previews=8, returned=len(returned["levels"]), **counts)


def run(output=None):
    revision = os.environ.get("SMK_P15_BENCH", "sheets:local")
    require(re.fullmatch("sheets:(local|[a-f0-9]{40})", revision), "Missing reference")
    for mode in ("standard", "balanced"):
        metrics = dict(revision=revision, mode=mode, **project(mode=="balanced", output))
        print("SMK-P22", json.dumps(metrics, separators=(",",":")), flush=True)


if __name__ == "__main__":
    run()
