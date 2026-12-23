"""One immutable, owner-scoped attachment per document version.

Keep binary data out of document lists and legacy clients. Files are downloaded
as attachments only. No parser or converter executes an uploaded plan.
"""
import hashlib
import re
from urllib.parse import unquote, quote, urlsplit
from uuid import uuid4

from fastapi import HTTPException, Response

MAX_BYTES = 12_000_000
FORMATS = {
    "pdf": (b"%PDF-",), "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",),
    "docx": (b"PK\x03\x04",), "xlsx": (b"PK\x03\x04",),
    "dwg": (b"AC10",), "dxf": (b"0", b"999", b"AutoCAD Binary DXF"),
    "ifc": (b"ISO-10303-21;",), "glb": (b"glTF",),
    "skp": (b"\xff\xfe\xff\x0e", b"\xff\xfe\xff\x0d"),
    # PRONOM fmt/1913, Archicad 17+. This is a family signature, not a BIM parser.
    "pln": (b"ROF FDB ",),
}


def private_link(value):
    """Store only a reference. Never visit the URL or presume its access rights."""
    if not value:
        return value
    value = value.strip()
    if not value:
        return ""
    try:
        url = urlsplit(value)
        if (len(value) <= 4096 and not re.search(r'[\s\x00-\x1f\x7f\\]', value)
                and url.scheme == "https" and url.hostname and url.username is None
                and "%" not in url.netloc and url.port != 0):
            return value
    except ValueError:
        pass
    raise ValueError("Indiquez un lien HTTPS privé valide, sans identifiant ni mot de passe.")


def filename(header):
    name = unquote(header)
    if (not name.strip() or name != name.strip() or len(name.encode()) > 220
            or re.search(r'[\x00-\x1f\x7f/\\:*?"<>|\u202a-\u202e\u2066-\u2069]', name)
            or name.startswith(".") or "." not in name
            or name.rsplit(".", 1)[1].lower() not in FORMATS):
        raise HTTPException(422, "Nom ou format de fichier non pris en charge")
    return name


async def upload(db, key, request, updated):
    doc = await db.documents.find_one(key, {"_id": 1, "attachment": 1})
    if not doc:
        raise HTTPException(404, "Document introuvable")
    name = filename(request.headers.get("x-file-name", ""))
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Au-delà de 12 Mo, utilisez un lien HTTPS à accès restreint.")
        raw.extend(chunk)
    ext = name.rsplit(".", 1)[1].lower()
    if ext == "pln":
        # Unlike text formats, the signature must begin at byte zero.
        if not raw.startswith(FORMATS[ext]) or len(raw) <= len(FORMATS[ext][0]):
            raise HTTPException(422, "Format Archicad 17+ non reconnu. Vérifiez le fichier PLN ou utilisez un lien privé.")
    elif not raw[:128].lstrip().startswith(FORMATS[ext]):
        raise HTTPException(422, "Contenu vide ou incompatible avec le format du fichier")
    digest = hashlib.sha256(raw).hexdigest()
    # Retries after a lost response are safe, even if two uploads race.
    if not doc.get("attachment"):
        blob_id = uuid4().hex
        metadata = dict(blob_id=blob_id, name=name, size=len(raw), sha256=digest)
        await db.document_files.insert_one({"_id": blob_id, **key, "content": bytes(raw)})
        result = await db.documents.update_one(
            {**key, "attachment": {"$exists": False}},
            {"$set": {"attachment": metadata, "updated_at": updated}})
        if result.matched_count:
            return metadata
        await db.document_files.delete_one({"_id": blob_id, **key})
        doc = await db.documents.find_one(key, {"attachment": 1})
    saved = (doc or {}).get("attachment", {})
    if saved.get("sha256") == digest and saved.get("name") == name:
        return saved
    raise HTTPException(409, "Cette pièce existe déjà. Ajoutez une nouvelle version.")


async def download(db, key):
    doc = await db.documents.find_one(key, {"attachment": 1})
    meta = (doc or {}).get("attachment")
    if not meta:
        raise HTTPException(404, "Aucun fichier disponible")
    file = await db.document_files.find_one({"_id": meta["blob_id"], **key})
    if not file:
        raise HTTPException(404, "Pièce jointe indisponible")
    if hashlib.sha256(file["content"]).hexdigest() != meta["sha256"]:
        raise HTTPException(409, "Intégrité du fichier à vérifier")
    return Response(file["content"], media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(meta["name"], safe=""),
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    })
