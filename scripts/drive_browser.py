"""Inspect a synthetic Archicad header in a local browser without uploading any bytes."""
from hashlib import sha256
from playwright.sync_api import expect


def exercise_drive(page):
    if not page.url.startswith("http://127.0.0.1:3121/org/projects/"):
        raise ValueError("Local studio_browser fixtures only")
    find = page.get_by_test_id
    find("tab-overview").click()
    find("drive-plan-open").click()
    expect(find("drive-plan")).to_contain_text("Villa")
    expect(find("drive-plan")).to_contain_text("02 – APS")
    expect(find("drive-plan")).to_contain_text("Plans DWG")
    fixture = b"ROF FDB " + bytes(13 * 1024 * 1024 - 8)
    sent = []

    def watch(request):
        if request.method not in ("GET", "OPTIONS", "HEAD") or "googleapis.com/drive" in request.url:
            sent.append(request.method)

    page.on("request", watch)
    try:
        find("drive-plan-file").set_input_files({
            "name": "Exemple.pln", "mimeType": "application/octet-stream", "buffer": fixture,
        })
        expect(find("drive-plan-result")).to_contain_text("13 Mio", timeout=20000)
        expect(find("drive-plan-result")).to_contain_text("02 – APS")
        expect(find("drive-plan-digest")).to_have_text(sha256(fixture).hexdigest())
        assert find("drive-plan").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        find("drive-plan-clear").click()
        expect(find("drive-plan-result")).to_have_count(0)
        assert not sent, "Unexpected network write during local check"
    finally:
        page.remove_listener("request", watch)
    find("tab-documents").click()
    find("folder-aps").wait_for()
    print("OK · Drive plan and local 13 MiB PLN header + digest, no upload", flush=True)
