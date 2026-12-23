"""Versioned observation prompts. No technical approval is bundled with the code."""
import hashlib
import json
import os
from datetime import datetime, timezone

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool

# Stable item IDs are also used for the history of outstanding issues.
RAW = {
    "earth": ("Terrassement et implantation", "Earthworks and setting out", [
        ("survey", "Référence du levé topographique et du plan d’implantation", "Survey and setting-out drawing references"),
        ("limits", "Repères de parcelle et limites matérialisées", "Boundary markers and marked limits"),
        ("axes", "Axes, alignements et retraits relevés par le géomètre", "Surveyed axes, alignments and setbacks"),
        ("levels", "Cotes de terrassement relevées par zone", "Recorded earthwork levels by zone"),
        ("soil", "Écarts de terrain signalés et avis du spécialiste attendu", "Reported ground variations and specialist review"),
    ]),
    "foundations": ("Fondations", "Foundations", [
        ("record", "Avis de réception du fond de fouille et référence de l’étude de sol", "Excavation inspection and soil report references"),
        ("grid", "Repérage des semelles et longrines sur le plan de structure", "Footing and ground beam references on the structural plan"),
        ("sections", "Dimensions relevées et écarts transmis au BET", "Recorded dimensions and differences sent to engineers"),
        ("steel", "PV de contrôle des armatures avant fermeture", "Reinforcement inspection record before covering"),
        ("pour", "Zones coulées, bons de livraison et rapports d’essais disponibles", "Pour zones, delivery slips and available test records"),
    ]),
    "structure": ("Gros œuvre", "Structural work", [
        ("storey", "Étage, trame et indices des plans de coffrage", "Storey, grid and formwork plan revisions"),
        ("dimensions", "Hauteurs libres et dimensions des baies relevées", "Measured headroom and opening dimensions"),
        ("sleeves", "Réservations et traversées par rapport aux plans de synthèse", "Openings and penetrations against coordinated plans"),
        ("defects", "Fissures, reprises et défauts visibles localisés", "Locations of visible cracks, repairs and defects"),
        ("review", "Avis du BET ou du bureau de contrôle et suites demandées", "Engineering or inspection comments and required follow-up"),
    ]),
    "waterproof": ("Étanchéité", "Waterproofing", [
        ("system", "Zones traitées et système indiqué sur les fiches produits", "Treated areas and system on product sheets"),
        ("base", "État du support constaté avant recouvrement", "Recorded substrate condition before covering"),
        ("edges", "Relevés, raccords et joints visibles", "Visible upstands, connections and joints"),
        ("drains", "Traitement visible des évacuations et traversées", "Visible detailing at drains and penetrations"),
        ("test", "Référence et résultat du PV d’essai fourni par l’entreprise", "Reference and result of contractor test report"),
    ]),
    "electrical": ("Électricité", "Electrical", [
        ("layout", "Emplacements des commandes, prises et points lumineux", "Switch, socket and light locations"),
        ("schedule", "Repérage des équipements sur les plans du lot", "Equipment references on trade drawings"),
        ("access", "Accès prévu aux tableaux et trappes de visite", "Planned access to panels and hatches"),
        ("interfaces", "Conflits apparents avec mobilier, menuiseries et plafonds", "Apparent clashes with furniture, joinery and ceilings"),
        ("tests", "Rapports de mesure et de mise en service de l’électricien", "Electrician's measurement and commissioning reports"),
    ]),
    "plumbing": ("Plomberie", "Plumbing", [
        ("fixtures", "Positions des appareils et attentes par local", "Fixture and connection positions by room"),
        ("paths", "Cheminements et traversées visibles avant fermeture", "Visible routes and penetrations before enclosure"),
        ("access", "Trappes, regards et accès aux organes de maintenance", "Hatches, inspection chambers and maintenance access"),
        ("leaks", "Traces d’humidité et fuites apparentes localisées", "Locations of damp marks and apparent leaks"),
        ("tests", "PV des essais de pression et d’écoulement du plombier", "Plumber's pressure and drainage test reports"),
    ]),
    "joinery": ("Menuiserie", "Joinery", [
        ("schedule", "Repères et dimensions des ouvrages selon la nomenclature", "Unit references and dimensions against schedule"),
        ("finish", "Profils, teintes et finitions selon échantillon retenu", "Profiles, colours and finishes against selected sample"),
        ("direction", "Sens d’ouverture et dégagements constatés", "Observed opening direction and clearances"),
        ("hardware", "Quincaillerie et accessoires présents", "Hardware and accessories present"),
        ("joints", "Jeux, joints périphériques et raccords visibles", "Visible gaps, perimeter seals and junctions"),
    ]),
    "coverings": ("Revêtements", "Floor and wall finishes", [
        ("sample", "Référence, nuance et lot des produits posés", "Installed product reference, shade and batch"),
        ("pattern", "Calepinage, sens de pose et axes de départ", "Pattern, laying direction and starting axes"),
        ("edges", "Coupes, plinthes et finitions en rive", "Cuts, skirting and edge finishes"),
        ("joints", "Alignement des joints et transitions entre matériaux", "Joint alignment and transitions between materials"),
        ("damage", "Éclats, taches ou différences de niveau visibles", "Visible chips, stains or level changes"),
    ]),
    "finishes": ("Finitions", "Final finishes", [
        ("paint", "Teintes et aspect des parois par pièce", "Wall colour and appearance by room"),
        ("ceilings", "Raccords plafonds, corniches et luminaires", "Ceiling, cornice and lighting junctions"),
        ("trim", "Finitions autour des prises, appareils et huisseries", "Finishes around sockets, fixtures and frames"),
        ("touchups", "Retouches localisées avec référence photo", "Touch-up locations with photo reference"),
        ("clean", "Nettoyage et protection des ouvrages terminés", "Cleaning and protection of completed works"),
    ]),
    "provisional": ("Réception provisoire", "Provisional handover", [
        ("scope", "Zones présentées à la réception et parties absentes", "Areas presented for handover and absent parties"),
        ("tour", "Locaux visités, zones inaccessibles et motifs", "Rooms visited, inaccessible areas and reasons"),
        ("records", "Inventaire des plans de récolement, notices et PV transmis", "Inventory of as-built drawings, manuals and records delivered"),
        ("keys", "Inventaire des clés, accès et équipements remis", "Inventory of keys, access devices and equipment handed over"),
        ("pending", "Réserves par lot, entreprises et calendrier de reprise", "Outstanding items by trade, contractor and remediation schedule"),
    ]),
    "definitive": ("Réception définitive", "Final handover", [
        ("record", "Référence du PV provisoire et des visites intermédiaires", "Provisional minutes and interim visit references"),
        ("closed", "Justificatifs de levée pour chaque réserve antérieure", "Evidence of closure for each previous issue"),
        ("defects", "Désordres signalés depuis la réception provisoire", "Defects reported since provisional handover"),
        ("updates", "Mises à jour du dossier des ouvrages exécutés reçues", "Updates to as-built documentation received"),
        ("remaining", "Points encore ouverts et positions des parties consignées", "Remaining items and recorded stakeholder positions"),
    ]),
}


def template(code):
    title, english, items = RAW[code]
    points = [["during", code + "_" + key, fr, en] for key, fr, en in items]
    version = hashlib.sha256(json.dumps([code, title, english, points]).encode()).hexdigest()
    return dict(code=code, title=title, english=english, points=points, version=version)


def reviewer(user):
    return bool(os.getenv("SMK_KHAOULA_USER_ID") == user["id"] and
                os.getenv("FOUNDER_EMAIL") and os.getenv("FOUNDER_PASSWORD") and
                user.get("email", "").lower() == os.environ["FOUNDER_EMAIL"].strip().lower())


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    confirmed: StrictBool


async def approve(db, code, body, user):
    if not reviewer(user):
        raise HTTPException(403, "Validation réservée à Khaoula")
    if code not in RAW or not body.confirmed or template(code)["version"] != body.version:
        raise HTTPException(409, "Relire la version actuelle avant validation")
    record = dict(template(code), reviewer=user["id"], approved_at=datetime.now(timezone.utc).isoformat())
    await db.site_approvals.update_one({"_id": user["id"] + ":" + body.version},
                                       {"$setOnInsert": record}, upsert=True)


async def catalog(db, user):
    templates = [template(code) for code in RAW]
    ids = [user["id"] + ":" + item["version"] for item in templates]
    rows = await db.site_approvals.find({"_id": {"$in": ids}, "reviewer": user["id"]}).to_list(len(ids))
    approved = {row["version"]: row for row in rows}
    for item in templates:
        row = approved.get(item["version"])
        if row:
            item.update(approved_at=row["approved_at"], reviewer=row["reviewer"])
    return templates
