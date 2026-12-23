"""Virtual project folders. Historic documents can be displayed without migrating data."""
from typing import Literal

Folder = Literal["admin", "contracts", "aps", "authorization", "3d", "execution", "site", "other"]
CONTRACTS = {"contrat_initial", "contrat_signe", "contrat_legalise", "contrat_vise"}
DEFAULTS = {
    "admin": {"plan_cadastral", "cin", "titre_foncier", "document_client", "courrier"},
    "contracts": CONTRACTS,
    "aps": {"esquisse", "dwg", "plan", "programme", "brief", "presentation"},
    "authorization": {"autorisation", "planche_autorisation", "permis"},
    "3d": {"rendu_3d", "maquette_3d"},
    "execution": {"plan_execution", "coupe", "facade", "detail"},
    "site": {"document_chantier", "photographie", "pv_chantier", "rapport", "compte_rendu"},
}
BY_CATEGORY = {category: folder for folder, categories in DEFAULTS.items() for category in categories}


def classify(doc):
    """Return a folder for the response only, leaving the underlying record unchanged."""
    if doc.get("project_id") and not doc.get("folder"):
        doc["folder"] = BY_CATEGORY.get(doc.get("category"), "other")
    return doc


async def promote(collection, doc, now):
    """Only completed files supersede same-name documents within their own folder."""
    if not doc.get("project_id") or doc.get("awaiting_file") or doc.get("status") in {"archive", "obsolete"}:
        return
    category = doc.get("category")
    default = BY_CATEGORY.get(category, "other")
    folder = doc.get("folder") or default
    series = {
        "owner_id": doc["owner_id"], "project_id": doc["project_id"],
        "category": category, "title": doc["title"],
        # A missing key (pre-folder document) matches its inferred folder.
        "folder": {"$in": [default, None]} if folder == default else folder,
        "status": {"$nin": ["archive", "obsolete"]}, "awaiting_file": {"$ne": True},
    }
    # A delayed upload must never supersede a newer version uploaded in the meantime.
    newer = await collection.find_one({**series, "created_at": {"$gt": doc["created_at"]}}, {"_id": 1})
    if newer:
        target = {"id": doc["id"]}
    else:
        target = {"$or": [{"created_at": {"$lt": doc["created_at"]}}, {"created_at": None}]}
    await collection.update_many({**series, **target}, {"$set": {"status": "obsolete", "updated_at": now}})
