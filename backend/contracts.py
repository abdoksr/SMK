"""Private, versioned DOCX mail merge. Never interpret template text as code."""
import re
import subprocess
import os
import tempfile
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from lxml import etree as xml
from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from pymongo.errors import DuplicateKeyError

FIELDS = dict(client="client_name", adresse_client="client_address", adresse_projet="address",
              titre_foncier="land_title", superficie_terrain="land_area", superficie_projet="surface",
              honoraires="fees_mad", projet="name", reference="reference", ville="city")
STATES = ("signed", "legalized", "endorsed")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TAG = re.compile(r"{{\s*([^{}]+?)\s*}}")


def merge(raw, project):
    """Replace across runs, retaining unrelated runs and original paragraph formatting."""
    values = {k: str(project.get(v) or "").strip() for k, v in FIELDS.items()}
    used = set()
    out = BytesIO()
    try:
        with ZipFile(BytesIO(raw)) as src, ZipFile(out, "w", compression=8) as dst:
            names = src.namelist()
            if (len(names) > 500 or len(set(names)) != len(names) or "word/document.xml" not in names
                    or sum(i.file_size for i in src.infolist()) > 30_000_000):
                raise ValueError
            for name in names:
                if (name.startswith("/") or ".." in name or "\\" in name or
                        not name.lower().endswith((".xml", ".rels", ".jpg", ".jpeg", ".png"))):
                    raise ValueError
                data = src.read(name)
                if name.endswith((".xml", ".rels")):
                    root = xml.fromstring(data, parser=xml.XMLParser(resolve_entities=False, no_network=True))
                    if root.getroottree().docinfo.doctype:
                        raise ValueError
                    for node in root.iter():
                        if not isinstance(node.tag, str):
                            continue
                        if (node.get("TargetMode", "").lower() == "external" or
                                xml.QName(node).localname in {"altChunk", "object", "instrText", "fldSimple",
                                                             "control", "oleObject", "ins", "del"}):
                            raise HTTPException(422, "Retirez liens externes, champs dynamiques et révisions du modèle.")
                    for paragraph in root.iter(W+"p"):
                        runs = [n for n in paragraph.iter(W+"t") if next(n.iterancestors(W+"p")) == paragraph]
                        text = "".join(n.text or "" for n in runs)
                        if "{{" in TAG.sub("", text) or "}}" in TAG.sub("", text):
                            raise ValueError
                        for match in reversed(list(TAG.finditer(text))):
                            key = match.group(1)
                            if key not in values or not values[key]:
                                raise HTTPException(422, "Champ inconnu ou vide : " + key[:60])
                            used.add(key)
                            pos = 0
                            for n in runs:
                                val = n.text or ""
                                end = pos + len(val)
                                if pos < match.end() and end > match.start():
                                    n.text = (val[:max(0, match.start()-pos)] +
                                              (values[key] if pos <= match.start() else "") +
                                              val[max(0, match.end()-pos):])
                                    n.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                                pos = end
                    data = xml.tostring(root, encoding="UTF-8", xml_declaration=True)
                dst.writestr(name, data)
    except (BadZipFile, ValueError, xml.XMLSyntaxError, RuntimeError, OSError, KeyError):
        raise HTTPException(422, "Modèle DOCX invalide ou non pris en charge")
    if not used:
        raise HTTPException(422, "Ajoutez les balises indiquées au gabarit Word.")
    return out.getvalue(), {k: values[k] for k in used}


def pdf(word):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / "contract.docx").write_bytes(word)
        try:
            subprocess.run(["soffice", "-env:UserInstallation=" + (work / "profile").as_uri(),
                            "--headless", "--norestore", "--convert-to", "pdf", "contract.docx"],
                           cwd=temp, timeout=45, check=True, capture_output=True,
                           env={"HOME": temp, "PATH": os.environ["PATH"], "LANG": "C.UTF-8"})
            data = (work / "contract.pdf").read_bytes()
            if not data.startswith(b"%PDF"):
                raise ValueError
            return data
        except (OSError, subprocess.SubprocessError, ValueError):
            raise HTTPException(503, "Conversion PDF indisponible. Vérifiez LibreOffice et le gabarit.")


def scope(user, pid):
    if not os.getenv("FOUNDER_EMAIL") or user.get("email", "").lower() != os.environ["FOUNDER_EMAIL"].strip().lower():
        raise HTTPException(403, "Accès direction requis")
    return {"owner_id": user["id"], "project_id": pid}


async def generate(db, project, user, template):
    query = scope(user, project["id"])
    key = {"_id": user["id"]}
    uploaded = bool(template)
    if not template:
        saved = await db.contract_templates.find_one(key)
        if not saved:
            raise HTTPException(422, "Importez un gabarit DOCX")
        template = saved["data"]
    word, values = await run_in_threadpool(merge, template, project)
    document = await run_in_threadpool(pdf, word)
    if len(word) + len(document) > 14_000_000:
        raise HTTPException(413, "Documents trop volumineux")
    last = await db.contracts.find_one(query, {"version": 1}, sort=[("version", -1)])
    version = (last or {}).get("version", 0) + 1
    record = dict(**query, version=version, values=values, events=[], created=datetime.now(timezone.utc).isoformat())
    try:
        await db.contracts.insert_one(dict(record, _id=f"{user['id']}:{project['id']}:{version}",
                                           docx=word, pdf=document))
    except DuplicateKeyError:
        raise HTTPException(409, "Une version vient d’être créée. Actualisez.")
    if uploaded:
        await db.contract_templates.update_one(key, {"$set": {"data": template}}, upsert=True)
    return record
