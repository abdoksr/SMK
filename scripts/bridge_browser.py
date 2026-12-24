"""Local Playwright check, with no live Archicad or Windows dependencies."""
from io import BytesIO
import json
from zipfile import ZipFile

from playwright.sync_api import expect


def exercise_bridge(page, download):
    if not page.url.startswith("http://127.0.0.1:3121/org/projects/"):
        raise ValueError("Local project fixture required")
    find = page.get_by_test_id
    find("archicad-open").click()
    with ZipFile(BytesIO(download(find("archicad-kit")))) as kit:
        assert kit.testzip() is None
        assert set(kit.namelist()) == {"SMK-Archicad.py", "Lire-la-maquette.cmd", "Guide.txt"}
        assert b"127.0.0.1" in kit.read("SMK-Archicad.py")
    report = dict(format="smk.archicad.1", version=28, build=3000, created_at="2026-12-24T09:10:00Z",
                  counts=dict(Wall=6, Door=2, Window=2, Slab=1, Roof=1, Column=0, Beam=0, Zone=2),
                  measured_zones=1, area_m2=24.5)

    def select(row):
        find("archicad-file").set_input_files({"name": "maquette.json", "mimeType": "application/json",
                                               "buffer": json.dumps(row).encode()})

    select(dict(report, name="rejected"))
    expect(find("archicad-error")).to_be_visible()
    select(report)
    expect(find("archicad-preview")).to_contain_text("1/2")
    expect(find("archicad-history")).to_have_count(0)
    find("archicad-attach").click()
    expect(find("archicad-history")).to_contain_text("Archicad 28")
    assert find("archicad-bridge").evaluate("e => e.scrollWidth <= e.clientWidth + 1")
    select(report)
    find("archicad-attach").click()
    expect(find("archicad-status")).to_contain_text("déjà rattaché")
    find("archicad-open").click()
    print("OK · Archicad kit, strict preview, confirmed aggregate and deduplicated import", flush=True)
