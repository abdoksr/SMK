"""Authenticated Archicad kit and immutable, project-scoped aggregate imports."""
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pymongo.errors import DuplicateKeyError

import archicad_reader
import org_routes as org
from studio_ops import director

router = APIRouter(prefix="/api/org")
BASE = "/projects/{pid}/archicad"
MAX_BYTES = 4096
LAUNCHER = """@echo off
setlocal
cd /d "%SystemRoot%\\System32" || exit /b 1
where py.exe >nul 2>&1
if errorlevel 1 goto python
py -3 -I "%~dp0SMK-Archicad.py"
goto done
:python
python -I "%~dp0SMK-Archicad.py"
:done
if errorlevel 1 echo Echec de lecture. Consultez Guide.txt et verifiez Python 3.
pause
"""
GUIDE = """SMK 2.10 · Essai Archicad sur le poste du studio

A. Vérifier l’échelle de l’esquisse 2D

1. Depuis Assistant plans, choisir une variante et télécharger son PDF et son DXF.
   Dans le volet Archicad, sélectionner ce DXF pour le contrôle local du dessin.
   Il reste dans le navigateur. Ce contrôle ne lance pas Archicad.
2. Dans Archicad, ouvrir le DXF dans un document vierge et choisir le millimètre
   dans les réglages de traduction. Ne pas importer dans la maquette originale.
3. Mesurer la largeur et la profondeur entre les faces extérieures opposées des murs.
   Utiliser l’outil de mesure, indépendamment des cotes écrites, et afficher les mm.
   Ignorer le cadre papier, les axes et les traits de cote pour ces deux mesures.
4. Saisir les mesures et la version Archicad dans le volet d’essai de SMK.
   Les mesures doivent correspondre aux dimensions proposées au millimètre près.
   Si elles diffèrent, contrôler les unités, le sens des axes et la variante exportée.
5. Comparer avec le PDF. Activer le calque SMK-SURFACES, masqué par défaut.
   Vérifier les contours, les accents, le nord, les blocs et le sens des portes.
   Réexporter en millimètres en gardant les cotes natives sur SMK-COTES.
   Sélectionner la copie dans SMK. Le contrôle porte sur les points d’attache,
   les axes et les valeurs forcées. Vérifier le rendu imprimé sur le PDF.
   Télécharger la fiche de contrôle locale avant de quitter la variante.
   Les résultats sont déclaratifs et ne constituent pas une validation de conception.

Pour AutoCAD, utiliser le même essai sur une copie du DXF. Sélectionner AutoCAD
sur la fiche et relever la version, les dimensions et les calques. La lecture
de la maquette décrite ci-dessous est réservée à Archicad.

Pour un projet à niveaux, comparer les DXF à la même origine. Contrôler
l’alignement de la trémie entre étages. Sur une copie de l’IFC4, vérifier
les altitudes, les noms et les aires. Seuls les volumes des pièces intérieures
sont représentés. L’emprise d’escalier et le patio sont exclus.

L’import 2D ne crée pas automatiquement de zones BIM. Pour lire les éléments
natifs d’une maquette Archicad, utiliser la procédure suivante, séparément.

B. Tester la lecture seule de la maquette sous Windows

1. Extraire tous les fichiers du ZIP dans un dossier privé et accessible en écriture.
2. Vérifier que Python 3.10 ou ultérieur est installé sur le poste. Aucune extension Python n'est nécessaire.
3. Ouvrir uniquement la maquette souhaitée dans Archicad 24 ou ultérieur. Vérifier les zones avant la lecture.
4. Dans le dossier extrait, ouvrir un terminal et tester uniquement la connexion.
   py -3 -I SMK-Archicad.py --check
   Si le lanceur py est absent, utiliser python -I SMK-Archicad.py --check
   Le diagnostic lit la version et le numéro de compilation, sans créer de fichier.
   Si la réponse est absente ou inattendue, vérifier la version, l’instance et le port.
   Lancer ensuite Lire-la-maquette.cmd pour produire le résumé. Garder la maquette ouverte.
5. Contrôler le nouveau fichier SMK-Archicad-…json. Dans le projet concerné, ouvrir l'onglet des plans,
   sélectionner le fichier et comparer le récapitulatif sans le rattacher lors de cet essai.

Le lecteur effectue uniquement des demandes de lecture sur 127.0.0.1, port 19723 par défaut.
Pour une instance sur un autre port Archicad connu (19723 à 19743), utiliser la commande suivante
dans le dossier extrait, en adaptant le numéro du port à cette instance.
py -3 -I SMK-Archicad.py --port 19724

Le fichier contient la date UTC, la version, les décomptes de huit types et le bilan des zones mesurables.
Les surfaces sont celles de Zone_CalculatedArea, lorsque cette propriété est disponible à partir de la version 25.
La somme peut être partielle. Vérifier les zones dans Archicad et ne pas l'utiliser automatiquement dans les contrats.
Le lecteur ne transmet aucun fichier à SMK. Seul l'import confirmé depuis le navigateur enregistre le rapport.
Ne pas transmettre le JSON lors d’un simple essai local. Fermer la copie de travail sans enregistrer.

SMK 2.8 · Archicad workstation test

1. Download the PDF and DXF of the same option. In SMK, select the DXF for a local check.
2. Open the DXF in a blank Archicad document with the translator set to millimetres.
3. Measure exterior wall faces along both axes. Do not read the dimension labels.
4. Enter the dimensions in mm and your Archicad version in the SMK test panel.
5. Compare layers, contours, accents, north and openings to the PDF.
   Re-export native dimensions on SMK-COTES in mm. Select the copy in SMK to
   compare extension origins and axes and detect overridden text. Save the local
   checklist before leaving this option. The results are self-reported.
6. The separate Windows reader requires Python 3.10 or later and a native model.
   Open only the intended model in Archicad. In the extracted folder, run
   py -3 -I SMK-Archicad.py --check
   The check reads the version and build only. For another known local port, append
   --port 19724 with the correct port. No file is created by this check.
7. To read quantities, run Lire-la-maquette.cmd. The JSON summary stays local
   unless you explicitly attach it in SMK. Partial or unavailable areas must be
   checked in Archicad. No model is modified. Close the test copy without saving.
"""


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Clé dupliquée")
    return data


@router.get(BASE + "/kit")
async def kit(pid: str, user=Depends(director)):
    await org.get_project(pid, user)
    content = BytesIO()
    with ZipFile(content, "w", compression=ZIP_DEFLATED) as bundle:
        bundle.writestr("SMK-Archicad.py", Path(archicad_reader.__file__).read_bytes())
        bundle.writestr("Lire-la-maquette.cmd", LAUNCHER.replace("\n", "\r\n").encode("ascii"))
        bundle.writestr("Guide.txt", GUIDE.replace("\n", "\r\n").encode("utf-8-sig"))
    return Response(content.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="SMK-Archicad.zip"',
                             "Cache-Control": "private, no-store"})


@router.get(BASE)
async def history(pid: str, user=Depends(director)):
    await org.get_project(pid, user)
    rows = org.db.archicad_reports.find({"owner": user["id"], "project": pid},
        {"_id": 0, "report": 1, "imported": 1}).sort([("imported", -1), ("_id", -1)])
    return {"items": await rows.to_list(10)}


@router.post(BASE)
async def attach(pid: str, request: Request, user=Depends(director)):
    project = await org.get_project(pid, user)
    if project.get("status") == "archive":
        raise HTTPException(409, "Projet archivé")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Rapport JSON attendu.")
    raw = bytearray()
    async for part in request.stream():
        if len(raw) + len(part) > MAX_BYTES:
            raise HTTPException(413, "Rapport limité à 4 Kio.")
        raw.extend(part)
    try:
        report = archicad_reader.validate(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique))
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise HTTPException(422, "Rapport Archicad invalide ou incompatible.") from None
    token = json.dumps([user["id"], pid, report], sort_keys=True, allow_nan=False).encode()
    entry = dict(_id=sha256(token).hexdigest(), owner=user["id"], project=pid, report=report,
                 imported=datetime.now(timezone.utc).isoformat())
    try:
        await org.db.archicad_reports.insert_one(entry)
    except DuplicateKeyError:
        return {"created": False}
    return {"created": True}
