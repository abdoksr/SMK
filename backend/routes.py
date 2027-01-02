from collections import defaultdict
from datetime import datetime, date, timezone
from decimal import Decimal
import hashlib
import re
from typing import Optional, Dict, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, UUID4, ConfigDict, field_validator, model_validator, ValidationError
from starlette.concurrency import run_in_threadpool

import billing
import expenses
from billing import object_id as oid
from money import compute_tva, money
from db import db, serialize, serialize_list
from auth import get_current_user
from numbering import next_numero

router = APIRouter(prefix="/api", tags=["app"])
protect = Depends(get_current_user)


# ----------------------------- helpers -----------------------------


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


class Dated(BaseModel):
    @field_validator("date", "date_emission", "date_echeance", "date_reponse", check_fields=False)
    @classmethod
    def check_date(cls, value, info):
        if not value and info.field_name in ("date_echeance", "date_reponse"):
            return value
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise ValueError("Date incorrecte")
        return value

    @model_validator(mode="after")
    def due_after_issue(self):
        if getattr(self, "date_echeance", None) and self.date_echeance < self.date_emission:
            raise ValueError("L’échéance précède l’émission.")
        if getattr(self, "date_reponse", None) and self.date_reponse < self.date:
            raise ValueError("La réponse précède le devis.")
        return self

    @field_validator("montant", "montant_ht", "tva_pct", mode="before", check_fields=False)
    @classmethod
    def finite_amount(cls, value, info):
        try:
            decimal = Decimal(str(value))
            if not decimal.is_finite() or decimal < 0 or decimal >= 10**13 or decimal != money(decimal):
                raise ValueError
        except (ValueError, ArithmeticError):
            raise ValueError("Saisissez un nombre positif avec deux décimales au maximum.")
        if info.field_name == "montant" and not decimal:
            raise ValueError("Le règlement doit être supérieur à zéro.")
        return float(decimal)


# ----------------------------- Clients -----------------------------

class ClientIn(BaseModel):
    raison_sociale: str
    contact: Optional[str] = ""
    telephone: Optional[str] = ""
    email: Optional[str] = ""
    adresse: Optional[str] = ""
    ville: Optional[str] = ""
    ice: Optional[str] = ""


@router.get("/clients")
async def list_clients(user=protect):
    clients = serialize_list(await db.clients.find().sort("raison_sociale", 1).to_list(None))
    projects = serialize_list(await db.projects.find().to_list(None))
    factures = serialize_list(await db.factures.find().to_list(None))
    paiements = serialize_list(await db.paiements.find().to_list(None))
    for c in clients:
        cid = c["id"]
        c_projects = [p for p in projects if p.get("client_id") == cid]
        c_factures = [f for f in factures if f.get("client_id") == cid]
        total_ttc = sum(compute_tva(_num(f["montant_ht"]), _num(f.get("tva_pct", 20)))[1] for f in c_factures)
        f_ids = {f["id"] for f in c_factures}
        total_encaisse = sum(_num(p["montant"]) for p in paiements if p.get("facture_id") in f_ids)
        c["nb_projets"] = len(c_projects)
        c["total_facture_ttc"] = round(total_ttc, 2)
        c["total_encaisse"] = round(total_encaisse, 2)
        c["solde_du"] = round(total_ttc - total_encaisse, 2)
    return clients


@router.post("/clients")
async def create_client(data: ClientIn, user=protect):
    doc = data.model_dump()
    doc["date_creation"] = datetime.now(timezone.utc).isoformat()
    res = await db.clients.insert_one(doc)
    return serialize(await db.clients.find_one({"_id": res.inserted_id}))


@router.put("/clients/{cid}")
async def update_client(cid: str, data: ClientIn, user=protect):
    await db.clients.update_one({"_id": oid(cid)}, {"$set": data.model_dump()})
    return serialize(await db.clients.find_one({"_id": oid(cid)}))


@router.delete("/clients/{cid}")
async def delete_client(cid: str, user=protect):
    async def remove(**opts):
        for collection in (db.projects, db.devis, db.factures, db.fee_phases):
            if await collection.find_one({"client_id": str(oid(cid))}, {"_id": 1}, **opts):
                raise HTTPException(409, "Client lié à un projet, un devis ou une facture")
        await db.clients.delete_one({"_id": oid(cid)}, **opts)
        return {"ok": True}
    return await billing.write(db, remove)


@router.get("/clients/{cid}")
async def client_detail(cid: str, user=protect):
    client = serialize(await db.clients.find_one({"_id": oid(cid)}))
    if not client:
        raise HTTPException(404, "Client introuvable")
    projects = serialize_list(await db.projects.find({"client_id": cid}).to_list(None))
    factures = await _enrich_factures([f for f in serialize_list(await db.factures.find({"client_id": cid}).to_list(None))])
    f_ids = {f["id"] for f in factures}
    paiements = serialize_list(await db.paiements.find().to_list(None))
    paiements = [p for p in paiements if p.get("facture_id") in f_ids]
    return {"client": client, "projets": projects, "factures": factures, "paiements": paiements}


# ----------------------------- Projects -----------------------------
class ProjectIn(BaseModel):
    nom: str
    client_id: str
    type_projet: str
    date_debut: Optional[str] = ""
    date_fin_prevue: Optional[str] = ""
    statut: str = "En cours"
    budget_previsionnel: float = 0.0


async def _enrich_projects(projects):
    ids = {"project_id": {"$in": [p["id"] for p in projects]}}
    costs, gross, billed = defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal)
    async for item in db.depenses.find(ids, {"project_id": 1, "montant_ht": 1, "tva_pct": 1}):
        key = item["project_id"]
        costs[key] += money(item["montant_ht"])
        gross[key] += money(compute_tva(item["montant_ht"], item.get("tva_pct", 20))[1])
    async for item in db.factures.find(ids, {"project_id": 1, "montant_ht": 1}):
        billed[item["project_id"]] += money(item["montant_ht"])
    clients = {str(c["_id"]): c["raison_sociale"] async for c in db.clients.find({}, {"raison_sociale": 1})}
    for p in projects:
        pid = p["id"]
        ca = billed[pid]
        marge = ca - costs[pid]
        p.update(client_nom=clients.get(p.get("client_id"), "—"),
                 cout_reel=float(gross[pid]), cout_ht=float(costs[pid]),
                 ca_facture=float(ca), marge=float(marge),
                 marge_pct=float(money(marge / ca * 100)) if ca > 0 else 0.0)
    return projects


@router.get("/projects")
async def list_projects(user=protect):
    projects = serialize_list(await db.projects.find().sort("nom", 1).to_list(None))
    return await _enrich_projects(projects)


@router.post("/projects")
async def create_project(data: ProjectIn, user=protect):
    res = await db.projects.insert_one(data.model_dump())
    return serialize(await db.projects.find_one({"_id": res.inserted_id}))


@router.put("/projects/{pid}")
async def update_project(pid: str, data: ProjectIn, user=protect):
    async def edit(**opts):
        return await edit_project(pid, data.model_copy(), **opts)
    return await billing.write(db, edit)


async def edit_project(pid, data, **opts):
    query = {"_id": oid(pid)}
    project = await db.projects.find_one(query, **opts)
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    updates = data.model_dump()
    if project.get("org_project_key"):
        if data.client_id == "new_from_org":
            name = (project.get("org_client_name") or "").strip()
            if not name or project.get("client_id"):
                raise HTTPException(status_code=409, detail="Rechargez le projet avant de choisir le client")
            # The user explicitly requested a new record. Retrying reuses that record.
            source = {"source_org_project": project["org_project_key"]}
            client_doc = ClientIn(raison_sociale=name).model_dump()
            client_doc["date_creation"] = datetime.now(timezone.utc).isoformat()
            await db.clients.update_one(source, {"$setOnInsert": client_doc}, upsert=True, **opts)
            created = await db.clients.find_one(source, **opts)
            data.client_id = str(created["_id"])
        if data.client_id and (not ObjectId.is_valid(data.client_id) or
                               not await db.clients.find_one({"_id": oid(data.client_id)}, **opts)):
            raise HTTPException(status_code=422, detail="Client introuvable")
        updates = {"client_id": data.client_id, "budget_previsionnel": data.budget_previsionnel}
        query["client_id"] = project.get("client_id")
    if project.get("client_id") != data.client_id:
        for collection in (db.factures, db.devis, db.fee_phases):
            if await collection.find_one({"project_id": str(oid(pid))}, {"_id": 1}, **opts):
                raise HTTPException(409, "Un devis, une facture ou des honoraires sont déjà liés au projet.")
    result = await db.projects.update_one(query, {"$set": updates}, **opts)
    if not result.matched_count:
        raise HTTPException(status_code=409, detail="Projet modifié, actualisez la liste")
    return serialize(await db.projects.find_one({"_id": oid(pid)}, **opts))


@router.delete("/projects/{pid}")
async def delete_project(pid: str, user=protect):
    async def remove(**opts):
        if await db.projects.find_one({"_id": oid(pid), "org_project_key": {"$exists": True}}, **opts):
            raise HTTPException(409, "Archivez ce projet dans Organisation")
        for collection in (db.devis, db.factures, db.depenses, db.depense_series, db.fee_phases):
            if await collection.find_one({"project_id": str(oid(pid))}, {"_id": 1}, **opts):
                raise HTTPException(409, "Ce projet contient des pièces financières.")
        await db.projects.delete_one({"_id": oid(pid)}, **opts)
        return {"ok": True}
    return await billing.write(db, remove)


# ----------------------------- Devis et factures -----------------------------
class Issuer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    adresse: str = Field(max_length=400)
    ice: str = Field(max_length=40)


@router.get("/studio-emetteur")
async def get_issuer(user=protect):
    return await billing.issuer(db)


@router.put("/studio-emetteur")
async def set_issuer(data: Issuer, user=protect):
    await db.settings.update_one({"_id": "studio_emetteur"}, {"$set": data.model_dump()}, upsert=True)
    return data.model_dump()


class Piece(Dated):
    # The form's retry key never becomes an editable field or printable data.
    request_id: Optional[UUID4] = Field(default=None, exclude=True)
    client_id: str
    project_id: Optional[str] = ""
    objet: Optional[str] = Field("", max_length=4000)
    montant_ht: float = 0.0
    tva_pct: float = 20.0

    @field_validator("client_id", "project_id")
    @classmethod
    def normalize_id(cls, value):
        return value.lower() if value else value


class DevisIn(Piece):
    date: str
    statut: str = "En attente"
    date_reponse: Optional[str] = ""


class FactureIn(Piece):
    date_emission: str
    type_facture: str = "Facture unique"
    date_echeance: Optional[str] = ""


class Conversion(Dated):
    model_config = ConfigDict(extra="forbid")
    date_emission: str
    date_echeance: Optional[str] = ""
    revision: int = Field(default=0, ge=0, strict=True)


async def insert_piece(data, collection, prefix, source=None, phase_info=None, actor=None, **opts):
    doc = data.model_dump()
    if data.request_id is not None:
        # Reuse the unique _id index, keeping a BSON ObjectId for existing links.
        # Collection, workspace and authenticated author scope each submission.
        if not actor:
            raise HTTPException(403, "Utilisateur de facturation requis.")
        key = f"smk:{db.name}:{prefix}:{actor}:{data.request_id}".encode()
        oid_key = ObjectId(hashlib.sha256(key).digest()[:12])
        saved = await collection.find_one({"_id": oid_key}, **opts)
        if saved:
            if any(saved.get(k) != value for k, value in doc.items()):
                raise HTTPException(409, "Cette demande a déjà créé une autre version. Actualisez la liste.")
            return serialize(saved)
        doc["_id"] = oid_key
    snapshot = await billing.parties(db, data, **opts)
    studio = await billing.issuer(db, **opts)
    if studio.get("adresse") and studio.get("ice"):
        doc["emetteur"] = studio
    doc["identite"] = snapshot
    if source:
        doc.update(devis_id=str(source["_id"]), devis_numero=source["numero"])
        doc["identite"] = source.get("identite") or snapshot
    if phase_info:
        doc.update(phase_info)
    doc["numero"] = await next_numero(db, prefix, **opts)
    await collection.insert_one(doc, **opts)
    return serialize(doc)


# A phase stays a forecast until an admin explicitly confirms its invoice.
class FeePhase(Dated):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=0, strict=True)
    client_id: str
    objet: str = Field(min_length=1, max_length=300)
    montant_ht: float = Field(gt=0)
    tva_pct: float
    date: str


class FeeIssue(Conversion):
    revision: int = Field(gt=0, strict=True)
    confirmed: bool = Field(strict=True)
    type_facture: Literal["Facture d'acompte", "Facture finale", "Facture unique"]


@router.get("/honoraires/{pid}")
async def fee_schedule(pid: str, user=protect):
    project_id = str(oid(pid))
    phases = serialize_list(await db.fee_phases.find({"project_id": project_id}).sort("date", 1).to_list(None))
    bills = {row["phase_id"]: row async for row in db.factures.find(
        {"project_id": project_id, "phase_id": {"$type": "string"}}, {"phase_id": 1, "numero": 1})}
    for phase in phases:
        if bill := bills.get(phase["id"]):
            phase.update(facture_id=str(bill["_id"]), facture_numero=bill["numero"])
    return phases


@router.put("/honoraires/{pid}/{phase}")
async def plan_phase(pid: str, phase: UUID4, data: FeePhase, user=protect):
    key = {"_id": str(phase), "project_id": str(oid(pid))}
    values = data.model_dump(exclude={"revision"})

    async def update(**opts):
        await billing.parties(db, Piece(project_id=key["project_id"], client_id=data.client_id), **opts)
        current = await db.fee_phases.find_one({"_id": key["_id"]}, **opts)
        if current and current["project_id"] != key["project_id"]:
            raise HTTPException(409, "Référence de phase indisponible.")
        if await db.factures.find_one({"phase_id": key["_id"]}, **opts):
            raise HTTPException(409, "Cette phase a déjà été facturée.")
        revision = current["revision"] if current else 0
        if data.revision != revision:
            if data.revision + 1 == revision and all(current[k] == v for k, v in values.items()):
                return serialize(current)
            raise HTTPException(409, "Phase modifiée. Rechargez l’échéancier.")
        row = {**key, **values, "revision": revision + 1}
        await db.fee_phases.replace_one(key, row, upsert=True, **opts)
        return serialize(row)
    return await billing.write(db, update)


@router.post("/honoraires/{pid}/{phase}/facturer")
async def issue_phase(pid: str, phase: UUID4, data: FeeIssue, user=protect):
    if not data.confirmed:
        raise HTTPException(422, "Confirmez la validation de cette phase avant de facturer.")
    key = {"_id": str(phase), "project_id": str(oid(pid))}

    async def issue(**opts):
        row = await db.fee_phases.find_one(key, **opts)
        if not row or data.revision != row["revision"]:
            raise HTTPException(409, "Phase absente ou modifiée. Rechargez l’échéancier.")
        existing = await db.factures.find_one({"phase_id": key["_id"]}, **opts)
        dates = data.model_dump(exclude={"revision", "confirmed"})
        if existing:
            if any(existing.get(k) != v for k, v in dates.items()):
                raise HTTPException(409, "Une autre facture existe déjà pour cette phase.")
            return serialize(existing)
        invoice = FactureIn(**dates, **{k: row[k] for k in
                            ("client_id", "project_id", "montant_ht", "tva_pct", "objet")})
        return await insert_piece(invoice, db.factures, "FA", phase_info={
            "phase_id": key["_id"], "phase_revision": data.revision, "confirmed_by": user["id"],
            "confirmed_at": datetime.now(timezone.utc).isoformat()}, **opts)
    return await billing.write(db, issue)


async def linked_bill(did, **opts):
    return await db.factures.find_one({"devis_id": str(oid(did))}, **opts)


async def editable_quote(did, **opts):
    if await linked_bill(did, **opts):
        raise HTTPException(409, "Ce devis est déjà associé à une facture.")
    doc = await db.devis.find_one({"_id": oid(did)}, **opts)
    if not doc:
        raise HTTPException(404, "Devis introuvable")
    return doc


def _enrich_common(items, clients, projects):
    for it in items:
        tva, ttc = compute_tva(_num(it["montant_ht"]), _num(it.get("tva_pct", 20)))
        it["montant_tva"] = tva
        it["montant_ttc"] = ttc
        identity = it.get("identite") or {}
        it["client_nom"] = identity.get("client", {}).get("raison_sociale") or clients.get(it.get("client_id"), "—")
        it["project_nom"] = identity.get("project", {}).get("nom") or projects.get(it.get("project_id"), "—")
    return items


@router.get("/devis")
async def list_devis(user=protect):
    items = serialize_list(await db.devis.find().sort("numero", -1).to_list(None))
    clients = {c["id"]: c["raison_sociale"] for c in serialize_list(await db.clients.find().to_list(None))}
    projects = {p["id"]: p["nom"] for p in serialize_list(await db.projects.find().to_list(None))}
    links = {row["devis_id"]: row async for row in db.factures.find(
        {"devis_id": {"$type": "string"}}, {"devis_id": 1, "numero": 1})}
    for item in items:
        if invoice := links.get(item["id"]):
            item.update(facture_id=str(invoice["_id"]), facture_numero=invoice["numero"])
    return _enrich_common(items, clients, projects)


@router.post("/devis")
async def create_devis(data: DevisIn, user=protect):
    return await billing.write(db, lambda **opts: insert_piece(data, db.devis, "DEV", actor=user.get("id"), **opts))


@router.put("/devis/{did}")
async def update_devis(did: str, data: DevisIn, user=protect):
    async def update(**opts):
        quote = await editable_quote(did, **opts)
        changes = dict(data.model_dump(), identite=await billing.parties(db, data, **opts))
        doc = await db.devis.find_one_and_update({"_id": quote["_id"]}, {"$set": changes, "$inc": {"revision": 1}},
                                                  return_document=True, **opts)
        return serialize(doc)
    return await billing.write(db, update)


@router.delete("/devis/{did}")
async def delete_devis(did: str, user=protect):
    async def remove(**opts):
        await editable_quote(did, **opts)
        await db.devis.delete_one({"_id": oid(did)}, **opts)
        return {"ok": True}
    return await billing.write(db, remove)


@router.post("/devis/{did}/convertir")
async def convert_quote(did: str, data: Conversion, user=protect):
    # The invoice is the single source of the link. Never rewrite the original quote.
    async def convert(**opts):
        existing = await linked_bill(did, **opts)
        if existing:
            if (existing["date_emission"] != data.date_emission
                    or (existing.get("date_echeance") or "") != (data.date_echeance or "")):
                raise HTTPException(409, "Devis déjà facturé à une autre date. Actualisez la liste.")
            return serialize(existing)
        quote = await db.devis.find_one({"_id": oid(did)}, **opts)
        if not quote:
            raise HTTPException(404, "Devis introuvable")
        if quote.get("revision", 0) != data.revision:
            raise HTTPException(409, "Le devis a été modifié. Actualisez la liste avant de confirmer.")
        if not quote.get("numero"):
            raise HTTPException(422, "Vérifiez le numéro du devis.")
        try:
            invoice = FactureIn(date_emission=data.date_emission, date_echeance=data.date_echeance,
                                client_id=quote["client_id"], project_id=quote.get("project_id"),
                                objet=quote.get("objet"), montant_ht=quote["montant_ht"], tva_pct=quote["tva_pct"])
        except (ValidationError, KeyError):
            raise HTTPException(422, "Vérifiez les données du devis avant conversion.")
        return await insert_piece(invoice, db.factures, "FA", source=quote, **opts)
    return await billing.write(db, convert)


async def _enrich_factures(factures, paiements=None):
    totals = defaultdict(Decimal)
    if paiements is None:
        ids = [f["id"] for f in factures]
        paiements = db.paiements.find({"facture_id": {"$in": ids}}, {"facture_id": 1, "montant": 1})
        paiements = await paiements.to_list(None)
    for row in paiements:
        totals[row.get("facture_id")] += money(row["montant"])
    clients = {str(c["_id"]): c["raison_sociale"] async for c in db.clients.find({}, {"raison_sociale": 1})}
    projects = {str(p["_id"]): p["nom"] async for p in db.projects.find({}, {"nom": 1})}

    today = date.today()
    for f in factures:
        tva, ttc = compute_tva(_num(f["montant_ht"]), _num(f.get("tva_pct", 20)))
        encaisse = float(totals[f["id"]])
        solde = float(money(ttc) - totals[f["id"]])
        if encaisse <= 0:
            statut = "Impayée"
        elif solde <= 0:
            statut = "Payée"
        else:
            statut = "Partiellement payée"
        retard = 0
        ech = f.get("date_echeance")
        if solde > 0 and ech:
            try:
                d = date.fromisoformat(ech)
                if today > d:
                    retard = (today - d).days
            except ValueError:
                pass
        f["montant_tva"] = tva
        f["montant_ttc"] = ttc
        f["montant_encaisse"] = encaisse
        f["solde_du"] = solde
        f["statut"] = statut
        f["jours_retard"] = retard
        f["en_retard"] = retard > 0
        identity = f.get("identite") or {}
        f["client_nom"] = identity.get("client", {}).get("raison_sociale") or clients.get(f.get("client_id"), "—")
        f["project_nom"] = identity.get("project", {}).get("nom") or projects.get(f.get("project_id"), "—")
    return factures


@router.get("/factures")
async def list_factures(user=protect):
    factures = serialize_list(await db.factures.find().sort("numero", -1).to_list(None))
    return await _enrich_factures(factures)


@router.post("/factures")
async def create_facture(data: FactureIn, user=protect):
    return await billing.write(db, lambda **opts: insert_piece(data, db.factures, "FA", actor=user.get("id"), **opts))


@router.put("/factures/{fid}")
async def update_facture(fid: str, data: FactureIn, user=protect):
    async def update(**opts):
        invoice = await db.factures.find_one({"_id": oid(fid)}, **opts)
        if not invoice:
            raise HTTPException(404, "Facture introuvable")
        if invoice.get("devis_id") or invoice.get("phase_id") or await db.paiements.find_one({"facture_id": str(oid(fid))}, **opts):
            raise HTTPException(409, "Facture liée à un devis ou à un paiement. Modification bloquée.")
        changes = dict(data.model_dump(), identite=await billing.parties(db, data, **opts))
        updated = await db.factures.find_one_and_update({"_id": oid(fid)}, {"$set": changes},
                                                         return_document=True, **opts)
        return serialize(updated)
    return await billing.write(db, update)


@router.delete("/factures/{fid}")
async def delete_facture(fid: str, user=protect):
    raise HTTPException(409, "Suppression bloquée pour préserver la facture et ses règlements.")


async def piece_pdf(kind, ref):
    from billing_pdf import render
    doc = serialize(await db[kind].find_one({"_id": oid(ref)}))
    if not doc:
        raise HTTPException(404, "Pièce introuvable")
    if not doc.get("numero") or "montant_ht" not in doc or "tva_pct" not in doc:
        raise HTTPException(422, "Données incomplètes. Vérifiez la pièce avant export.")
    if not doc.get("emetteur"):
        doc["emetteur"] = await billing.issuer(db)
    snapshot = doc.get("identite") or {}
    client = snapshot.get("client") or await db.clients.find_one({"_id": oid(doc.get("client_id"))})
    if not client:
        raise HTTPException(422, "Client introuvable. Vérifiez la pièce avant export.")
    project = snapshot.get("project")
    if project is None and doc.get("project_id"):
        project = await db.projects.find_one({"_id": oid(doc["project_id"])})
    try:
        doc["montant_tva"], doc["montant_ttc"] = compute_tva(doc["montant_ht"], doc["tva_pct"])
        if kind == "factures":
            paid = sum([money(item["montant"]) async for item in db.paiements.find(
                {"facture_id": doc["id"]}, {"montant": 1})], Decimal(0))
            doc.update(montant_encaisse=paid, solde_du=money(doc["montant_ttc"]) - paid)
    except (KeyError, ValueError, ArithmeticError):
        raise HTTPException(422, "Vérifiez les montants de la pièce et des paiements avant export.") from None
    content = await run_in_threadpool(render, kind, doc, client, project or {})
    filename = re.sub("[^A-Za-z0-9_-]", "_", str(doc["numero"]))[:96]
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{filename}.pdf"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/devis/{did}/pdf")
async def quote_pdf(did: str, user=protect):
    return await piece_pdf("devis", did)


@router.get("/factures/{fid}/pdf")
async def invoice_pdf(fid: str, user=protect):
    return await piece_pdf("factures", fid)


# ----------------------------- Paiements -----------------------------
class PaiementIn(Dated):
    date: str
    facture_id: str
    montant: float
    request_id: Optional[UUID4] = None
    mode_paiement: str = "Virement"
    banque: Optional[str] = ""
    notes: Optional[str] = ""


@router.get("/paiements")
async def list_paiements(user=protect):
    paiements = serialize_list(await db.paiements.find().sort("date", -1).to_list(None))
    factures = {f["id"]: f for f in serialize_list(await db.factures.find().to_list(None))}
    clients = {c["id"]: c["raison_sociale"] for c in serialize_list(await db.clients.find().to_list(None))}
    for p in paiements:
        f = factures.get(p.get("facture_id"))
        p["facture_numero"] = f["numero"] if f else "—"
        cid = f.get("client_id") if f else None
        p["client_nom"] = clients.get(cid, "—")
    return paiements


@router.post("/paiements")
async def create_paiement(data: PaiementIn, user=protect):
    return await billing.payment(db, data)


@router.put("/paiements/{pid}")
async def update_paiement(pid: str, data: PaiementIn, user=protect):
    return await billing.payment(db, data, pid)


@router.delete("/paiements/{pid}")
async def delete_paiement(pid: str, user=protect):
    async def remove(**opts):
        result = await db.paiements.delete_one({"_id": oid(pid)}, **opts)
        if not result.deleted_count:
            raise HTTPException(404, "Paiement introuvable")
        return {"ok": True}
    return await billing.write(db, remove)



@router.get("/relances")
async def relances(user=protect):
    factures = await _enrich_factures(serialize_list(await db.factures.find().to_list(None)))
    clients = {c["id"]: c for c in serialize_list(await db.clients.find().to_list(None))}
    out = []
    for f in factures:
        if f["solde_du"] > 0 and f["jours_retard"] > 0:
            r = f["jours_retard"]
            if r <= 15:
                niveau = "1ère relance"
            elif r <= 30:
                niveau = "2ème relance"
            else:
                niveau = "Mise en demeure"
            c = clients.get(f.get("client_id"), {})
            out.append({
                "facture_id": f["id"], "numero": f["numero"], "client_nom": f["client_nom"],
                "client_email": c.get("email", ""), "solde_du": f["solde_du"],
                "jours_retard": r, "niveau": niveau, "date_echeance": f.get("date_echeance"),
            })
    out.sort(key=lambda x: -x["jours_retard"])
    return out


# ----------------------------- Dépenses -----------------------------
class DepenseIn(Dated):
    date: str
    categorie: str = Field(min_length=1, max_length=160)
    fournisseur: Optional[str] = Field("", max_length=500)
    description: Optional[str] = Field("", max_length=4000)
    project_id: Optional[str] = ""
    montant_ht: float = 0.0
    tva_pct: float = 20.0
    mode_paiement: str = "Virement"
    statut_paiement: Literal["Payée", "Impayée"] = "Payée"
    date_reglement: Optional[str] = None

    @field_validator("date_reglement")
    @classmethod
    def valid_settlement(cls, value):
        return expenses.checked_date(value) if value else None

    @model_validator(mode="after")
    def unpaid(self):
        if self.date_reglement and self.statut_paiement != "Payée":
            raise ValueError("Une dépense impayée ne porte pas de date de règlement.")
        return self

    def record(self, previous=None):
        doc = self.model_dump()
        if self.statut_paiement == "Payée":
            # Older clients may omit the field during an edit. Preserve an
            # explicit date, even if the date of the expense itself changes.
            if previous and "date_reglement" not in self.model_fields_set:
                doc["date_reglement"] = previous.get("date_reglement")
            elif previous and not self.date_reglement and previous.get("date_reglement"):
                raise HTTPException(422, "Conservez ou corrigez la date de règlement.")
            elif not self.date_reglement and not (previous and previous.get("statut_paiement") == "Payée"):
                doc["date_reglement"] = self.date
        return doc


@router.get("/depenses")
async def list_depenses(user=protect):
    projection = expenses.METADATA_ONLY if user.get("role") == "admin" else expenses.NO_RECEIPT
    items = serialize_list(await db.depenses.find({}, projection).sort("date", -1).to_list(None))
    projects = {p["id"]: p["nom"] for p in serialize_list(await db.projects.find().to_list(None))}
    for d in items:
        tva, ttc = compute_tva(_num(d["montant_ht"]), _num(d.get("tva_pct", 20)))
        d["montant_tva"] = tva
        d["montant_ttc"] = ttc
        d["project_nom"] = projects.get(d.get("project_id"), "—")
    return items


@router.post("/depenses")
async def create_depense(data: DepenseIn, user=protect):
    async def add(**opts):
        doc = data.record()
        await expenses.validate_project(db, doc, **opts)
        await db.depenses.insert_one(doc, **opts)
        return serialize(doc)
    return await billing.write(db, add)


@router.put("/depenses/{did}")
async def update_depense(did: str, data: DepenseIn, user=protect):
    async def edit(**opts):
        key = {"_id": oid(did)}
        previous = await db.depenses.find_one(key, expenses.METADATA_ONLY, **opts)
        if not previous:
            raise HTTPException(404, "Dépense introuvable.")
        doc = data.record(previous)
        if doc["project_id"] != previous.get("project_id"):
            await expenses.validate_project(db, doc, **opts)
        await db.depenses.update_one(key, {"$set": doc}, **opts)
        return serialize({**previous, **doc})
    return await billing.write(db, edit)


@router.delete("/depenses/{did}")
async def delete_depense(did: str, user=protect):
    async def remove(**opts):
        result = await db.depenses.delete_one(
            {"_id": oid(did), "justificatif": {"$exists": False}}, **opts)
        if not result.deleted_count:
            raise HTTPException(409, "Dépense absente ou protégée par un justificatif.")
        return {"ok": True}
    return await billing.write(db, remove)


@router.post("/depenses/{did}/justificatif")
async def attach_receipt(did: str, request: Request, user=protect):
    expenses.private_receipt(user)
    return await expenses.attach(db, did, request)


@router.get("/depenses/{did}/justificatif")
async def receipt(did: str, user=protect):
    expenses.private_receipt(user)
    return await expenses.download(db, did)


class ExpenseSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    depense_id: str
    request_id: UUID4
    echeances: list[str] = Field(min_length=1, max_length=24)

    @field_validator("echeances")
    @classmethod
    def unique_dates(cls, days):
        if len(set(days)) != len(days):
            raise ValueError("Une date a été indiquée plusieurs fois.")
        return [expenses.checked_date(d) for d in days]


class DueDate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    echeance: str


class ExpenseConfirmation(DueDate):
    depense: DepenseIn


@router.get("/depense-series")
async def list_schedules(user=protect):
    if user.get("role") != "admin":
        raise HTTPException(403, "Échéances réservées à la direction financière.")
    rows = await db.depense_series.find().to_list(None)
    existing = {str(x["_id"]) async for x in db.depenses.find({"serie_id": {"$exists": True}}, {"_id": 1})}
    return [entry for row in rows if (entry := expenses.planned(row, existing))["echeances"]]


@router.post("/depense-series")
async def schedule_expense(data: ExpenseSchedule, user=protect):
    return await billing.write(db, lambda **opts: expenses.schedule(db, data, **opts))


@router.post("/depense-series/{sid}/confirmer")
async def confirm_expense(sid: UUID4, data: ExpenseConfirmation, user=protect):
    return await billing.write(db, lambda **opts: expenses.action(
        db, str(sid), data.echeance, data.depense.record(), **opts))


@router.post("/depense-series/{sid}/ignorer")
async def skip_expense(sid: UUID4, data: DueDate, user=protect):
    return await billing.write(db, lambda **opts: expenses.action(db, str(sid), data.echeance, **opts))


# ----------------------------- Investissements -----------------------------
class InvestIn(BaseModel):
    designation: str
    categorie: str = "Matériel informatique"
    date_acquisition: str
    valeur_ht: float = 0.0
    duree_annees: int = 5


def _enrich_invest(items):
    today = date.today()
    for it in items:
        valeur = _num(it["valeur_ht"])
        duree = int(it.get("duree_annees", 5)) or 1
        taux = round(100.0 / duree, 2)
        amort_annuel = round(valeur / duree, 2)
        annees_ecoulees = 0
        try:
            da = date.fromisoformat(it["date_acquisition"])
            annees_ecoulees = today.year - da.year + (1 if (today.month, today.day) >= (da.month, da.day) else 0)
            annees_ecoulees = max(0, annees_ecoulees)
        except (ValueError, KeyError):
            pass
        annees_amorties = min(annees_ecoulees, duree)
        amort_cumule = round(amort_annuel * annees_amorties, 2)
        vnc = round(max(0.0, valeur - amort_cumule), 2)
        it["taux_annuel"] = taux
        it["amort_annuel"] = amort_annuel
        it["annees_ecoulees"] = annees_ecoulees
        it["amort_cumule"] = amort_cumule
        it["vnc"] = vnc
        it["statut"] = "Totalement amorti" if vnc <= 0.01 else "En cours d'amortissement"
    return items


@router.get("/investissements")
async def list_invest(user=protect):
    return _enrich_invest(serialize_list(await db.investissements.find().sort("date_acquisition", -1).to_list(None)))


@router.post("/investissements")
async def create_invest(data: InvestIn, user=protect):
    res = await db.investissements.insert_one(data.model_dump())
    return serialize(await db.investissements.find_one({"_id": res.inserted_id}))


@router.put("/investissements/{iid}")
async def update_invest(iid: str, data: InvestIn, user=protect):
    await db.investissements.update_one({"_id": oid(iid)}, {"$set": data.model_dump()})
    return serialize(await db.investissements.find_one({"_id": oid(iid)}))


@router.delete("/investissements/{iid}")
async def delete_invest(iid: str, user=protect):
    await db.investissements.delete_one({"_id": oid(iid)})
    return {"ok": True}


# ----------------------------- Settings (taux) -----------------------------
DEFAULT_SETTINGS = {
    "is_tranche1_max": 300000, "is_tranche1_taux": 12.5,
    "is_tranche2_max": 1000000, "is_tranche2_taux": 20.0,
    "is_tranche3_taux": 28.0,
    "cnss_salariale": 4.48, "cnss_patronale": 8.98,
    "amo_patronale": 4.11, "taxe_formation": 1.6,
    "masse_salariale_annuelle": 0.0,
}


async def get_settings():
    s = await db.settings.find_one({"_id": "global"})
    if not s:
        s = {"_id": "global", **DEFAULT_SETTINGS}
        await db.settings.insert_one(s)
    merged = {**DEFAULT_SETTINGS, **{k: v for k, v in s.items() if k != "_id"}}
    return merged


@router.get("/settings")
async def read_settings(user=protect):
    return await get_settings()


@router.put("/settings")
async def write_settings(data: Dict, user=protect):
    data.pop("_id", None)
    await db.settings.update_one({"_id": "global"}, {"$set": data}, upsert=True)
    return await get_settings()


# ----------------------------- Budget -----------------------------
class BudgetIn(BaseModel):
    ca: dict[str, list[float]] = Field(default_factory=dict)
    depenses: dict[str, list[float]] = Field(default_factory=dict)

    @field_validator("ca", "depenses", mode="before")
    @classmethod
    def valid_grid(cls, rows):
        if not isinstance(rows, dict) or len(rows) > 500:
            raise ValueError("Budget incorrect.")
        for key, amounts in rows.items():
            if (not key.strip() or "$" in key or "." in key or "\x00" in key or len(key) > 160
                    or not isinstance(amounts, list) or len(amounts) != 12):
                raise ValueError("Renseignez douze mois par poste.")
            for value in amounts:
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 10**13:
                    raise ValueError("Montant prévisionnel invalide.")
        return rows


@router.get("/budget/{annee}")
async def read_budget(annee: int, user=protect):
    # Expand in memory only. Reading an older grid must not edit the forecast.
    b = await db.budget.find_one({"_id": f"budget-{annee}"}, {"_id": 0}) or {}
    def grid(names, values):
        return {**{name: [0] * 12 for name in names}, **(values or {})}
    return {
        **b, "annee": annee,
        "ca": grid(("Architecture", "Urbanisme", "Architecture d'intérieur"), b.get("ca")),
        "depenses": grid(expenses.CATEGORIES, b.get("depenses")),
    }


@router.put("/budget/{annee}")
async def write_budget(annee: int, data: BudgetIn, user=protect):
    updates = {"annee": annee}
    for section in ("ca", "depenses"):
        for key, amounts in getattr(data, section).items():
            updates[section + "." + key] = amounts
    await db.budget.update_one({"_id": f"budget-{annee}"}, {"$set": updates}, upsert=True)
    return await read_budget(annee, user)
