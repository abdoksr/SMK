"""Check the read-only setup path against the isolated French studio fixture."""
from io import BytesIO
from zipfile import ZipFile

from playwright.sync_api import expect


def exercise_readiness(page):
    if not page.url.startswith("http://127.0.0.1:3121/org/dashboard"):
        raise ValueError("Local studio_browser fixtures only")
    find = page.get_by_test_id
    external = []

    def watch(request):
        if request.method not in {"GET", "OPTIONS", "HEAD"} or "googleapis.com/drive" in request.url:
            external.append(request.method)

    page.on("request", watch)
    try:
        find("offline-open").click()
        expect(find("offline-list")).to_contain_text("Aucune archive vérifiée disponible")
        expect(find("offline-export")).to_have_count(0)
        find("offline-open").click()
        find("studio-readiness-open").click()
        expect(find("studio-readiness")).to_be_visible()
        expect(find("studio-checklists")).to_contain_text("0 / 11")
        project = find("quick-project").input_value()
        expect(find("studio-contract-link")).to_have_attribute("href", "/org/projects/" + project + "?tab=contracts")
        find("studio-digest-open").click()
        expect(find("studio-digest")).to_be_visible()
        assert "@" not in find("studio-digest").inner_text()
        with page.expect_download() as captured:
            find("studio-word-tags").click()
        download = captured.value
        assert download.suggested_filename == "SMK-AIDE-BALISES.docx"
        with ZipFile(BytesIO(download.path().read_bytes())) as doc:
            body = doc.read("word/document.xml")
            assert b"SANS VALEUR CONTRACTUELLE" in body and b"{{honoraires}}" in body
        assert not external, "Unexpected network write during setup review"
        find("studio-readiness-open").click()
    finally:
        page.remove_listener("request", watch)
    print("OK · studio setup checks, read-only mail preview, Word tag guide, no delivery or approval", flush=True)
