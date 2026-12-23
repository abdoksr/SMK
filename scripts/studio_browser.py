"""Browser acceptance on a fresh local MongoDB, using only fictional fixtures.

Run after a frontend build with REACT_APP_BACKEND_URL=http://127.0.0.1:8121.
Requires Playwright, Chromium, python-docx, Pillow and mongod. The backend
interpreter can be selected with SMK_TEST_PYTHON. Never accepts a remote target.
"""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.request import urlopen

from docx import Document
from PIL import Image
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
WEB = "http://127.0.0.1:3121"
API = "http://127.0.0.1:8121"
EMAIL = "recette@example.org"
DAY = "2026-12-01"


class Pages(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith(("/org", "/finance")):
            self.path = "/index.html"
        super().do_GET()

    def log_message(self, *args):
        pass


@contextmanager
def worker(cmd, **kwargs):
    process = subprocess.Popen(cmd, **kwargs)
    try:
        yield process
    finally:
        process.terminate()
        process.wait(timeout=15)


def exercise(page, org_pw, finance_pw):
    find = page.get_by_test_id
    page.set_default_timeout(9000)
    page.on("dialog", lambda dialog: dialog.accept())
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    def login(password):
        find("login-email").fill(EMAIL)
        find("login-password").fill(password)
        find("login-submit").click()
        expect(find("login-submit")).to_have_count(0)

    def download(button):
        with page.expect_download() as event:
            button.click()
        return event.value.path().read_bytes()

    def screenshot(key):
        if os.getenv("SMK_TEST_SCREENSHOTS"):
            page.screenshot(path=str(Path(os.environ["SMK_TEST_SCREENSHOTS"]) / (key + ".png")))

    page.goto(WEB + "/org/projects")
    login(org_pw)
    find("new-project-btn").click()
    find("project-name-input").fill("Villa Atlas · Essai")
    find("project-client-input").fill("Client fictif")
    find("drive-category").select_option("villa")
    find("submit-project").click()
    find("tab-contracts").wait_for()
    project = page.url
    find("tab-tasks").click()
    find("project-new-task").click()
    find("task-title").fill("Relire le plan de la villa")
    assert find("task-responsible_id").input_value()
    find("task-due_date").fill("2027-02-04")
    find("save-task").click()
    page.get_by_text("Relire le plan de la villa", exact=True).first.wait_for()
    page.goto(WEB + "/org/dashboard")
    find("quick-project").wait_for()
    screenshot("dashboard")
    find("tab-contracts").click()
    find("edit-contract-data").click()
    for key, value in dict(client_address="Adresse fictive", land_title="TF-ESSAI", land_area="200",
                           surface="RDC 90 m²", fees_mad="5000").items():
        find("edit-" + key).fill(value)
    find("save-project").click()
    expect(find("merge-value-honoraires").first).to_have_text("5000.00")
    screenshot("contract")
    doc, buf = Document(), BytesIO()
    tags = ["client", "adresse_client", "titre_foncier", "superficie_terrain", "superficie_projet", "honoraires"]
    doc.add_paragraph("EXERCICE FICTIF " + " | ".join("{{" + tag + "}}" for tag in tags))
    doc.save(buf)
    find("contract-template").set_input_files(dict(name="test.docx", mimeType="application/octet-stream", buffer=buf.getvalue()))
    find("generate-contract").click()
    word = Document(BytesIO(download(find("contract-1-docx"))))
    assert word.paragraphs[0].text == "EXERCICE FICTIF Client fictif | Adresse fictive | TF-ESSAI | 200.00 | RDC 90 m² | 5000.00"
    pdf = download(find("contract-1-pdf"))
    assert pdf.startswith(b"%PDF")
    for state in ("signed", "legalized", "endorsed"):
        button = find("contract-1-" + state)
        button.click()
        expect(button).to_have_count(0)
    find("attach-contract-1").click()
    find("document-category-select").select_option("contrat_vise")
    find("document-file").set_input_files(dict(name="Visa test.pdf", mimeType="application/pdf", buffer=pdf))
    find("submit-document").click()
    file = page.locator('[data-testid^="document-download-"]')
    assert download(file.first) == pdf
    find("generate-contract").click()
    find("contract-version-2").wait_for()
    print("OK · task, project settings, DOCX, PDF, two versions, states and attachment", flush=True)

    find("tab-documents").click()
    for name in ("admin", "contracts", "aps", "authorization", "3d", "execution", "site"):
        find("folder-" + name).wait_for()
    screenshot("folders")
    find("folder-aps").click()
    find("new-document-btn").click()
    find("document-title-input").fill("Plan APS")
    find("document-category-select").select_option("dwg")
    data = b"AC1032\x00synthetic test fixture"
    find("document-file").set_input_files(dict(name="Plan.dwg", mimeType="application/octet-stream", buffer=data))
    find("submit-document").click()
    assert download(file.first) == data
    page.locator('[data-testid^="move-document-"]').first.select_option("execution")
    expect(file).to_have_count(0)
    find("folder-root").click()
    find("folder-execution").click()
    assert download(file.first) == data
    print("OK · seven folders, DWG transfer and filing", flush=True)

    page.set_viewport_size(dict(width=390, height=844))
    find("tab-visits").click()
    find("open-site-library").click()
    find("review-finishes").click()
    expect(find("site-library").locator('[data-testid^="review-"]')).to_have_count(11)
    expect(find("site-library").locator('[data-testid^="approve-"]')).to_have_count(0)
    screenshot("library")
    find("modal-close").click()
    def visit(title):
        find("new-meeting-btn").click()
        find("meeting-title-input").fill(title)
        find("meeting-date-input").fill(DAY)
        find("submit-meeting").click()
        find("site-phases").wait_for()
        find("site-participants").fill("Architecte et entreprise fictive")
    visit("Inspection fictive")
    find("site-phases").click()
    find("phase-finishes").check()
    find("site-phases").click()
    find("stage-special").click()
    find("check-finishes_paint").select_option("issue")
    find("note-finishes_paint").fill("Reprise du mur A")
    find("owner-finishes_paint").fill("Entreprise fictive")
    find("due-finishes_paint").fill("2026-12-15")
    img = BytesIO()
    Image.new("RGB", (320, 180), "lightgrey").save(img, format="PNG")
    find("import-finishes_paint").set_input_files(dict(name="demo.png", mimeType="image/png", buffer=img.getvalue()))
    find("photo-caption").fill("Mur A")
    find("mark-box").click()
    overlay = find("photo-overlay")
    overlay.scroll_into_view_if_needed()
    rect = overlay.bounding_box()
    page.mouse.move(rect["x"] + 15, rect["y"] + 15)
    page.mouse.down()
    page.mouse.move(rect["x"] + 110, rect["y"] + 70, steps=3)
    page.mouse.up()
    expect(overlay.locator("rect")).to_have_count(1)
    screenshot("photo")
    find("site-save").click()
    expect(find("site-pdf")).to_be_enabled()
    expect(find("site-final")).to_be_disabled()
    assert download(find("site-pdf")).startswith(b"%PDF")
    find("modal-close").click()
    visit("Seconde visite · contrôles généraux")
    find("site-phase").fill("Visite témoin")
    for stage in ("before", "during", "after"):
        find("stage-" + stage).click()
        for check in page.locator('select[data-testid^="check-"]:visible').all():
            check.select_option("ok")
        find("stage-" + stage).click()
    find("site-save").click()
    find("site-final").click()
    assert download(find("download-final-report")).startswith(b"%PDF")
    expect(find("site-save")).to_have_count(0)
    find("modal-close").click()
    print("OK · mobile, 11 phases, issue, photo/annotation, draft and locked PDF", flush=True)

    find("tab-documents").click()
    expect(find("count-site")).to_have_text("2")
    expect(find("count-contracts")).to_have_text("3")
    find("folder-contracts").click()
    expect(find("file-contract-1")).to_contain_text("Visé")
    assert download(find("file-contract-1").get_by_text("PDF", exact=True)) == pdf
    find("folder-root").click()
    find("folder-site").click()
    visits = page.locator('[data-testid^="file-visit-"]')
    expect(visits).to_have_count(2)
    visits.filter(has_text="Inspection fictive").get_by_text("Consulter").click()
    page.get_by_text("Lecture seule", exact=True).wait_for()
    expect(find("site-save")).to_have_count(0)
    find("modal-close").click()
    print("OK · generated documents and read-only PV", flush=True)
    page.set_viewport_size(dict(width=1380, height=980))
    find("tab-finance").click()
    page.locator('a[href^="/finance/devis?project="]').click()
    login(finance_pw)
    expect(page).to_have_url(re.compile(r"/finance/devis\?project="))
    find("finance-project-filter").wait_for()
    pid = page.url.split("project=")[1]
    find("billing-client").click()
    find("projets-edit-btn").first.click()
    find("projets-field-client_id").click()
    page.get_by_role("option", name=re.compile("Créer la fiche")).click()
    find("projets-submit-btn").click()
    expect(find("projets-submit-btn")).to_have_count(0)
    for kind in ("devis", "paiements", "depenses"):
        if kind != "paiements":
            page.goto(WEB + "/finance/" + kind + "?project=" + pid)
        if kind == "devis":
            find("studio-issuer-open").click()
            find("studio-issuer-address").fill("Adresse de test")
            find("studio-issuer-ice").fill("FICTIF")
            find("studio-issuer-save").click()
            expect(find("studio-issuer-save")).to_have_count(0)
            find("studio-issuer-open").click()
            expect(find("studio-issuer-ice")).to_have_value("FICTIF")
            page.get_by_role("button", name="Annuler").click()
        if kind == "depenses":
            find("expense-category-filter").select_option("Rokhas")
        find(kind + "-add-btn").click()
        find(kind + "-field-date").fill(DAY)
        if kind == "paiements":
            expect(find("paiements-field-facture_id")).to_contain_text("FA-")
            find("paiements-field-montant").fill("6000.01")
            find("paiements-submit-btn").click()
            expect(find("paiements-form-error")).to_contain_text("dépasse")
            find("paiements-field-montant").fill("1200")
        else:
            expect(find(kind + "-field-project_id")).to_contain_text("Villa Atlas")
            find(kind + "-field-montant_ht").fill("100" if kind == "depenses" else "5000")
        if kind == "devis":
            find("devis-field-objet").fill("Étude de la villa · essai")
        find(kind + "-submit-btn").click()
        expect(find(kind + "-row")).to_have_count(1)
        if kind == "devis":
            assert download(find("devis-pdf-btn")).startswith(b"%PDF-")
            find("devis-convert-btn").click()
            find("conversion-emission").fill(DAY)
            find("conversion-echeance").fill("2026-12-15")
            screenshot("convert")
            find("conversion-confirm").click()
            expect(find("factures-row")).to_have_count(1)
            expect(find("factures-row")).to_contain_text("DEV-")
            expect(find("factures-delete-btn")).to_have_count(0)
            assert download(find("factures-pdf-btn")).startswith(b"%PDF-")
            screenshot("invoice")
            page.goto(WEB + "/finance/devis?project=" + pid)
            expect(find("devis-convert-btn")).to_have_count(0)
            find("devis-invoice-link").click()
            find("invoice-payment-link").click()
            print("OK · both PDFs, conversion, linked invoice and payment entry", flush=True)
    page.goto(WEB + "/finance/factures?project=" + pid)
    expect(find("factures-row")).to_contain_text("Partiellement payée")
    assert download(find("factures-pdf-btn")).startswith(b"%PDF-")
    page.goto(project + "?tab=finance")
    page.locator('input[type="month"]').fill("2026-12")
    page.get_by_role("link", name=re.compile("Bilan mensuel")).first.click()
    expect(find("finance-project-filter")).to_have_value(pid)
    expect(find("rapport-categories")).to_contain_text("Rokhas")
    expect(find("rapport-category")).to_contain_text("120,00")
    assert download(find("export-pdf-btn")).startswith(b"%PDF")
    screenshot("report")
    assert not errors, errors
    print("OK · billing client, quote, invoice, payment, expense, category, monthly PDF", flush=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        build = ROOT / "frontend/build"
        assert any(API in f.read_text() for f in (build / "static/js").glob("main.*.js")), "Rebuild with local API"
        server = ThreadingHTTPServer(("127.0.0.1", 3121), partial(Pages, directory=str(build)))
        Thread(target=server.serve_forever, daemon=True).start()
        env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG") if k in os.environ}
        env.update(MONGO_URL="mongodb://127.0.0.1:27323", FRONTEND_URL=WEB, DB_NAME="fiction_fin", DB_NAME_ORG="fiction_org",
                   PYTHON_DOTENV_DISABLED="1", SMK_KHAOULA_USER_ID="", FOUNDER_EMAIL=EMAIL, ADMIN_EMAIL=EMAIL, SMK_PROTECT_EXISTING_ACCOUNTS="true")
        for key in ("FOUNDER_PASSWORD", "ADMIN_PASSWORD", "JWT_SECRET", "JWT_SECRET_ORG"):
            env[key] = secrets.token_urlsafe(36)
        with worker([os.getenv("MONGOD", "mongod"), "--dbpath", tmp, "--bind_ip", "127.0.0.1", "--port", "27323",
                     "--nounixsocket", "--wiredTigerCacheSizeGB", "0.25", "--logpath", tmp + "/mongo.log"]) as db:
            for _ in range(100):
                if db.poll() is not None:
                    raise RuntimeError("Cannot start isolated MongoDB")
                log = Path(tmp) / "mongo.log"
                if log.exists() and "Waiting for connections" in log.read_text():
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("MongoDB unavailable")
            with worker([os.getenv("SMK_TEST_PYTHON", sys.executable), "-m", "uvicorn", "server:app",
                         "--host", "127.0.0.1", "--port", "8121", "--no-access-log"], cwd=ROOT / "backend", env=env) as api:
                for _ in range(120):
                    if api.poll() is not None:
                        raise RuntimeError("Cannot start local API")
                    try:
                        with urlopen(API + "/api/health", timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        time.sleep(.2)
                else:
                    raise RuntimeError("Local API unavailable")
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.getenv("SMK_TEST_CHROMIUM"), headless=True)
                    page = browser.new_page(viewport=dict(width=1380, height=980))
                    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith((WEB+"/", API+"/", "blob:", "data:")) else route.abort())
                    try:
                        exercise(page, env["FOUNDER_PASSWORD"], env["ADMIN_PASSWORD"])
                    except Exception:
                        print(page.url, page.locator("body").inner_text()[-900:])
                        raise
                    finally:
                        browser.close()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
