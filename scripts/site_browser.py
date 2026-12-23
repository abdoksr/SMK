"""Mobile site acceptance, using studio_browser's disposable studio only."""
from playwright.sync_api import expect


def exercise_site_mobile(page, download, screenshot, check_mobile):
    """Start from the project's site documents and leave the project open."""
    if not page.url.startswith("http://127.0.0.1:3121/org/projects/"):
        raise ValueError("Local project required")
    find = page.get_by_test_id
    find("folder-root").click()
    find("folder-aps").click()
    find("new-document-btn").click()
    find("document-title-input").fill("Maquette fictive")
    expect(find("document-folder-select")).to_have_value("aps")
    # Synthetic Archicad 17+ family signature only. Verify byte-for-byte storage.
    data = b"ROF FDB \x00SMK synthetic fixture"
    picker = find("document-file")
    picker.set_input_files(dict(name="Essai.pln", mimeType="application/octet-stream", buffer=data))
    find("submit-document").click()
    attachment = page.locator('[data-testid^="document-download-"]').filter(has_text="Essai.pln")
    assert download(attachment) == data

    find("new-document-btn").click()
    find("document-title-input").fill("Maquette externe")
    picker.set_input_files(dict(name="Grand.pln", mimeType="application/octet-stream", buffer=bytes(12_000_001)))
    expect(picker).to_have_value("")
    expect(find("submit-document")).to_be_disabled()
    expect(find("document-dialog").get_by_role("alert")).to_contain_text("lien privé")
    find("document-link-input").fill("http://storage.example.org/prive/Grand.pln")
    expect(find("submit-document")).to_be_disabled()
    url = "https://storage.example.org/prive/Grand.pln"
    find("document-link-input").fill(url)
    find("submit-document").click()
    card = page.locator('[data-testid^="document-card-"]').filter(has_text="Maquette externe")
    expect(card.get_by_role("link")).to_have_attribute("href", url)
    expect(card.get_by_role("link")).to_have_attribute("rel", "noopener noreferrer")
    expect(card.locator('[data-testid^="document-download-"]')).to_have_count(0)
    check_mobile(page, card)
    screenshot("mobile-pln")
    print("OK · mobile PLN round trip, size limit and private HTTPS reference", flush=True)

    find("tab-visits").click()
    register = find("site-reserves")
    opened = find("site-reserves-open")
    closed = find("site-reserves-closed")
    expect(opened).to_have_text("Ouvertes · 0")  # The previous specialist report is a draft.

    def new_visit(title, date):
        find("new-meeting-btn").click()
        find("meeting-title-input").fill(title)
        find("meeting-date-input").fill(date)
        find("submit-meeting").click()
        find("site-phase").fill("Suivi fictif")
        find("site-participants").fill("Entreprise fictive")
        for stage in ("before", "during", "after"):
            find("stage-" + stage).click()
            for check in page.locator('select[data-testid^="check-"]:visible').all():
                check.select_option("na")
            find("stage-" + stage).click()

    def lock_report():
        expect(find("site-draft-state")).to_have_text("Brouillon enregistré")
        find("site-final").click()
        expect(find("download-final-report")).to_be_visible()
        expect(find("site-save")).to_have_count(0)
        find("modal-close").click()

    opening = "Mur témoin à reprendre"
    review = "Reprise partielle"
    resolution = "Reprise terminée"
    new_visit("Visite initiale", "2026-12-02")
    find("stage-during").click()
    find("check-finish").select_option("issue")
    find("note-finish").fill(opening)
    find("owner-finish").fill("Entreprise témoin")
    find("due-finish").fill("2026-11-30")
    expect(find("site-retry")).to_be_visible()
    expect(find("note-finish")).to_have_value(opening)
    expect(find("site-final")).to_be_disabled()
    find("due-finish").fill("2026-12-15")
    expect(find("site-draft-state")).to_have_text("Brouillon enregistré")
    # No manual save. Reloading must restore the server's draft, not local state.
    page.reload()
    expect(opened).to_have_text("Ouvertes · 0")
    page.locator('[data-testid^="meeting-card-"]').filter(has_text="Visite initiale").click()
    find("stage-during").click()
    expect(find("note-finish")).to_have_value(opening)
    expect(find("due-finish")).to_have_value("2026-12-15")
    lock_report()
    expect(opened).to_have_text("Ouvertes · 1")
    expect(register.locator("summary")).to_contain_text("Entreprise témoin")

    follow = page.locator('textarea[data-testid^="follow-"]')
    new_visit("Contrôle de reprise", "2026-12-03")
    follow.fill(review)
    lock_report()
    expect(register.locator("summary")).to_contain_text("Reprise à suivre")
    new_visit("Levée témoin", "2026-12-04")
    expect(find("site-visit")).to_contain_text("Dernière reprise du 2026-12-03 · " + review)
    follow.fill(resolution)
    find("site-visit").get_by_role("checkbox", name="Réserve levée").check()
    lock_report()
    expect(opened).to_have_text("Ouvertes · 0")
    expect(closed).to_have_text("Levées · 1")
    closed.click()
    register.locator("summary").click()
    events = register.locator("ol li")
    expect(events).to_have_count(3)
    for index, note in enumerate((opening, review, resolution)):
        expect(events.nth(index)).to_contain_text(note)
    check_mobile(page, register)
    register.scroll_into_view_if_needed()
    screenshot("mobile-reserves")
    events.first.get_by_role("button").click()
    expect(find("download-final-report")).to_be_visible()
    expect(find("site-save")).to_have_count(0)
    expect(find("site-phase")).to_be_disabled()
    find("modal-close").click()
    print("OK · mobile draft recovery, automatic save, issue timeline, closure and locked source", flush=True)
