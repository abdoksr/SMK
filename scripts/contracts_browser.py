"""Exercise the two-step contract workflow on the local disposable studio."""
from io import BytesIO
import shutil
import subprocess

from docx import Document
from playwright.sync_api import expect


def exercise_contract_preview(page, download, screenshot, version, template=None):
    if not page.url.startswith("http://127.0.0.1:3121/org/projects/"):
        raise ValueError("Local project required")
    find = page.get_by_test_id
    review = find("contract-review")
    saved = find(f"contract-version-{version}")
    if template:
        bad = Document()
        bad.add_paragraph("{{champ_inconnu}} / {{client")
        buf = BytesIO()
        bad.save(buf)
        picker = find("contract-template")
        picker.set_input_files(dict(name="invalid.docx", mimeType="application/octet-stream", buffer=buf.getvalue()))
        find("generate-contract").click()
        expect(find("contract-diagnostics")).to_contain_text("champ_inconnu")
        expect(find("confirm-contract")).to_have_count(0)
        expect(saved).to_have_count(0)
        picker.set_input_files(dict(name="test.docx", mimeType="application/octet-stream", buffer=template))
        expect(review).to_have_count(0)
    find("generate-contract").click()
    expect(find("contract-preview-docx")).to_be_visible(timeout=55000)
    expect(saved).to_have_count(0)
    if not page.evaluate("navigator.pdfViewerEnabled === true"):
        expect(find("contract-download-help")).to_be_visible()
        expect(review.locator("iframe")).to_have_count(0)
    expect(find("confirm-contract")).to_be_disabled()
    expected = {fmt: download(find("contract-preview-" + fmt)) for fmt in ("docx", "pdf")}
    assert expected["pdf"].startswith(b"%PDF") and "Client fictif" in Document(BytesIO(expected["docx"])).paragraphs[0].text
    if shutil.which("pdftotext"):
        rendered = subprocess.run(["pdftotext", "-", "-"], input=expected["pdf"], capture_output=True,
                                  check=True, timeout=10).stdout.decode("utf-8")
        assert all(field in rendered for field in ("Client fictif", "Adresse fictive", "TF-ESSAI", "5000.00"))
    if template:
        review.scroll_into_view_if_needed()
        screenshot("contract-preview")
    find("accept-contract").check()
    find("confirm-contract").click()
    expect(saved).to_be_visible()
    expect(review).to_have_count(0)
    for fmt, raw in expected.items():
        assert download(find(f"contract-{version}-{fmt}")) == raw
    print(f"OK · contract V{version} matches inspected Word and PDF bytes", flush=True)
