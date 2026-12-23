"""Small-studio billing invariants shared by FastAPI endpoints.

On Atlas, one revision document turns a balance check followed by an insert
into a serialized transaction, even across API workers. Standalone MongoDB
cannot start transactions. In that case, take an exclusive database lock and
perform exactly one business write (plus the existing numbering counter).
"""
import asyncio
import os
from weakref import WeakValueDictionary
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from secrets import token_hex

from bson import ObjectId
from fastapi import HTTPException
from pymongo import timeout
from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from db import serialize
from money import money, compute_tva


def object_id(value):
    if not isinstance(value, str) or not ObjectId.is_valid(value):
        raise HTTPException(422, "Identifiant invalide")
    return ObjectId(value)


async def prepare(db):
    for collection, key in ((db.factures, "devis_id"), (db.factures, "phase_id"), (db.paiements, "request_id")):
        await collection.create_index(key, name="smk_unique_" + key, unique=True,
                                      partialFilterExpression={key: {"$type": "string"}})
    await db.paiements.create_index("facture_id")
    await db.billing_guards.update_one({"_id": "revision"}, {"$setOnInsert": {"seq": 0}}, upsert=True)


_queues = WeakValueDictionary()


async def write(db, action):
    # Queue local requests to avoid repeated write conflicts on one worker.
    # Cross-process correctness comes from MongoDB, not the asyncio lock.
    key = (asyncio.get_running_loop(), db.name)
    queue = _queues.setdefault(key, asyncio.Lock())
    async with queue:
        return await _write(db, action)


async def _write(db, action):
    topology = db.client.topology_description.topology_type_name
    if topology in ("Unknown", "Single"):
        hello = await db.command("hello")
        transactional = "setName" in hello or hello.get("msg") == "isdbgrid"
    else:
        transactional = topology in ("ReplicaSetWithPrimary", "ReplicaSetNoPrimary", "Sharded", "LoadBalanced")

    if transactional:
        async def commit(session):
            await db.billing_guards.update_one({"_id": "revision"}, {"$inc": {"seq": 1}},
                                               upsert=True, session=session)
            return await action(session=session)
        async with await db.client.start_session() as session:
            return await session.with_transaction(commit, read_concern=ReadConcern("snapshot"),
                                                  write_concern=WriteConcern("majority"))

    # A crashed standalone process cannot permanently block a test studio.
    # The operation deadline is deliberately well inside the lease.
    key = {"_id": "standalone", "owner": token_hex(16)}
    for attempt in range(100):
        now = datetime.now(timezone.utc)
        try:
            await db.billing_guards.update_one(
                {"_id": key["_id"], "until": {"$lte": now}},
                {"$set": {"owner": key["owner"], "until": now + timedelta(minutes=2)}}, upsert=True)
            break
        except DuplicateKeyError:
            await asyncio.sleep(min(.005 * (attempt+1), .05))
    else:
        raise HTTPException(409, "Opération en cours. Actualisez la liste et réessayez.")
    try:
        with timeout(20):
            return await action()
    finally:
        await db.billing_guards.delete_one(key)


async def issuer(db, **opts):
    row = await db.settings.find_one({"_id": "studio_emetteur"}, {"_id": 0, "adresse": 1, "ice": 1}, **opts)
    return row or {"adresse": os.getenv("SMK_STUDIO_ADDRESS", "").strip(), "ice": os.getenv("SMK_STUDIO_ICE", "").strip()}


async def parties(db, data, **opts):
    """Preserve just the printable identity at issue time, not the entire contact."""
    project = None
    if data.project_id:
        project = await db.projects.find_one({"_id": object_id(data.project_id)}, {"nom": 1, "client_id": 1}, **opts)
        if not project:
            raise HTTPException(422, "Projet introuvable")
        if project.get("client_id") != data.client_id:
            raise HTTPException(409, "Vérifiez le client de facturation dans Finance → Projets")
    client = await db.clients.find_one({"_id": object_id(data.client_id)},
                                      {k: 1 for k in ("raison_sociale", "adresse", "ville", "ice")},
                                      **opts)
    if not client or not (client.get("raison_sociale") or "").strip():
        raise HTTPException(422, "Client de facturation introuvable ou incomplet")
    client.pop("_id", None)
    return {"client": client, "project": {"nom": project["nom"]} if project else {}}


async def payment(db, data, pid=None):
    fid = str(object_id(data.facture_id))
    values = data.model_dump(exclude={"request_id"})
    values["facture_id"] = fid
    request_id = str(data.request_id) if data.request_id and pid is None else None

    async def record(**opts):
        if request_id:
            saved = await db.paiements.find_one({"request_id": request_id}, **opts)
            if saved:
                if any(saved.get(k) != v for k, v in values.items()):
                    raise HTTPException(409, "Ce règlement a déjà été enregistré avec d’autres valeurs.")
                return serialize(saved)
        invoice = await db.factures.find_one({"_id": object_id(fid)}, **opts)
        if not invoice:
            raise HTTPException(404, "Facture introuvable")
        query = {"facture_id": fid}
        if pid is not None:
            query["_id"] = {"$ne": object_id(pid)}
        paid = Decimal(0)
        try:
            total = money(compute_tva(invoice["montant_ht"], invoice.get("tva_pct", 20))[1])
            async for item in db.paiements.find(query, {"montant": 1}, **opts):
                paid += money(item["montant"])
        except (ValueError, ArithmeticError, KeyError):
            raise HTTPException(422, "Vérifiez les montants de cette facture et de ses règlements.")
        if paid + money(data.montant) > total:
            available = max(total - paid, Decimal(0))
            raise HTTPException(409, f"Le paiement dépasse le solde disponible de {available:.2f} DH.")
        doc = {**values, "client_id": invoice.get("client_id")}
        if pid is None:
            if request_id:
                doc["request_id"] = request_id
            await db.paiements.insert_one(doc, **opts)
            return serialize(doc)
        updated = await db.paiements.find_one_and_update({"_id": object_id(pid)}, {"$set": doc},
                                                         return_document=True, **opts)
        if not updated:
            raise HTTPException(404, "Paiement introuvable")
        return serialize(updated)
    return await write(db, record)
