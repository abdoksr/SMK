"""V2.3 Finance scenarios for studio_browser's local and disposable test studio."""
from io import BytesIO

from PIL import Image
from playwright.sync_api import expect


def exercise_expenses(page, web, project_id, download, screenshot):
    if web != "http://127.0.0.1:3121":
        raise ValueError("Local acceptance only")
    find = page.get_by_test_id
    year = page.evaluate("new Date().getFullYear()")
    expenses = f"{web}/finance/depenses?project={project_id}"
    page.goto(expenses)
    find("expense-category-filter").select_option("ChatGPT")
    find("depenses-add-btn").click()
    expect(find("depenses-field-categorie")).to_contain_text("ChatGPT")
    expect(find("depenses-field-project_id")).to_contain_text("Villa Atlas")
    find("depenses-field-date").fill(f"{year - 1}-12-31")
    find("depenses-field-date_reglement").fill(f"{year}-01-02")
    find("depenses-field-montant_ht").fill("20")
    find("depenses-submit-btn").click()
    expect(find("depenses-row")).to_have_count(1)
    expect(find("expense-settlement")).to_contain_text(f"02/01/{year}")

    receipt = BytesIO()
    Image.new("RGB", (16, 16), "white").save(receipt, "PNG")
    find("depenses-justificatif-input").set_input_files({
        "name": "Reçu fictif.png", "mimeType": "image/png", "buffer": receipt.getvalue(),
    })
    expect(find("depenses-justificatif-download")).to_contain_text("Reçu fictif.png")
    expect(find("depenses-delete-btn")).to_have_count(0)
    assert download(find("depenses-justificatif-download")) == receipt.getvalue()

    find("depenses-serie-create").click()
    find("depenses-serie-debut").fill(f"{year}-01-31")
    find("depenses-serie-mois").fill("2")
    expect(find("depenses-serie-preview")).to_contain_text(f"/02/{year}")
    find("depenses-serie-submit").click()
    expect(find("depenses-echeance")).to_have_count(2)
    expect(find("depenses-row")).to_have_count(1)
    find("depenses-serie-confirm").first.click()
    expect(find("depenses-confirm-date")).to_have_value(f"{year}-01-31")
    expect(find("depenses-confirm-statut")).to_have_value("Impayée")
    find("depenses-confirm-ht").fill("21.5")
    find("depenses-serie-submit").click()
    expect(find("depenses-echeance")).to_have_count(1)
    expect(find("depenses-row")).to_have_count(2)
    screenshot("expenses")
    find("depenses-echeance").get_by_role("button", name="Écarter").click()
    find("depenses-serie-submit").click()
    expect(find("depenses-echeance")).to_have_count(0)
    page.reload()
    find("expense-category-filter").select_option("ChatGPT")
    expect(find("depenses-row")).to_have_count(2)
    assert download(find("depenses-justificatif-download")) == receipt.getvalue()

    page.goto(f"{web}/finance/rapports?project={project_id}&month={year}-01")
    row = find("rapport-category").filter(has_text="ChatGPT")
    expect(row.locator("td")).to_have_text(["ChatGPT", "1", "24,00 DH", "25,80 DH", "25,80 DH"])
    assert download(find("export-pdf-btn")).startswith(b"%PDF-")
    screenshot("expenses-january")
    page.goto(f"{web}/finance/tresorerie")
    find("tresorerie-mois").select_option("1")
    find("tab-tres-quotidien").click()
    expect(page.get_by_role("row").filter(has_text=f"{year}-01-02")).to_contain_text("24,00 DH")

    page.goto(f"{web}/finance/budget")
    field = find("budget-depenses-ChatGPT-0")
    expect(field).to_have_value("0")
    expect(page.locator('[data-testid^="budget-depenses-"][data-testid$="-0"]')).to_have_count(12)
    field.fill("33.25")
    with page.expect_response(lambda r: r.url.endswith(f"/api/budget/{year}") and r.request.method == "PUT") as event:
        find("budget-save-btn").click()
    assert event.value.ok
    page.reload()
    expect(field).to_have_value("33.25")
    print("OK · protected receipt, planned and confirmed expense, cross-year cash, report PDF, budget", flush=True)
