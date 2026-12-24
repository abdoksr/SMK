"""Verify user-reviewed studies and the Archicad kit on the local fictional project."""
import subprocess
from pathlib import Path
from io import BytesIO

from PIL import Image
from playwright.sync_api import expect
from bridge_browser import exercise_bridge


FIXTURES = Path(__file__).resolve().parents[1] / "backend/tests"
LOCAL_API = "http://127.0.0.1:8121/api/org/projects/"


def _post(page, button, action, prefix="design-"):
    """Observe the real request. Do not stub the parser, the solver or the exporter."""
    with page.expect_response(lambda r: r.url.startswith(LOCAL_API) and r.url.endswith("/design/" + action)
                              and r.request.method == "POST", timeout=45000) as event:
        page.get_by_test_id(prefix + button).click()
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
    # The four compound sentences expand to six distinct active clauses.
    expect(constraints).to_have_text([
        "Entrée au nord", "séjour et chambre parentale au sud", "Cuisine ouverte sur le séjour",
        "WC séparé", "sans accès direct depuis le séjour ou la cuisine",
        "Chaque chambre a une fenêtre et un accès par le dégagement",
    ])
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
    print("OK · apartment brief, 9 rooms, 100 m², six active clauses, no stale rooms", flush=True)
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
    _stack_and_import(page, download, screenshot)


def _verify_exports(find, download, room_count, prefix="design-"):
    dxf = download(find(prefix + "dxf"))
    records = [line.strip() for line in dxf.decode("utf-8").splitlines()]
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
    pdf = download(find(prefix + "pdf"))
    assert pdf.startswith(b"%PDF-")
    body = subprocess.check_output(["pdftotext", "-", "-"], input=pdf).decode()
    assert "Entrée" in body and "Séjour" in body
    with Image.open(BytesIO(download(find(prefix + "png")))) as image:
        assert image.format == "PNG" and min(image.size) > 200
        image.verify()
    return dxf


def _architecture(page, download, screenshot):
    """End-to-end checks on the same unedited programmes used in the API tests."""
    find = page.get_by_test_id
    find("design-example-more").select_option("dialogue")
    pending = _post(page, "analyse", "analyse").json()
    assert pending["dialogue"]["questions"]
    find("dialogue-answer").fill("Cloisons 10 cm")
    corrected = _post(page, "dialogue-send", "dialogue", prefix="").json()
    assert corrected["envelope"]["partition"] == .1 and len(corrected["rooms"]) == 4
    expect(find("dialogue-history")).to_be_visible()
    import json
    batch = json.loads((FIXTURES/"bench212.json").read_text(encoding="utf-8"))
    for label in ("A06","A12","A13","A14","A15"):
        source, count, _ = batch["programs"][label]
        find("design-text").fill(source)
        _post(page,"analyse","analyse")
        verified = _post(page,"feasibility","feasibility").json()
        assert verified["feasible"] and not any("geometry" in v for v in verified["variants"]), label
        expect(find("design-draw")).to_be_disabled()
        find("design-confirm").check()
        example = _post(page,"draw","preview").json()
        assert len(example["cells"]) == count
        if label == "A06":
            _verify_exports(find,download,count)
            screenshot("design212-shallow")
        if label == "A12":
            assert any(not o["b"] and o["kind"]=="door" and o["box"][2]==11000 for o in example["openings"])
    print("OK · lateral door, shallow T2, closed kitchen, office and two wet rooms in the app",flush=True)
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
        assert report["feasible"] and len(report["variants"]) == 3, (name, report["issues"])
        expect(find("design-metrics").first).to_be_visible()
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
        dxf = _verify_exports(find, download, count)
        if name == "studio":
            _workstation(page, download, dxf)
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

    _revision(page, download, screenshot, plan, dxf)
    _graphical(page, download, screenshot, plan)
    # Reopening the saved parent returns the trimmed text validated by the API.
    text = text.strip()
    expect(find("design-text")).to_have_value(text)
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
    _advanced(page, download, screenshot)


def _advanced(page, download, screenshot):
    find = page.get_by_test_id
    for example in ("interior", "villa", "office", "L", "U", "patio"):
        find("design-example-more").select_option(example)
        parsed = _post(page, "analyse", "analyse").json()
        variants = _post(page, "feasibility", "feasibility").json()["variants"]
        assert 2 <= len(variants) <= 3 and variants[0]["extended"] == example
        find("design-confirm").check()
        plan = _post(page, "draw", "preview").json()
        assert plan["id"] == variants[0]["id"]
        expect(find("architecture-svg")).to_be_visible()
        if example == "patio":
            assert plan["indoor_area"] < plan["area"]
            _verify_exports(find, download, len(parsed["rooms"]))
            screenshot("design29-patio")
        print("OK · V2.9", example, len(variants), flush=True)

    find("design-text").fill((FIXTURES / "appartement_b.txt").read_text(encoding="utf-8"))
    _post(page, "analyse", "analyse")
    _post(page, "feasibility", "feasibility")
    find("design-variant-2").check()
    find("design-confirm").check()
    plan = _post(page, "draw", "preview").json()
    _post(page, "revision-start", "save", prefix="")
    expect(find("revision-protect")).to_be_checked()
    expect(find("dialogue-history")).to_contain_text("Chambre parentale")
    find("revision-instruction").fill(
        "Déplace la cuisine près de l’entrée, agrandis la chambre parentale de 3 m², "
        "ajoute un dressing et conserve le salon ainsi que les murs extérieurs.")
    assert not _post(page, "propose", "revision/propose", prefix="revision-").json()["feasible"]
    find("revision-protect").uncheck()
    proposal = _post(page, "propose", "revision/propose", prefix="revision-").json()
    assert len(proposal["variants"][0]["tradeoffs"]) == 2
    find("revision-confirm").check()
    expect(find("revision-preview")).to_be_disabled()
    find("revision-accept-tradeoffs").check()
    child = _post(page, "preview", "revision/preview", prefix="revision-").json()
    assert child["geometry"]["walls"] == plan["geometry"]["walls"]
    expect(find("revision-result").get_by_test_id("architecture-svg")).to_be_visible()
    _verify_exports(find, download, len(plan["cells"]), prefix="revision-")
    screenshot("design29-combined")
    print("OK · V2.9 compound revision, protected rooms, explicit consent and exports", flush=True)


def _select_dxf(find, dxf, state):
    find("archicad-dxf").set_input_files({"name": "essai.dxf", "mimeType": "application/dxf", "buffer": dxf})
    expect(find("archicad-dxf-result")).to_have_attribute("data-state", state)


def _workstation(page, download, dxf):
    """Exercise the local review form with synthetic measurements, without running Archicad."""
    find = page.get_by_test_id
    find("archicad-open").click()
    find("archicad-test").click()
    _select_dxf(find, dxf, "ok")
    find("archicad-width").fill("7")
    find("archicad-depth").fill("5000")
    expect(find("archicad-scale")).to_have_attribute("data-state", "mismatch")
    expect(find("archicad-receipt")).to_have_count(0)
    find("archicad-width").fill("7000")
    expect(find("archicad-scale")).to_have_attribute("data-state", "ok")
    find("archicad-return").set_input_files({"name":"local.dxf","mimeType":"application/dxf","buffer":dxf})
    expect(find("archicad-return-result")).to_have_attribute("data-state","ok")
    find("archicad-version").fill("28")
    expect(find("archicad-receipt")).to_be_disabled()
    for key in ("layers", "annotations", "openings"):
        find("archicad-review-" + key).check()
    record = download(find("archicad-receipt")).decode("utf-8-sig")
    assert "7000 × 5000 mm" in record and "Archicad 28" in record
    find("cad-software").select_option("AutoCAD")
    expect(find("archicad-receipt")).to_have_count(0)
    expect(find("archicad-width")).to_have_value("")
    find("archicad-width").fill("7000")
    find("archicad-depth").fill("5000")
    find("archicad-version").fill("2025")
    for key in ("layers", "annotations", "openings"):
        find("archicad-review-" + key).check()
    receipt = download(find("archicad-receipt")).decode("utf-8-sig")
    assert "AutoCAD 2025" in receipt and "Archicad 28" not in receipt
    find("archicad-open").click()
    print("OK · local Archicad form, studio DXF, synthetic dimensions, review and receipt", flush=True)


def _revision(page, download, screenshot, plan, source_dxf):
    """From a confirmed unsaved apartment to a separate, exportable revised version."""
    find = page.get_by_test_id

    def post(button, action=None):
        return _post(page, button, action or "revision/" + button, prefix="revision-")

    source = post("start", "save").json()["id"]
    expect(find("revision-lock-envelope")).to_be_checked()
    entry = next(c for c in plan["cells"] if c["role"] == "entry")
    target = next(c for c in plan["cells"] if c["name"] == "Chambre 2")
    lock = find(f"revision-lock-{entry['number']}")
    lock.check()
    instruction = "Ajoute une fenêtre dans la chambre 2"
    find("revision-instruction").fill(instruction)
    blocked = post("propose").json()
    assert not blocked["feasible"] and blocked["issues"][0]["id"] == "SHELL"
    expect(find("revision-report")).to_contain_text("verrouillées")
    expect(find("revision-confirm")).to_have_count(0)
    expect(find("revision-save")).to_have_count(0)
    find("revision-lock-envelope").uncheck()
    expect(find("revision-report")).to_have_count(0)
    report = post("propose").json()
    assert report["feasible"] and report["variants"], report["issues"]
    expect(find("revision-comparison").locator("tbody tr")).to_have_count(len(plan["cells"]))
    expect(find("revision-confirm")).not_to_be_checked()
    expect(find("revision-preview")).to_be_disabled()
    find("revision-confirm").check()
    preview = post("preview")
    sent = preview.request.post_data_json
    assert sent["source_id"] == source and sent["confirmed"] and sent["token"] == report["token"]
    assert sent["locked_rooms"] == [entry["number"]] and not sent["lock_envelope"]
    child = preview.json()
    assert child["revision"]["parent_id"] == source and child["id"] == report["variants"][0]["id"]
    assert entry == next(c for c in child["cells"] if c["number"] == entry["number"])
    old_windows = [o for o in plan["openings"] if o["kind"] == "window"]
    new_windows = [o for o in child["openings"] if o["kind"] == "window" and o not in old_windows]
    assert len(new_windows) == 1 and target["number"] in (new_windows[0]["a"], new_windows[0]["b"])
    expect(find("revision-result").get_by_test_id("architecture-svg")).to_be_visible()
    find("revision-compare").click()
    expect(find("revision-result")).to_contain_text("Avant")
    expect(find("revision-save")).to_have_count(0)
    find("revision-compare").click()
    find("architecture-svg").scroll_into_view_if_needed()
    screenshot("design28-revision")
    revised_dxf = _verify_exports(find, download, len(plan["cells"]), prefix="revision-")
    find("archicad-open").click()
    find("archicad-test").click()
    _select_dxf(find, source_dxf, "mismatch")
    _select_dxf(find, revised_dxf, "ok")
    find("archicad-open").click()
    saved = post("save").json()
    assert saved["id"] != source
    find("revision-open-saved").click()
    expect(find("design-saved-version")).to_contain_text(instruction)
    expect(find("design-feasibility")).to_have_count(0)
    expect(find("saved-dxf")).to_be_disabled()
    find("saved-confirm").check()
    _verify_exports(find, download, len(plan["cells"]), prefix="saved-")
    find("revision-start").click()
    expect(lock).to_be_checked()
    expect(find("revision-lock-envelope")).not_to_be_checked()
    find("revision-cancel").click()
    expect(find("saved-confirm")).not_to_be_checked()
    with page.expect_response(lambda r: r.url.startswith(LOCAL_API) and r.url.endswith("/design/history/" + source)
                              and r.request.method == "GET") as event:
        find("revision-parent").click()
    parent = event.value.json()["plan"]
    assert parent["id"] == plan["id"] and parent["openings"] == plan["openings"]
    expect(find("design-saved-version")).to_have_count(0)
    expect(find("design-dxf")).to_be_disabled()
    print("OK · locked façade, added window, revised DXF vs parent, linked history, consent and exports", flush=True)


def _stack_and_import(page, download, screenshot):
    """Use the real authenticated endpoints with fictional inputs only."""
    find = page.get_by_test_id
    find("design-mode-levels").click()
    for top in (1,2):
        find(f"levels-example-{top}").click()
        if top == 2:
            first = _post(page,"review","levels/review","levels-").json()
            find("levels-compact").check()
            expect(find("levels-confirm")).to_have_count(0)
        review = _post(page, "review", "levels/review", "levels-").json()
        assert review["feasible"] and len(review["floors"]) == top+1
        assert all("geometry" not in f for f in review["floors"])
        expect(find("levels-confirm")).not_to_be_checked()
        find("levels-confirm").check()
        result = _post(page, "preview", "levels/preview", "levels-").json()
        assert result["token"] == review["token"]
        if top == 2:
            assert review["token"] != first["token"]
            assert all(f["level"]["landing_depth_mm"] == 1000 for f in result["floors"])
            print("OK · compact plans reconfirmed, 10.20 m2 per floor",flush=True)
        for n, plan in enumerate(result["floors"]):
            find(f"levels-floor-{n}").click()
            expect(find("levels-architecture-svg")).to_be_visible()
            assert plan["level"]["elevation_mm"] == n*3000
            assert b"SMK-SURFACES" in download(find("levels-dxf"))
            assert download(find("levels-pdf")).startswith(b"%PDF")
        assert download(find("levels-png")).startswith(b"\x89PNG")
        model = download(find("levels-ifc"))
        assert model.count(b"=IFCBUILDINGSTOREY(") == top+1 and b"IFCSPACE(" in model
        screenshot("design210-levels-"+str(top))
        if top==2:
            assert model.count(b"=IFCSTAIRFLIGHT(")==4 and b"=IFCWINDOW(" in model
            find("stair-check").locator("summary").click()
            expect(find("stair-result")).to_contain_text("non vérifiée")
            for field,value in (("target",2100),("slab",200),("landing",250),("flight",300),("ceiling",1900)):
                find("stair-"+field).fill(str(value))
            expect(find("stair-result")).to_contain_text("2700")
            find("stair-route-1").click()
            expect(find("stair-result")).to_contain_text("manque 200")
            assert b"1900" in download(find("stair-svg"))
            find("stair-ceiling").fill("2600")
            expect(find("stair-result")).to_contain_text("objectif atteint")
            find("stair-result").scroll_into_view_if_needed()
            screenshot("design211-section")
            find("stair-check").locator("summary").click()
            find("levels-bim").locator("summary").click()
            canvas=find("levels-bim-canvas")
            expect(canvas).to_be_visible()
            canvas.evaluate("el=>el.scrollIntoView({block:'center'})")
            start=canvas.screenshot()
            canvas.press("ArrowLeft")
            find("levels-bim-spread").check()
            assert start!=canvas.screenshot()
            screenshot("design211-building")
            find("levels-bim-level").select_option("1")
            find("levels-bim-cut").check()
            assert start!=canvas.screenshot()
            screenshot("design211-cut")
            key=_post(page, "save","levels/save","levels-").json()["id"]
            page.reload()
            find("design-history").select_option(value=key)
            expect(find("levels-compact")).to_be_checked()
            expect(find("levels-reprint")).not_to_be_checked()
            expect(find("levels-ifc")).to_be_disabled()
            find("levels-reprint").check()
            assert b"IFCSTAIRFLIGHT" in download(find("levels-ifc"))
            find("stair-check").locator("summary").click()
            expect(find("stair-ceiling")).to_have_value("2600")
            find("stair-check").locator("summary").click()
            print("OK · V2.11 3D orbit, section, headroom, persisted floors and IFC reprint",flush=True)
    print("OK · V2.10 R+1 and R+2, five storeys, DXF, PDF, PNG and IFC", flush=True)
    find("design-mode-dxf").click()
    find("cad-example").click()
    expect(find("cad-original")).to_be_visible()
    raw = download(find("cad-original"))
    original = _post(page, "review", "cad/review", "cad-").json()
    assert original["feasible"] and len(original["cells"]) == 2
    find("cad-lock-1").check()
    expect(find("cad-name-1")).to_have_count(0)
    find("cad-lock-1").uncheck()
    find("cad-name-1").fill("Atelier modifié")
    find("cad-edge-1").select_option("east")
    find("cad-offset-1").fill("100")
    find("cad-dimension").check()
    updated = _post(page, "review", "cad/review", "cad-").json()
    assert len(updated["extras"]["dimensions"]) == 4
    assert [c["area"] for c in updated["cells"]] == [16, 15.2]
    assert updated["source_id"] == original["source_id"] and updated["token"] != original["token"]
    expect(find("cad-export")).to_be_disabled()
    find("cad-confirm").check()
    new = download(find("cad-export"))
    assert "Atelier modifié" in new.decode() and new != raw and download(find("cad-original")) == raw
    screenshot("design210-cad")
    cad_key=_post(page, "save","cad/save","cad-").json()["id"]
    find("cad-undo").click()
    expect(find("cad-offset-1")).to_have_value("")
    find("cad-redo").click()
    expect(find("cad-offset-1")).to_have_value("100")
    find("cad-file").set_input_files({"name":"copie.dxf","mimeType":"application/dxf","buffer":new})
    imported = _post(page, "review", "cad/review", "cad-").json()
    assert imported["cells"][0]["name"] == "Atelier modifié"
    page.reload()
    find("design-history").select_option(value=cad_key)
    expect(find("cad-name-1")).to_have_value("Atelier modifié")
    again = _post(page, "review", "cad/review", "cad-").json()
    assert [v["area"] for v in again["cells"]]==[16,15.2]
    print("OK · V2.11 DXF history, undo, redo, reopen, exact areas",flush=True)
    for mode in ("levels", "dxf"):
        find("design-mode-"+mode).click()
        viewport = page.viewport_size
        page.set_viewport_size({"width":390, "height":844})
        assert page.locator("main").evaluate("el=>el.scrollWidth <= el.clientWidth+1")
        page.set_viewport_size(viewport)
    find("design-mode-study").click()
    print("OK · V2.10 DXF file, cell lock, offset, confirmed copy, immutable original, mobile", flush=True)


def _graphical(page, download, screenshot, plan):
    find=page.get_by_test_id
    expect(find("comfort")).to_be_visible()
    find("revision-start").click()
    find("direct-toggle").click()
    find("revision-lock-envelope").uncheck()
    for target,offset in (("partition-6-5",20),("door-1",100),("window-2",-100)):
        find("direct-select").select_option(target)
        find("direct-offset").fill(str(offset))
        find("direct-add").click()
    find("direct-undo").click()
    expect(find("direct-moves")).not_to_contain_text("Fenêtre")
    find("direct-redo").click()
    expect(find("direct-moves")).to_contain_text("Fenêtre")
    proposal=_post(page,"propose","revision/propose","revision-")
    origin=proposal.request.post_data_json["source_id"]
    assert proposal.json()["feasible"]
    find("revision-confirm").check()
    edited=_post(page,"preview","revision/preview","revision-").json()
    assert edited["area"]==plan["area"] and edited["cells"][4]["area"]!=plan["cells"][4]["area"]
    find("direct-overlay").check()
    expect(find("direct-before")).to_be_visible()
    screenshot("design211-edit")
    assert b"IFCWALL(" in download(find("revision-ifc"))
    key=_post(page,"save","revision/save","revision-").json()["id"]
    find("revision-cancel").click()
    find("history-compare").locator("summary").click()
    find("history-version-0").select_option(value=origin)
    find("history-version-1").select_option(value=key)
    find("compare-show").click()
    expect(find("history-overlay")).to_be_visible()
    find("history-compare").locator("summary").click()
    print("OK · V2.11 partition, door, window, undo/redo, preview, IFC and overlay",flush=True)
