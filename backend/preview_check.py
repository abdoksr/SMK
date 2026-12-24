"""Opt-in verification of an existing preview. No public route or business writes."""
from contextlib import asynccontextmanager
import asyncio
from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pymongo import MongoClient

import backup
import maintenance

log = logging.getLogger("smk.check")


def selected():
    # Only run the checks for a pinned revision of the dedicated staging service.
    pin = os.getenv("SMK_PREVIEW_PROBE", "")
    return (len(pin) == 40 and pin == os.getenv("RENDER_GIT_COMMIT")
            and os.getenv("RENDER_EXTERNAL_HOSTNAME") == "smk-preprod-backend.onrender.com"
            and os.getenv("DB_NAME") == "smk_preprod_finance"
            and os.getenv("DB_NAME_ORG") == "smk_preprod_organisation")


@asynccontextmanager
async def session(api, org):
    prefix, account, field = ("org/", "FOUNDER", "token") if org else ("", "ADMIN", "access_token")
    base = prefix + "auth/"
    res = await api.post(base + "login", json={"email": os.environ[account + "_EMAIL"],
                                              "password": os.environ[account + "_PASSWORD"]})
    payload = res.raise_for_status().json()
    if payload.get("mfa_required"):
        # Never enroll, reset or bypass a real account during this check.
        raise RuntimeError("Interactive second factor required")
    auth = {"Authorization": "Bearer " + payload[field]}
    try:
        (await api.get(base + "me", headers=auth)).raise_for_status()
        yield auth
    finally:
        (await api.post(base + "logout", headers=auth)).raise_for_status()
        if (await api.get(base + "me", headers=auth)).status_code != 401:
            raise RuntimeError("Session not revoked")


def snapshot():
    # Exercise the archive format in place. Never persist this throwaway key or file.
    key = Fernet.generate_key()
    with TemporaryDirectory() as folder, MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000) as client:
        names = {"finance": os.environ["DB_NAME"], "org": os.environ["DB_NAME_ORG"]}
        path = Path(folder) / "probe.smkbackup"
        maintenance.capture(client, names, path, key)
        with path.open("rb") as stream:
            count = sum(record["kind"] == "document" for _, record in backup.read(stream, Fernet(key)))
        if count < 2:
            raise ValueError("Empty snapshot")


def sample_template():
    """Local in-memory DOCX with one merge tag and no contract wording."""
    word = BytesIO()
    with ZipFile(word, "w") as doc:
        doc.writestr("[Content_Types].xml", """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
        </Types>""")
        doc.writestr("_rels/.rels", """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
        </Relationships>""")
        doc.writestr("word/document.xml", """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body><w:p><w:r><w:t>{{projet}}</w:t></w:r></w:p></w:body></w:document>""")
    return word.getvalue()


async def verify_studio(post, get, path, history):
    """Exercise the four-room brief on the existing staging fixture, without saving."""
    import ezdxf
    from io import StringIO

    source = Path(__file__).with_name("tests").joinpath("studio.txt").read_text(encoding="utf-8")
    parsed = (await post("/analyse", {"text": source})).json()
    if (not parsed.get("studio") or [c["area"] for c in parsed["rooms"]] != [3, 18, 5, 4]
            or parsed["envelope"] != dict(width=7, depth=5, wall=.2, partition=.1, min_door=.8)):
        raise RuntimeError("Studio brief")
    request = dict(text=source, rooms=parsed["rooms"], studio=True, width=parsed["envelope"]["width"])
    plan = (await post("/preview", request)).json()
    if ((plan["width"], plan["depth"], plan["area"]) != (7, 5, 29.95)
            or [c["area"] for c in plan["cells"]] != [3, 17.95, 5, 4]):
        raise RuntimeError("Studio dimensions")
    request["accepted_area"] = 29.95
    raw = (await post("/export/dxf", request)).content.decode("utf-8")
    doc = ezdxf.read(StringIO(raw))
    model = doc.modelspace()
    zones = list(model.query('LWPOLYLINE[layer=="SMK-SURFACES"]'))
    wall = model.query('LWPOLYLINE[layer=="SMK-MURS"]')
    vertices = [p for entity in wall for p in entity.get_points("xy")]
    extents = [(min(values), max(values)) for values in zip(*vertices)]
    audit = doc.audit()
    if (audit.errors or audit.fixes or doc.header.get("$INSUNITS") != 4 or len(zones) != 4
            or not all(p.closed for p in zones) or extents != [(0, 7000), (0, 5000)]
            or not {"SMK-PORTES", "SMK-FENETRES", "SMK-COTES"}.issubset(model.groupby("layer"))
            or "Séjour avec coin nuit" not in raw):
        raise RuntimeError("Studio DXF")
    pdf = (await post("/export/pdf", request)).content
    if not pdf.startswith(b"%PDF-") or history != await get(path + "/history"):
        raise RuntimeError("Studio PDF or history changed")
    log.info("SMK27 studio=4 area=29.95 walls=7000x5000 units=mm polygons=4 audit=ok pdf=ok write=none")


async def design(api, auth, other, get, project):
    """Staging data is read only. Editing variants is exercised on the isolated server."""
    root = "org/projects/" + project["id"]
    path = root + "/design"
    for route in (path + "/history", root + "/archicad", root + "/archicad/kit",
                  "org/studio/readiness", "org/studio/archives", "org/studio/word-tags.docx"):
        for headers in ({}, other):
            if (await api.get(route, headers=headers)).status_code != 401:
                raise RuntimeError("Studio access")
    ready = await get("org/studio/readiness")
    if (ready["drive"]["linked"] or ready["mail"]["delivery"] or ready["site"]["total"] != 11
            or ready["word"]["tags"] != 10 or ready["mail"]["mode"] != "preview"):
        raise RuntimeError("Readiness")
    inventory = await get("org/studio/archives")
    if inventory["offsite"]["enabled"] or any(set(row) != {"day", "bytes", "verified_at"}
                                              for row in inventory["items"]):
        raise RuntimeError("Archive exposure")
    log.info("SMK26 readiness=ok finance-linked=%s address=%s ice=%s templates=%s archives=%d offsite=off",
             ready["finance"]["linked"], ready["finance"].get("address"), ready["finance"].get("ice"),
             ready["word"]["saved"], len(inventory["items"]))
    for url, entry, expected in [
            ("org/studio/word-tags.docx", "word/document.xml", b"{{honoraires}}"),
            (root + "/archicad/kit", "SMK-Archicad.py", b"127.0.0.1")]:
        downloaded = (await api.get(url, headers=auth)).raise_for_status().content
        with ZipFile(BytesIO(downloaded)) as data:
            if data.testzip() or expected not in data.read(entry):
                raise RuntimeError("Invalid kit")
    history = await get(path + "/history")
    await get(root + "/archicad")

    async def post(route, body):
        return (await api.post(path + route, headers=auth, json=body)).raise_for_status()

    await verify_studio(post, get, path, history)
    apartment = Path(__file__).with_name("tests").joinpath("appartement_b.txt").read_text(encoding="utf-8")
    result = (await post("/analyse", {"text": apartment, "lang": "fr"})).json()
    rooms = result["rooms"]
    if (len(rooms) != 9 or any(row["count"] != 1 for row in rooms)
            or [row["area"] for row in rooms] != [5, 28, 12, 16, 12, 11, 6, 2, 8]
            or [rooms[4]["name"], rooms[5]["name"]] != ["Chambre 2", "Chambre 3"]
            or len(result.get("constraints", [])) != 4):
        raise RuntimeError("Numbered rooms or constraints")
    log.info("SMK261 apartment=9-rooms-100m2 constraints=4 analysis=ok write=none")
    text = ("Salon 24 m², cuisine 12 m², 2 chambres de 14 m² chacune, salle de bains 6 m². "
            "Prévoir un accès au jardin.")
    parsed = (await post("/analyse", {"text": text})).json()
    if not parsed["notes"] or len(parsed["rooms"]) != 4:
        raise RuntimeError("Brief")
    for axis in ("horizontal", "vertical"):
        draft = dict(rooms=parsed["rooms"], text=text, layout=axis, width="10")
        plan = (await post("/preview", draft)).json()
        if len(plan["cells"]) != 5 or plan["area"] != 70 or plan["depth"] != 7:
            raise RuntimeError("Zoning")
    dxf = (await post("/export/dxf", draft)).content
    pdf = (await post("/export/pdf", draft)).content
    if (not pdf.startswith(b"%PDF-") or b"SMK-ZONES" not in dxf or b"1 UNIT = 1 mm" not in dxf
            or not dxf.strip().endswith(b"EOF") or history != await get(path + "/history")):
        raise RuntimeError("Design exports")
    log.info("SMK26 design=5-rooms-70m2 variants=2 pdf=ok dxf=mm kit=ok write=none")


async def documents(api, auth, other, get, project):
    await design(api, auth, other, get, project)
    path = "org/projects/" + project["id"]
    for sub in ("/drive/files", "/drive/uploads", "/drive/plan", "/contracts"):
        for headers in ({}, other):
            if (await api.get(path + sub, headers=headers)).status_code != 401:
                raise RuntimeError("Project access")
    for headers in ({}, other):
        if (await api.post(path + "/contracts/layout", headers=headers)).status_code != 401:
            raise RuntimeError("Layout access")
    plan = await get(path + "/drive/plan")
    folders = plan["folders"]
    if (plan["configured"] is not False or plan["connected"] is not False or not plan["category"]
            or not all({"key", "parent", "name"} <= f.keys() for f in folders)
            or not any(f["key"] == "aps" and f["name"] == "02 – APS" for f in folders)
            or not any(e["extension"] == "pln" and e["folder"] == "02 – APS/" for e in plan["examples"])):
        raise RuntimeError("Unexpected folder plan")
    files = await get(path + "/drive/files")
    uploads = await get(path + "/drive/uploads")
    if files["state"] != "disabled" or uploads["state"] != "disabled":
        raise RuntimeError("Unexpected Drive configuration")
    pv = next((x for x in files["items"] if x["kind"] == "pv"), None)
    if pv:
        response = await api.post(path + "/drive/archive", headers=auth, json={"keys": [pv["id"]]})
        with ZipFile(BytesIO(response.raise_for_status().content)) as bundle:
            if (len(bundle.namelist()) != 1 or bundle.testzip() is not None
                    or not bundle.read(bundle.namelist()[0]).startswith(b"%PDF-")):
                raise RuntimeError("Invalid report archive")
    else:
        raise RuntimeError("Test report absent")
    before = await get(path + "/contracts")
    response = await api.post(path + "/contracts/layout", headers=auth)
    layout = response.raise_for_status().json()
    if (layout.get("ready") is not True or layout.get("sample") is not True or "ticket" in layout
            or not b64decode(layout["pdf"], validate=True).startswith(b"%PDF-")):
        raise RuntimeError("Unexpected sample layout")
    with ZipFile(BytesIO(b64decode(layout["docx"], validate=True))) as doc:
        text = doc.read("word/document.xml")
        if (doc.testzip() or b"[honoraires]" not in text or b"SANS VALEUR CONTRACTUELLE" not in text
                or project["name"].encode() in text):
            raise RuntimeError("Unexpected sample document")
    if before != await get(path + "/contracts"):
        raise RuntimeError("Layout changed contract state")
    response = await api.post(path + "/contracts/preview", headers=auth, content=sample_template())
    result = response.raise_for_status().json()
    if not result["ready"] or not b64decode(result["pdf"], validate=True).startswith(b"%PDF-"):
        raise RuntimeError("Preview unavailable")
    with ZipFile(BytesIO(b64decode(result["docx"], validate=True))) as doc:
        if project["name"].encode() not in doc.read("word/document.xml"):
            raise RuntimeError("Incorrect project")
    if before != await get(path + "/contracts"):
        raise RuntimeError("Preview changed contract state")
    log.info("SMK26 preview=docx-pdf layout=sample-only contract-write=none archive=verified drive=disabled folders=ok")


async def verify(app):
    # In-process ASGI runs the same authentication and authorization as web clients.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost/api/", trust_env=False) as api:
        async with session(api, True) as org, session(api, False) as fin:
            async def get(path):
                auth = org if path.startswith("org/") else fin
                return (await api.get(path, headers=auth)).raise_for_status().json()

            for path, wrong in (("org/assigned-tasks", fin), ("depense-series", org),
                                ("org/studio/status", fin), ("auth/security", org), ("org/auth/security", fin)):
                for headers in ({}, wrong):
                    if (await api.get(path, headers=headers)).status_code != 401:
                        raise RuntimeError("Portal isolation failed")
            for path in ("auth/security", "org/auth/security"):
                state = await get(path)
                counters = ("backup_codes_remaining", "recovery_codes_remaining")
                if (set(state) != {"mfa_available", "mfa_enabled", *counters}
                        or state["mfa_available"] is not True or not isinstance(state["mfa_enabled"], bool)
                        or not all(type(state[field]) is int and state[field] >= 0 for field in counters)):
                    raise RuntimeError("Unexpected security response")
            mail = (await get("org/studio/status"))["mail"]
            if mail["mode"] != "preview" or not isinstance(mail["counts"], dict):
                raise RuntimeError("Unexpected mail configuration")
            log.info("SMK26 security=both-portals isolation=ok studio=ok mail=preview")
            month = datetime.now(ZoneInfo("Africa/Casablanca")).strftime("%Y-%m")
            for path in ("org/agenda", "org/task-assignees", "org/assigned-tasks", "org/assigned-missions",
                         "org/documents", f"org/direction?month={month}", "depenses", "depense-series", "factures",
                         f"budget/{month[:4]}", "rapports"):
                await get(path)
            projects = await get("org/projects")
            fixture = next((p for p in projects if p.get("reference") == "SMK-REC-E17E73"
                            and p.get("name") == "Villa Atlas — Recette Khaoula"), None)
            if fixture:
                await documents(api, org, fin, get, fixture)
            else:
                log.warning("SMK26 preview=skipped no-fixture")
            for project in projects[:5]:
                await get("org/projects/" + project["id"] + "/site-reserves")
            for project in (await get("projects"))[:5]:
                await get("honoraires/" + project["id"])
            catalog = await get("org/site-templates")
            if not catalog["can_review"] or len(catalog["items"]) != 11:
                raise RuntimeError("Reviewer not configured")
            approved = sum("approved_at" in item for item in catalog["items"])
        log.info("SMK26 portals=ok roles=ok agenda=ok reserves=ok billing=ok reviewer=ok approved=%d", approved)
    await asyncio.to_thread(snapshot)
    log.info("SMK26 snapshot=verified")


async def run(app):
    if not selected():
        return
    requests = logging.getLogger("httpx")
    level = requests.level
    requests.setLevel(logging.WARNING)
    try:
        await verify(app)
    except Exception as error:
        # An optional diagnostic must never cause a loop of repeated login attempts.
        log.error("SMK26 probe=failed kind=%s", type(error).__name__)
    finally:
        requests.setLevel(level)
