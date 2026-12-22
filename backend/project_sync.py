"""Project metadata travels from the configured studio owner to Finance only."""
import os
import logging
from pymongo.errors import DuplicateKeyError, PyMongoError

logger = logging.getLogger(__name__)
TYPES = {
    "architecture": "Architecture", "architecture_interieure": "Architecture d'intérieur",
    "urbanisme": "Urbanisme", "renovation": "Rénovation", "construction_neuve": "Construction neuve",
    "amenagement": "Aménagement", "etude": "Étude", "concours": "Concours",
    "suivi_chantier": "Suivi de chantier", "mission_partielle": "Mission partielle",
}
STATUSES = {
    "prospect": "Prospect", "a_demarrer": "À démarrer", "en_cours": "En cours",
    "en_attente": "En pause", "bloque": "Bloqué", "termine": "Terminé", "archive": "Archivé",
}


def enabled(user):
    owner = os.getenv("FOUNDER_EMAIL", "").strip().lower()
    admin = os.getenv("ADMIN_EMAIL", "").strip().lower()
    return bool(owner and admin and owner == (user.get("email") or "").strip().lower()
                and (owner == admin or os.getenv("SMK_LINK_STUDIO_ACCOUNTS") == "true")
                and os.getenv("DB_NAME") != os.getenv("DB_NAME_ORG", "smk_org"))


def fields_for(project):
    return {
        "nom": project["name"], "org_client_name": project.get("client_name") or "",
        "type_projet": TYPES.get(project.get("type"), project.get("type") or "Architecture"),
        "date_debut": project.get("start_date") or "", "date_fin_prevue": project.get("target_date") or "",
        "statut": STATUSES.get(project.get("status"), "En cours"),
        "org_revision": project["finance_revision"],
    }


async def publish(org, finance, project, user):
    if not enabled(user) or project["owner_id"] != user["id"] or not project.get("finance_revision"):
        return
    key = {"org_project_key": project["owner_id"] + ":" + project["id"]}
    revision = project["finance_revision"]
    try:
        # An older request must never replace a newer revision, even on concurrent retries.
        try:
            await finance.projects.update_one(
                {**key, "$or": [{"org_revision": {"$lte": revision}}, {"org_revision": {"$exists": False}}]},
                {"$set": fields_for(project), "$setOnInsert": {"client_id": "", "budget_previsionnel": 0}},
                upsert=True,
            )
        except DuplicateKeyError:
            if not await finance.projects.find_one({**key, "org_revision": {"$gte": revision}}, {"_id": 1}):
                raise
        result = await org.projects.update_one(
            {"owner_id": user["id"], "id": project["id"], "finance_revision": revision},
            {"$set": {"finance_pending": False}},
        )
        if result.matched_count:
            project["finance_pending"] = False
    except PyMongoError:
        # The source is already saved. Do not ask the user to create a second project.
        logger.warning("Project sync pending for %s", project["id"])
