"""Browser acceptance on a fresh local MongoDB, using only fictional fixtures.

Run after a frontend build with REACT_APP_BACKEND_URL=http://127.0.0.1:8121.
Requires Playwright, Chromium, python-docx, Pillow and mongod. The backend
interpreter can be selected with SMK_TEST_PYTHON. Never accepts a remote target.
"""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from zipfile import ZipFile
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
from finance_expenses_browser import exercise_expenses
from site_browser import exercise_site_mobile
from contracts_browser import exercise_contract_preview
from cryptography.fernet import Fernet
from security_browser import exercise_security
from drive_browser import exercise_drive
from readiness_browser import exercise_readiness
from design_browser import exercise_design

ROOT = Path(__file__).resolve().parents[1]
WEB = "http://127.0.0.1:3121"
API = "http://127.0.0.1:8121"
EMAIL = "recette@example.org"
TEAM_EMAIL = "equipe-recette@example.org"
TEAM_OPTION = "Compte · Équipe fictive · Collaborateur"
ASSIGNED_TITLE = "Relire le plan de la villa"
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


def local_page(browser, width, height):
    # Each call opens a fresh context. Keep the two logins and storage isolated.
    page = browser.new_page(viewport=dict(width=width, height=height))
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
        (WEB + "/", API + "/", "blob:", "data:")) else route.abort())
    return page


def provision_team(env):
    """Use the same provisioner as the studio, only on the local disposable DB."""
    assert env["MONGO_URL"] == "mongodb://127.0.0.1:27323" and env["DB_NAME_ORG"] == "fiction_org"
    password = secrets.token_urlsafe(30)
    script = """
import os, sys
from accounts import apply
from pymongo import MongoClient
with MongoClient(os.environ["MONGO_URL"]) as db:
    apply(db[os.environ["DB_NAME_ORG"]], "org", sys.argv[1], "collaborator", "Équipe fictive", sys.stdin.read())
"""
    subprocess.run([os.getenv("SMK_TEST_PYTHON", sys.executable), "-c", script, TEAM_EMAIL],
                   cwd=ROOT / "backend", env=env, text=True, input=password, check=True, timeout=30)
    return password


def check_mobile(page, section):
    expect(section).to_be_visible()
    # Layout clips overflowing content. Check the scrollable main and panel as well as the root.
    widths = section.evaluate("""el => [document.documentElement, document.querySelector('main'), el]
      .map(node => [node.clientWidth, node.scrollWidth])""")
    assert widths[0][0] == 390 and all(0 < w <= 390 and sw <= w + 1 for w, sw in widths), widths


def exercise_team(browser, team_pw, project, task_id, errors):
    page = local_page(browser, 390, 844)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(9000)
    find = page.get_by_test_id
    try:
        page.goto(WEB + "/org/dashboard")
        find("login-email").fill(TEAM_EMAIL)
        find("login-password").fill(team_pw)
        find("login-submit").click()
        day = find("my-day")
        expect(day).to_contain_text("Ma journée")
        expect(day).to_contain_text("Villa Atlas · Essai")
        expect(day).to_contain_text(ASSIGNED_TITLE)
        expect(day).not_to_contain_text("Client fictif")
        expect(find("quick-project")).to_have_count(0)
        check_mobile(page, day)
        if os.getenv("SMK_TEST_SCREENSHOTS"):
            page.screenshot(path=str(Path(os.environ["SMK_TEST_SCREENSHOTS"]) / "mobile-day.png"))
        day.get_by_role("link").filter(has_text=ASSIGNED_TITLE).first.click()
        expect(page).to_have_url(WEB + "/org/tasks?assigned=" + task_id)
        task = find("received-task-" + task_id)
        expect(task).to_contain_text(ASSIGNED_TITLE)
        expect(find("work-received")).not_to_contain_text("Villa Atlas")
        check_mobile(page, find("work-received"))
        status = find("received-status-" + task_id)
        expect(status).to_have_value("a_faire")
        endpoint = API + "/api/org/assigned-tasks/" + task_id + "/status"
        with page.expect_response(lambda r: r.url == endpoint and r.request.method == "PUT") as update:
            status.select_option("en_cours")
        assert update.value.ok and update.value.json()["status"] == "en_cours"
        page.reload()
        expect(status).to_have_value("en_cours")
        page.goto(WEB + "/org/dashboard")
        day.get_by_role("link").filter(has_text="Villa Atlas").first.click()
        mission = find("received-mission-" + project.split("?")[0].split("/")[-1])
        expect(mission).to_contain_text("Villa Atlas · Essai")
        expect(find("work-received")).not_to_contain_text(ASSIGNED_TITLE)
        check_mobile(page, find("work-received"))
        # Being the mission lead must not authorize the underlying project.
        page.goto(project)
        page.get_by_text(re.compile("Projet indisponible")).wait_for()
        expect(find("tab-finance")).to_have_count(0)
        expect(page.locator("main")).not_to_contain_text("Client fictif")
    finally:
        page.close()


def exercise(page, org_pw, finance_pw, team_pw):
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
    assert not page.evaluate("Boolean(window.posthog)")
    assert page.locator('meta[name="referrer"]').get_attribute("content") == "no-referrer"
    login(org_pw)
    find("new-project-btn").click()
    find("project-name-input").fill("Villa Atlas · Essai")
    find("project-client-input").fill("Client fictif")
    find("drive-category").select_option("villa")
    find("submit-project").click()
    find("tab-contracts").wait_for()
    project = page.url
    find("edit-project").click()
    find("edit-mission_user_id").select_option(label=TEAM_OPTION)
    find("save-project").click()
    expect(find("project-editor")).to_have_count(0)
    find("tab-tasks").click()
    find("project-new-task").click()
    find("task-title").fill(ASSIGNED_TITLE)
    assert find("task-responsible_id").input_value()
    find("task-responsible_id").select_option(label=TEAM_OPTION)
    find("task-due_date").fill("2027-02-04")
    with page.expect_response(lambda r: r.url == API + "/api/org/tasks" and r.request.method == "POST") as creation:
        find("save-task").click()
    task_id = creation.value.json()["id"]
    card = find("task-card-" + task_id)
    expect(card).to_contain_text("Compte · Équipe fictive")
    exercise_team(page.context.browser, team_pw, project, task_id, errors)
    page.reload()
    find("tab-tasks").click()
    expect(card).to_contain_text("En cours")
    print("OK · mobile 390px, My day, mission, isolated collaborator, persisted status and project privacy", flush=True)
    page.goto(WEB + "/org/dashboard")
    find("quick-project").wait_for()
    find("studio-status-open").click()
    expect(find("studio-status")).to_contain_text("Aucun e-mail envoyé")
    expect(find("studio-status")).to_contain_text("Gabarit à fournir")
    exercise_readiness(page)
    screenshot("dashboard")
    find("studio-status-open").click()
    page.goto(project)
    # Feasibility and vector export can take longer than basic UI actions.
    page.set_default_timeout(45000)
    try:
        exercise_design(page, download, screenshot)
    finally:
        page.set_default_timeout(9000)
    find("tab-contracts").click()
    find("edit-contract-data").click()
    for key, value in dict(client_address="Adresse fictive", land_title="TF-ESSAI", land_area="200",
                           surface="RDC 90 m²", fees_mad="5000").items():
        find("edit-" + key).fill(value)
    find("save-project").click()
    expect(find("merge-value-honoraires").first).to_have_text("5000.00")
    screenshot("contract")
    find("layout-test").click()
    expect(find("layout-notice")).to_contain_text("sans clauses", timeout=20000)
    expect(find("confirm-contract")).to_have_count(0)
    layout = Document(BytesIO(download(find("contract-preview-docx"))))
    assert len(layout.tables[0].rows) == 10
    sample_pdf = download(find("contract-preview-pdf"))
    text = subprocess.check_output(["pdftotext", "-", "-"], input=sample_pdf).decode()
    assert "SANS VALEUR CONTRACTUELLE" in text and "[honoraires]" in text and "5000" not in text
    find("cancel-contract-preview").click()
    print("OK · sample Word table and PDF without project values or confirmation", flush=True)
    doc, buf = Document(), BytesIO()
    tags = ["client", "adresse_client", "titre_foncier", "superficie_terrain", "superficie_projet", "honoraires"]
    doc.add_paragraph("EXERCICE FICTIF " + " | ".join("{{" + tag + "}}" for tag in tags))
    doc.save(buf)
    exercise_contract_preview(page, download, screenshot, 1, buf.getvalue())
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
    exercise_contract_preview(page, download, screenshot, 2)
    find("contract-version-2").wait_for()
    print("OK · task, project settings, DOCX, PDF, two versions, states and attachment", flush=True)

    find("tab-documents").click()
    for name in ("admin", "contracts", "aps", "authorization", "3d", "execution", "site"):
        find("folder-" + name).wait_for()
    screenshot("folders")
    exercise_drive(page)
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
    exercise_site_mobile(page, download, screenshot, check_mobile)

    page.goto(project.split("?")[0])
    find("project-files-open").click()
    expect(find("project-files-zip")).to_be_disabled()
    expect(find("project-files-auto")).to_have_count(0)
    expect(find("project-files-copy")).to_have_count(0)
    find("project-files-all").check()
    check_mobile(page, find("project-files-open").locator(".."))
    screenshot("mobile-archive")
    with ZipFile(BytesIO(download(find("project-files-zip")))) as archive:
        assert archive.testzip() is None
        files = archive.namelist()
        assert len([x for x in files if x.endswith(".docx")]) == 2, files
        assert len([x for x in files if "/SMK-PV-" in x]) == 4, files
        assert all(archive.read(x).startswith(b"%PDF-") for x in files if x.endswith(".pdf"))
        assert [archive.read(x) for x in files if x.endswith(".dwg") and "Exécution" in x] == [data]
        assert pdf in [archive.read(x) for x in files if "Visé" in x]
    print("OK · mobile ZIP, contract versions and filed DWG, 4 locked reports, no draft or Drive required", flush=True)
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
    exercise_expenses(page, WEB, pid, download, screenshot)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(WEB + "/finance/devis?project=" + pid)
    fees = find("fee-phases")
    fees.locator("summary").click()
    fees.get_by_text("Ajouter une phase").click()
    form = find("phase-form")
    for key, value in dict(objet="Phase fictive", date=DAY, montant_ht="100", tva_pct="0").items():
        form.locator(f'[name="{key}"]').fill(value)
    form.get_by_text("Enregistrer la phase").click()
    fees.get_by_text("Facturer la phase").click()
    form.locator("select").select_option("Facture finale")
    form.locator('[name="date_emission"]').fill(DAY)
    assert not form.locator('input[type=checkbox]').is_checked()
    form.get_by_text("Émettre la facture").click()
    expect(form).to_be_visible()
    assert fees.evaluate("el => el.getBoundingClientRect().right <= window.innerWidth + 1")
    screenshot("phases")
    form.locator('input[type=checkbox]').check()
    form.get_by_text("Émettre la facture").click()
    fees.get_by_role("link", name=re.compile("FA-")).click()
    expect(find("factures-row")).to_have_count(1)
    expect(find("factures-row")).to_contain_text("Phase fictive")
    assert download(find("factures-pdf-btn")).startswith(b"%PDF-")
    print("OK · mobile phase forecast, explicit confirmation, linked invoice and PDF", flush=True)
    exercise_security(page, WEB, EMAIL, org_pw, finance_pw)
    assert not errors, errors
    print("OK · billing client, quote, invoice, payment, expense, category, monthly PDF", flush=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        build = ROOT / "frontend/build"
        assert any(API in f.read_text() for f in (build / "static/js").glob("main.*.js")), "Rebuild with local API"
        server = ThreadingHTTPServer(("127.0.0.1", 3121), partial(Pages, directory=str(build)))
        Thread(target=server.serve_forever, daemon=True).start()
        env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG") if k in os.environ}
        env.update(SMK_MFA_KEY=Fernet.generate_key().decode(), SMK_MAIL_MODE="preview", MONGO_URL="mongodb://127.0.0.1:27323", FRONTEND_URL=WEB, DB_NAME="fiction_fin", DB_NAME_ORG="fiction_org",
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
                team_pw = provision_team(env)
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.getenv("SMK_TEST_CHROMIUM"), headless=True)
                    page = local_page(browser, 1380, 980)
                    try:
                        exercise(page, env["FOUNDER_PASSWORD"], env["ADMIN_PASSWORD"], team_pw)
                    except Exception:
                        print(page.url, page.locator("body").inner_text()[-900:])
                        raise
                    finally:
                        browser.close()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
