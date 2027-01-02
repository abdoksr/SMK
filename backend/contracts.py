"""Private, versioned DOCX mail merge. Never interpret template text as code."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import jwt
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
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from pydantic import BaseModel, ConfigDict, StrictBool, Field, ValidationError

FIELDS = dict(client="client_name", adresse_client="client_address", adresse_projet="address",
              titre_foncier="land_title", superficie_terrain="land_area", superficie_projet="surface",
              honoraires="fees_mad", projet="name", reference="reference", ville="city")
STATES = ("signed", "legalized", "endorsed")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TAG = re.compile(r"{{\s*([^{}]+?)\s*}}")


def fields(project):
    return {k: "" if project.get(v) is None else str(project[v]).strip() for k, v in FIELDS.items()}


def analyse(raw, project):
    """Replace across runs, retaining unrelated runs and original paragraph formatting."""
    values = fields(project)
    used, unknown = set(), set()
    malformed = 0
    out = BytesIO()
    try:
        with ZipFile(BytesIO(raw)) as src, ZipFile(out, "w", compression=8) as dst:
            names = src.namelist()
            if (len(names) > 500 or len(set(names)) != len(names) or "word/document.xml" not in names or "[Content_Types].xml" not in names
                    or sum(i.file_size for i in src.infolist()) > 30_000_000):
                raise ValueError
            for name in names:
                if (name.startswith("/") or ".." in name or "\\" in name or
                        not name.lower().endswith((".xml", ".rels", ".jpg", ".jpeg", ".png"))):
                    raise ValueError
                data = src.read(name)
                if name.lower().endswith((".xml", ".rels")):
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
                        remaining = TAG.sub("", text)
                        if ("{{" in remaining or "}}" in remaining or
                                re.search(r"\{\{\{|\}\}\}", text)):
                            malformed += 1
                        for match in reversed(list(TAG.finditer(text))):
                            key = match.group(1).strip()
                            if not key:
                                malformed += 1
                                continue
                            if key not in values:
                                if len(unknown) < 50:
                                    unknown.add(key[:60])
                                continue
                            used.add(key)
                            if not values[key]:
                                continue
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
    report = dict(used=sorted(used), unknown=sorted(unknown), malformed=malformed,
                  missing_values=sorted(k for k in used if not values[k]),
                  unused=[k for k in FIELDS if k not in used])
    report["ready"] = bool(used and not (unknown or malformed or report["missing_values"]))
    report["values"] = {k: values[k] for k in sorted(used)}
    return out.getvalue() if report["ready"] else None, report


def merge(raw, project):
    word, report = analyse(raw, project)
    if not word:
        missing = report["unknown"] + report["missing_values"]
        raise HTTPException(422, "Champ inconnu ou vide : " + missing[0] if missing else
                            "Ajoutez ou corrigez les balises indiquées au gabarit Word.")
    return word, report["values"]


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


# The signed preview carries hashes, never the documents themselves. Confirmation
# can run on another worker, without writing temporary records or re-rendering PDF.
AUDIENCE = "smk-contract-preview-v24"
CONFLICT = "Projet, gabarit ou version modifié. Préparez un nouvel aperçu."


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def signing_key(secret):
    return hmac.digest(secret.encode(), AUDIENCE.encode(), "sha256")


async def snapshot(db, project, user, session=None):
    query = scope(user, project["id"])
    saved = await db.contract_templates.find_one({"_id": user["id"]}, session=session)
    last = await db.contracts.find_one(query, {"version": 1}, sort=[("version", -1)], session=session)
    version = (last or {}).get("version", 0) + 1
    stamp = [query, version, fields(project), project.get("updated_at"),
             (saved or {}).get("revision"), digest(saved["data"]) if saved else None]
    return version, digest(json.dumps(stamp, sort_keys=True).encode()), saved


async def prepare(db, project, user, upload):
    version, fingerprint, saved = await snapshot(db, project, user)
    if not upload and not saved:
        raise HTTPException(422, "Importez un gabarit DOCX")
    template = upload or saved["data"]
    word, report = await run_in_threadpool(analyse, template, project)
    report.update(version=version, uploaded=bool(upload), replacing=bool(upload and saved))
    if not word:
        return report, fingerprint, None, None
    document = await run_in_threadpool(pdf, word)
    if len(word) + len(document) > 14_000_000:
        raise HTTPException(413, "Documents trop volumineux")
    return report, fingerprint, word, document


async def preview(db, project, user, upload, secret):
    report, fingerprint, word, document = await prepare(db, project, user, upload)
    if not report["ready"]:
        return report
    expires = int(time.time()) + 900
    # Public correlation only. This random identifier cannot confirm a contract.
    receipt = secrets.token_hex(16)
    claims = dict(aud=AUDIENCE, exp=expires, receipt=receipt, snapshot=fingerprint, version=report["version"],
                  tags=report["used"], docx=digest(word), pdf=digest(document), source=digest(upload))
    return dict(report, expires=expires, receipt=receipt, ticket=jwt.encode(claims, signing_key(secret), algorithm="HS256"),
                docx=base64.b64encode(word).decode("ascii"), pdf=base64.b64encode(document).decode("ascii"))


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool
    version: int = Field(strict=True, gt=0)
    ticket: str = Field(max_length=4096)
    docx: str
    pdf: str
    source: str = ""


async def confirm(db, project, user, raw, secret):
    scope(user, project["id"])
    try:
        body = Confirmation.model_validate_json(raw)
        if not body.confirmed:
            raise ValueError
        claims = jwt.decode(body.ticket, signing_key(secret), algorithms=["HS256"], audience=AUDIENCE,
                            options={"require": ["aud", "exp"]})
        word, document, upload = [base64.b64decode(getattr(body, k), validate=True) for k in ("docx", "pdf", "source")]
    except jwt.ExpiredSignatureError:
        raise HTTPException(409, "Aperçu expiré. Préparez un nouvel aperçu.")
    except (ValidationError, ValueError, jwt.InvalidTokenError):
        raise HTTPException(422, "Confirmation explicite et aperçu valide requis.")
    if body.version != claims["version"] or any(
        digest(data) != claims[k] for k, data in (("docx", word), ("pdf", document), ("source", upload))
    ):
        raise HTTPException(409, "Fichiers ou version différents de l’aperçu.")
    return await persist(db, project, user, upload, body.version, claims["snapshot"],
                         claims["tags"], word, document, receipt=claims.get("receipt"))


async def persist(db, project, user, upload, version, fingerprint, tags, word, document, *, receipt=None):
    """Serialize writers across projects sharing a template, including legacy callers.

    Lease is held only during database operations. A crashed worker cannot leave a
    permanent lock. Historical DOCX/PDF bytes and events are never updated here.
    """
    query = scope(user, project["id"])
    key = {"_id": user["id"]}
    lease = secrets.token_hex(16)
    try:
        await db.contract_writers.update_one({**key, "until": {"$lt": time.time()}},
            {"$set": {"ticket": lease, "until": time.time() + 120}}, upsert=True)
    except DuplicateKeyError:
        raise HTTPException(409, "Enregistrement en cours. Actualisez les versions.")

    async def commit(session):
        current = await db.projects.find_one({"id": project["id"], "owner_id": user["id"]}, session=session)
        if not current:
            raise HTTPException(404, "Projet introuvable")
        expected, fresh, saved = await snapshot(db, current, user, session=session)
        if expected != version or fresh != fingerprint:
            raise HTTPException(409, CONFLICT)
        values = fields(current)
        record = dict(**query, version=version, values={k: values[k] for k in tags},
                      events=[], created=datetime.now(timezone.utc).isoformat())
        if receipt:
            record["receipt"] = receipt
        try:
            await db.contracts.insert_one(dict(record, _id=f"{user['id']}:{project['id']}:{version}",
                                               docx=word, pdf=document), session=session)
        except DuplicateKeyError:
            raise HTTPException(409, CONFLICT)
        if upload:
            # Compare the previous studio revision, including unversioned V2.3 templates.
            match = {**key, "revision": (saved or {}).get("revision")}
            message = CONFLICT if session else "Version créée. Gabarit modifié ailleurs, actualisez les versions."
            try:
                result = await db.contract_templates.update_one(match, {"$set": {"data": upload, "revision": lease}},
                                                                 upsert=not saved, session=session)
                if not result.matched_count and not result.upserted_id:
                    raise HTTPException(409, message)
            except DuplicateKeyError:
                raise HTTPException(409, message)
        return {k: v for k, v in record.items() if k != "owner_id"}

    try:
        # Atlas must save the inspected version and the studio template as one unit.
        topology = db.client.topology_description.topology_type_name
        if topology in ("Unknown", "Single"):
            hello = await db.command("hello")
            transactional = "setName" in hello or hello.get("msg") == "isdbgrid"
        else:
            transactional = topology in ("ReplicaSetWithPrimary", "ReplicaSetNoPrimary", "Sharded", "LoadBalanced")
        if transactional:
            async with await db.client.start_session() as session:
                return await session.with_transaction(commit, read_concern=ReadConcern("snapshot"),
                                                      write_concern=WriteConcern("majority"))
        return await commit(None)
    finally:
        await db.contract_writers.delete_one({**key, "ticket": lease})


async def generate(db, project, user, template):
    """Compatibility endpoint for installed V2.3 clients."""
    report, fingerprint, word, document = await prepare(db, project, user, template)
    if not word:
        missing = report["unknown"] + report["missing_values"]
        raise HTTPException(422, "Champ inconnu ou vide : " + missing[0] if missing else
                            "Ajoutez ou corrigez les balises indiquées au gabarit Word.")
    return await persist(db, project, user, template, report["version"], fingerprint, report["used"], word, document)
