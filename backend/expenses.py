"""Finance-only expense attachments, payment timing and explicit recurring charges."""
import hashlib
from datetime import date
from urllib.parse import quote

from bson import ObjectId
from fastapi import HTTPException, Response

from billing import object_id
from db import serialize
from document_files import filename, FORMATS


CATEGORIES = (
    "Cahiers de chantier", "Rokhas", "Taxes", "Google Workspace", "ChatGPT",
    "Autres abonnements", "Déplacements", "Salaires", "Fournisseurs",
    "Logiciels", "Marketing", "Charges diverses",
)
MAX_RECEIPT = 4_000_000
RECEIPT_TYPES = {"pdf", "png", "jpg", "jpeg"}
NO_RECEIPT = {"justificatif": 0}
METADATA_ONLY = {"justificatif.content": 0}


def checked_date(value):
    """Reject alternate ISO representations so string comparisons remain valid."""
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("Date incorrecte")
    return value


def settlement(row):
    """Return the actual cash date or the legacy convention, never mutate history."""
    status = row.get("statut_paiement")
    if status == "Impayée":
        return None
    if status != "Payée":
        raise HTTPException(422, "Vérifiez le statut de paiement des dépenses.")
    try:
        return checked_date(row.get("date_reglement") or row.get("date"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Vérifiez la date de règlement des dépenses.") from None


async def validate_project(db, doc, **opts):
    pid = doc.get("project_id")
    if pid:
        if not await db.projects.find_one({"_id": object_id(pid)}, {"_id": 1}, **opts):
            raise HTTPException(422, "Projet introuvable.")
        doc["project_id"] = str(object_id(pid))


def private_receipt(user):
    # An expense can include salary or account information in its receipt.
    if user.get("role") != "admin":
        raise HTTPException(403, "Justificatifs réservés à la direction financière.")


async def attach(db, did, request):
    """Keep the file in the same BSON document as the expense for atomic writes."""
    key = {"_id": object_id(did)}
    if not await db.depenses.find_one(key, {"_id": 1}):
        raise HTTPException(404, "Dépense introuvable.")
    name = filename(request.headers.get("x-file-name", ""))
    ext = name.rsplit(".", 1)[1].lower()
    if ext not in RECEIPT_TYPES:
        raise HTTPException(422, "Choisissez un PDF, un JPEG ou un PNG.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_RECEIPT:
            raise HTTPException(413, "Le justificatif dépasse 4 Mo.")
        raw.extend(chunk)
    if (not raw.startswith(FORMATS[ext]) or (ext == "pdf" and b"%%EOF" not in raw[-1024:])
            or (ext == "png" and raw[-8:] != b"IEND\xaeB`\x82")
            or (ext in ("jpg", "jpeg") and not raw.rstrip().endswith(b"\xff\xd9"))):
        raise HTTPException(422, "Fichier vide, incomplet ou incompatible avec l’extension.")
    metadata = dict(name=name, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    result = await db.depenses.update_one(
        {**key, "justificatif": {"$exists": False}},
        {"$set": {"justificatif": {**metadata, "content": bytes(raw)}}})
    if not result.matched_count:
        current = await db.depenses.find_one(key, METADATA_ONLY)
        if not current:
            raise HTTPException(404, "Dépense introuvable.")
        if current.get("justificatif") != metadata:
            raise HTTPException(409, "Un justificatif est déjà conservé pour cette dépense.")
    return metadata


async def download(db, did):
    record = await db.depenses.find_one({"_id": object_id(did)}, {"justificatif": 1})
    saved = (record or {}).get("justificatif")
    if not saved:
        raise HTTPException(404, "Aucun justificatif disponible.")
    data = saved.get("content")
    if (not isinstance(data, bytes) or len(data) != saved.get("size")
            or hashlib.sha256(data).hexdigest() != saved.get("sha256")):
        raise HTTPException(409, "Intégrité du justificatif à vérifier.")
    return Response(data, media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(saved["name"], safe=""),
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'",
    })


def planned(series, existing):
    """Only the explicit dates that have not been posted or skipped are offered."""
    return {
        "id": series["_id"], **series["modele"],
        "echeances": [day for day, entry in series["dates"].items()
                      if day not in series["ignorees"] and entry not in existing],
    }


async def schedule(db, data, **opts):
    sid = str(data.request_id)
    source_id = str(object_id(data.depense_id))
    current = await db.depense_series.find_one({"_id": sid}, **opts)
    if current:
        if current["source"] == source_id and sorted(current["dates"]) == sorted(data.echeances):
            return {"id": sid}
        raise HTTPException(409, "Cette demande correspond à une autre série.")
    source = await db.depenses.find_one({"_id": object_id(source_id)}, NO_RECEIPT, **opts)
    if not source:
        raise HTTPException(404, "Dépense introuvable.")
    if any(day <= source["date"] for day in data.echeances):
        raise HTTPException(422, "Les échéances doivent suivre la dépense modèle.")
    model = {k: source.get(k) for k in ("project_id", "categorie", "description", "mode_paiement",
                                        "montant_ht", "tva_pct", "fournisseur")}
    await validate_project(db, model, **opts)
    # Reserve an id, not a ledger entry. MongoDB enforces at most one expense per date.
    await db.depense_series.insert_one({
        "_id": sid, "source": source_id, "project_id": model["project_id"], "modele": model,
        "dates": {d: str(ObjectId()) for d in sorted(data.echeances)}, "ignorees": [],
    }, **opts)
    return {"id": sid}


async def action(db, sid, day, charge=None, **opts):
    series = await db.depense_series.find_one({"_id": sid}, **opts)
    if not series or day not in series["dates"]:
        raise HTTPException(404, "Échéance introuvable.")
    key = {"_id": object_id(series["dates"][day])}
    existing = await db.depenses.find_one(key, METADATA_ONLY, **opts)
    if charge is None:
        if existing:
            raise HTTPException(409, "Dépense déjà confirmée.")
        await db.depense_series.update_one({"_id": sid}, {"$addToSet": {"ignorees": day}}, **opts)
        return {"ok": True}
    if day in series["ignorees"]:
        raise HTTPException(409, "Échéance déjà écartée.")
    if charge.get("project_id") != series.get("project_id"):
        raise HTTPException(409, "Le projet de cette échéance a changé.")
    if existing:
        if any(existing.get(k) != value for k, value in charge.items()):
            raise HTTPException(409, "Dépense déjà saisie avec des valeurs différentes.")
        return serialize(existing)
    await validate_project(db, charge, **opts)
    doc = {**key, **charge, "serie_id": sid, "echeance_serie": day}
    await db.depenses.insert_one(doc, **opts)
    return serialize(doc)
