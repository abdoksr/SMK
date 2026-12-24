"""Verify user-reviewed studies and the Archicad kit on the local fictional project."""
import subprocess
from pathlib import Path
from io import BytesIO

from PIL import Image
from playwright.sync_api import expect
from bridge_browser import exercise_bridge


FIXTURES = Path(__file__).resolve().parents[1] / "backend/tests"
LOCAL_API = "http://127.0.0.1:8121/api/org/projects/"


def _post(page, button, action):
    """Observe the real request. Do not stub the parser, the solver or the exporter."""
    with page.expect_response(lambda r: r.url.startswith(LOCAL_API) and r.url.endswith("/design/" + action)
                              and r.request.method == "POST", timeout=45000) as event:
        page.get_by_test_id("design-" + button).click()
    response = event.value
    assert response.ok, (action, response.status, response.text()[:400])
    return response


def _studio(page, download, screenshot):
    """Save a V2.7 study via the local API, then reopen it in the V2.8 browser."""
    find = page.get_by_test_id
    text = (FIXTURES / "studio.txt").read_text(encoding="utf-8")
    find("design-text").fill(text)
    response = _post(page, "analyse", "analyse")
    # Reuse just this disposable local browser's test session, never a live account.
    url = response.url.removesuffix("analyse") + "save"
    assert url.startswith(LOCAL_API)
    study = dict(text=text, lang="fr", rooms=response.json()["rooms"], studio=True, width=7,
                 grouped=True, layout="horizontal", accepted_area=29.95)
    saved = page.request.post(url, data=study, max_redirects=0,
                              headers={"Authorization": response.request.header_value("authorization")})
    assert saved.ok, saved.status
    page.reload()
    find("design-history").select_option(value=saved.json()["id"])
    expect(find("design-total")).to_have_text("4 pièces · 30 m²")
    expect(find("room-name-1")).to_have_value("Séjour avec coin nuit")
    expect(find("room-name-3")).to_have_value("Salle d'eau avec WC")
    expect(find("design-envelope")).to_contain_text("7 × 5 m")
    expect(find("design-studio")).to_be_checked()
    expect(find("design-width")).to_have_count(0)
    find("design-draw").click()
    plan = find("design-plan")
    expect(plan).to_contain_text("29,95 m² utiles")
    expect(plan.locator("tbody tr")).to_have_count(4)
    svg = find("studio-svg")
    expect(svg.locator('[data-layer="walls"] polygon').first).to_be_visible()
    expect(svg.locator('[data-layer="partitions"] polygon').first).to_be_visible()
    for layer in ("windows", "doors"):
        expect(svg.locator(f'[data-layer="{layer}"] polyline').first).to_be_attached()
    expect(find("studio-accept")).not_to_be_checked()
    for name in ("save", "pdf", "dxf"):
        expect(find("design-" + name)).to_be_disabled()
    plan.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
    screenshot("studio27")
    find("studio-accept").check()
    expect(find("design-save")).to_be_enabled()
    dxf = download(find("design-dxf")).decode("utf-8")
    records = [line.strip() for line in dxf.splitlines()]
    units = records.index("$INSUNITS")
    assert records[units+1:units+3] == ["70", "4"] and records[-1] == "EOF"
    assert all(s in records for s in ("SMK-MURS", "SMK-SURFACES", "Entrée", "Séjour avec coin nuit"))
    pdf = download(find("design-pdf"))
    assert pdf.startswith(b"%PDF-")
    body = subprocess.check_output(["pdftotext", "-", "-"], input=pdf).decode()
    assert "29,95" in body.replace(".", ",")
    print("OK · studio 7 × 5 m, 4 rooms, 30 → 29.95 m², consent, UTF-8 mm DXF and PDF", flush=True)


def exercise_design(page, download, screenshot):
    if not page.url.startswith("http://127.0.0.1:3121/org/projects/"):
        raise ValueError("Local project required")
    find = page.get_by_test_id
    find("tab-design").click()
    brief = Path(__file__).resolve().parents[1] / "backend/tests/appartement_b.txt"
    find("design-text").fill(brief.read_text(encoding="utf-8"))
    find("design-analyse").click()
    expect(find("design-total")).to_have_text("9 pièces · 100 m²")
    expect(find("room-name-4")).to_have_value("Chambre 2")
    expect(find("room-name-5")).to_have_value("Chambre 3")
    constraints = find("design-constraints").locator("li")
    expect(constraints).to_have_count(4)
    for instruction in constraints.all_text_contents():
        expect(page.get_by_text(instruction, exact=True)).to_have_count(1)
    expect(find("design-architecture")).to_be_checked()
    expect(find("design-plan")).to_have_count(0)
    # Reanalysing instructions only must not retain a previous schedule.
    find("design-text").fill("Contraintes : Entrée au nord.")
    find("design-analyse").click()
    expect(find("design-status")).to_contain_text("Aucune pièce reconnue")
    expect(find("room-name-0")).to_have_count(0)
    expect(find("design-draw")).to_have_count(0)
    print("OK · apartment brief, 9 rooms, 100 m², four separate constraints, no stale rooms", flush=True)
    find("design-task").select_option(index=1)
    assert find("design-text").input_value()
    find("design-example").click()
    find("design-analyse").click()
    expect(find("design-total")).to_contain_text("5 pièces · 70 m²")
    expect(page.get_by_text("Prévoir un accès au jardin", exact=True).first).to_be_visible()
    expect(find("design-draw")).to_be_disabled()
    expect(find("design-feasibility")).to_be_disabled()
    expect(find("design-confirm")).to_have_count(0)
    find("design-architecture").uncheck()
    expect(find("design-scope")).to_contain_text("ne sont pas appliquées")
    find("design-width").fill("10")
    find("design-draw").click()
    plan = find("design-plan")
    expect(plan).to_contain_text("10 × 7 m")
    expect(plan.locator("svg rect")).to_have_count(5)
    plan.scroll_into_view_if_needed()
    screenshot("design")
    dxf = download(find("design-dxf"))
    assert b"SMK-ZONES" in dxf and b"1 UNIT = 1 mm" in dxf and dxf.endswith(b"EOF\r\n")
    pdf = download(find("design-pdf"))
    assert "70.00" in subprocess.check_output(["pdftotext", "-", "-"], input=pdf).decode()
    find("design-save").click()
    expect(find("design-status")).to_contain_text("enregistrée")
    expect(find("design-history").locator("option")).to_have_count(2)
    find("design-save").click()
    expect(find("design-status")).to_contain_text("enregistrée")
    expect(find("design-history").locator("option")).to_have_count(2)
    find("room-area-0").fill("25")
    expect(plan).to_have_count(0)
    expect(find("design-total")).to_contain_text("71 m²")
    find("design-layout").select_option("vertical")
    find("design-draw").click()
    expect(plan).to_contain_text("71 m²")
    find("design-save").click()
    expect(find("design-history").locator("option")).to_have_count(3)
    page.reload()
    find("design-history").select_option(index=2)
    expect(plan).to_contain_text("70 m²")
    viewport = page.viewport_size
    page.set_viewport_size({"width":390,"height":844})
    plan.scroll_into_view_if_needed()
    assert plan.evaluate("el => el.scrollWidth <= el.clientWidth + 1 && document.querySelector('main').scrollWidth <= 391")
    screenshot("design-mobile")
    exercise_bridge(page, download)
    page.set_viewport_size(viewport)
    print("OK · assistant, editable schedule, 2D variants, DXF, PDF, reload and mobile", flush=True)

    _studio(page, download, screenshot)
    _architecture(page, download, screenshot)


def _verify_exports(find, download, room_count):
    records = [line.strip() for line in download(find("design-dxf")).decode("utf-8").splitlines()]
    units = records.index("$INSUNITS")
    assert records[units + 1:units + 3] == ["70", "4"] and records[-1] == "EOF"
    assert all(name in records for name in ("SMK-MURS", "SMK-SURFACES", "SMK-COTES", "DIMENSION", "Entrée"))
    # Count actual closed surface polylines, not layer declarations or dimensions.
    pairs = list(zip(records[::2], records[1::2]))
    starts = [i for i, pair in enumerate(pairs) if pair[0] == "0"]
    areas = []
    for start, end in zip(starts, starts[1:]):
        if pairs[start][1] != "LWPOLYLINE":
            continue
        tags = dict(pairs[start + 1:end])
        if tags.get("8") == "SMK-SURFACES":
            assert int(tags["70"]) & 1
            areas.append(tags)
    assert len(areas) == room_count
    pdf = download(find("design-pdf"))
    assert pdf.startswith(b"%PDF-")
    body = subprocess.check_output(["pdftotext", "-", "-"], input=pdf).decode()
    assert "Entrée" in body and "Séjour" in body
    with Image.open(BytesIO(download(find("design-png")))) as image:
        assert image.format == "PNG" and min(image.size) > 200
        image.verify()


def _architecture(page, download, screenshot):
    """End-to-end checks on the same unedited programmes used in the API tests."""
    find = page.get_by_test_id
    for name, count, area, width, depth in (
        ("studio", 4, 30, 7, 5), ("appartement_76", 8, 76, 11, 8), ("appartement_b", 9, 100, 13, 8.5),
    ):
        text = (FIXTURES / (name + ".txt")).read_text(encoding="utf-8")
        find("design-text").fill(text)
        analysis = _post(page, "analyse", "analyse").json()
        assert analysis["program"]["version"] == "2.8"
        expect(find("design-total")).to_have_text(f"{count} pièces · {area} m²")
        expect(find("design-architecture")).to_be_checked()
        expect(find("design-width")).to_have_value(str(width))
        expect(find("design-depth")).to_have_value(str(depth))
        expect(find("design-draw")).to_be_disabled()
        report = _post(page, "feasibility", "feasibility").json()
        assert report["feasible"] and report["variants"], (name, report["issues"])
        assert not any(row["status"] == "blocked" for row in report["requirements"])
        expect(find("design-requirements")).to_be_visible()
        expect(find("design-comparison").locator("tbody tr")).to_have_count(count)
        expect(find("design-confirm")).not_to_be_checked()
        expect(find("design-draw")).to_be_disabled()
        expect(find("design-plan")).to_have_count(0)
        if len(report["variants"]) > 1:
            find("design-confirm").check()
            find("design-variant-1").check()
            expect(find("design-confirm")).not_to_be_checked()
            find("design-variant-0").check()
        find("design-confirm").check()
        preview = _post(page, "draw", "preview")
        plan = preview.json()
        sent = preview.request.post_data_json
        assert sent["confirmed"] and sent["variant"] == report["variants"][0]["id"]
        assert sent["token"] == report["token"]
        assert plan["kind"] == "architecture" and (plan["width"], plan["depth"]) == (width, depth)
        assert len(plan["cells"]) == count
        for cell in plan["cells"]:
            actual = cell["area_mm2"] / 1_000_000 if "area_mm2" in cell else cell["area"]
            assert abs(actual / cell["requested"] - 1) <= .0500001, cell["name"]
        expect(find("design-plan").locator("tbody tr")).to_have_count(count)
        svg = find("architecture-svg")
        for key in ("walls", "partitions"):
            expect(svg.locator(f'[data-layer="{key}"] polygon').first).to_be_visible()
        for key in ("windows", "doors"):
            expect(svg.locator(f'[data-layer="{key}"] polyline').first).to_be_attached()
        svg.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
        screenshot("design28-" + name)
        _verify_exports(find, download, count)
        if name == "studio":
            item = _post(page, "save", "save").json()
            expect(find("design-status")).to_contain_text("enregistrée", timeout=20000)
            page.reload()
            find("design-history").select_option(value=item["id"])
            expect(svg).to_be_visible()
            for fmt in ("save", "png", "pdf", "dxf", "draw"):
                expect(find("design-" + fmt)).to_be_disabled()
            assert _post(page, "feasibility", "feasibility").json()["feasible"]
            expect(find("design-plan")).to_have_count(0)
            expect(find("design-confirm")).not_to_be_checked()
            find("design-confirm").check()
            viewport = page.viewport_size
            page.set_viewport_size({"width":390,"height":844})
            assert find("design-feasibility").evaluate(
                "el => el.closest('section').scrollWidth <= el.closest('section').clientWidth + 1 "
                "&& document.querySelector('main').scrollWidth <= 391")
            page.set_viewport_size(viewport)
            find("design-wall").fill("20 cm")
            expect(find("design-confirm")).to_have_count(0)
            expect(find("design-draw")).to_be_disabled()
        print(f"OK · V2.8 {area} m², envelope, ±5%, consent, SVG, DXF, PDF and PNG", flush=True)

    find("design-edit-open").click()
    find("design-edit-text").fill("Passe le séjour à 20 m²")
    proposal = _post(page, "edit-propose", "edit").json()
    assert proposal["index"] == 1 and proposal["area"] == 20
    expect(find("design-edit-proposal")).to_contain_text("28,00 m² → 20,00 m²")
    expect(find("room-area-1")).to_have_value("28")
    expect(find("design-plan")).to_be_visible()
    find("design-edit-apply").click()
    expect(find("room-area-1")).to_have_value("20")
    expect(find("design-text")).to_have_value(text)
    expect(find("design-variants")).to_have_count(0)
    expect(find("design-plan")).to_have_count(0)
    expect(find("design-confirm")).to_have_count(0)
    expect(find("design-draw")).to_be_disabled()
    print("OK · V2.8 local area edit, review, unchanged brief, stale preview discarded", flush=True)

    find("room-area-1").fill("150")
    expect(find("design-plan")).to_have_count(0)
    expect(find("design-confirm")).to_have_count(0)
    impossible = _post(page, "feasibility", "feasibility").json()
    assert not impossible["feasible"] and impossible["issues"]
    expect(find("design-issues").first).to_be_visible()
    expect(find("design-draw")).to_be_disabled()
    expect(find("design-plan")).to_have_count(0)
    find("design-depth").fill("")
    expect(find("design-feasibility")).to_be_disabled()
    expect(find("design-dxf")).to_have_count(0)
    print("OK · V2.8 impossible and incomplete studies blocked before drawing or export", flush=True)
