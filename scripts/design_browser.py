"""Verify user-reviewed studies and the Archicad kit on the local fictional project."""
import subprocess
from pathlib import Path
from playwright.sync_api import expect
from bridge_browser import exercise_bridge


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
    expect(find("design-scope")).to_contain_text("cloisons")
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
