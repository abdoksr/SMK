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
GUIDE = """SMK · Lire une maquette Archicad sous Windows

1. Extraire tous les fichiers du ZIP dans un dossier privé et accessible en écriture.
2. Vérifier que Python 3.10 ou ultérieur est installé sur le poste. Aucune extension Python n'est nécessaire.
3. Ouvrir uniquement la maquette souhaitée dans Archicad 24 ou ultérieur. Vérifier les zones avant la lecture.
4. Lancer Lire-la-maquette.cmd dans le dossier extrait. Ne pas modifier ni fermer la maquette pendant la lecture.
5. Contrôler le nouveau fichier SMK-Archicad-…json. Dans le projet concerné, ouvrir l'onglet des plans,
   sélectionner le fichier, comparer le récapitulatif puis confirmer le rattachement au bon projet.

Le lecteur effectue uniquement des demandes de lecture sur 127.0.0.1, port 19723 par défaut.
Pour une instance sur un autre port Archicad connu (19723 à 19743), utiliser la commande suivante
dans le dossier extrait, en adaptant le numéro du port à cette instance.
py -3 -I SMK-Archicad.py --port 19724

Le fichier contient la date UTC, la version, les décomptes de huit types et le bilan des zones mesurables.
Les surfaces sont celles de Zone_CalculatedArea, lorsque cette propriété est disponible à partir de la version 25.
La somme peut être partielle. Vérifier les zones dans Archicad et ne pas l'utiliser automatiquement dans les contrats.
Le lecteur ne transmet aucun fichier à SMK. Seul l'import confirmé depuis le navigateur enregistre le rapport.
Pour tester le DXF, utiliser une copie de travail et vérifier l'échelle en millimètres avant toute utilisation.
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
                    headers={"Content-Disposition": 'attachment; filename="SMK-Archicad.zip"'})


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
