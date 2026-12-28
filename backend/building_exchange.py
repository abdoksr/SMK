"""Whole-building export, limited to the confirmed guided study in memory."""
from io import BytesIO
import json
from threading import Lock
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as CompressionError

import pypdfium2 as pdfium

import building_ifc
import guide_files
from building_readback import compare, signature


LIMIT = 4 * 1024 * 1024
_MAX_FILE = 2_000_000
_PDF_LOCK = Lock()


def _names(stack):
    if not 2 <= len(stack) <= 5:
        raise ValueError("Expected a guided building")
    return [f"{i+1:02}-{label}.dxf" for i, label in enumerate(
        ["RDC", *(f"R{i}" for i in range(1, len(stack)-1)), "Terrasse"])]


def _merge(pages):
    stream = BytesIO()
    # Only locally generated one-page sheets ever enter PDFium.
    with _PDF_LOCK, pdfium.PdfDocument.new() as merged:
        for page in pages:
            with pdfium.PdfDocument(page) as source:
                if len(source) != 1:
                    raise ValueError("Expected one sheet")
                merged.import_pages(source)
        if len(merged) != len(pages):
            raise ValueError("Incomplete booklet")
        merged.save(stream)
    return stream.getvalue()


def _instructions(fr):
    if fr:
        return """SMK / Étude provisoire hors exécution
Décompresser dans un dossier vide. Imprimer les planches à 100 % selon leurs échelles.
Utiliser un projet d'essai vierge et relever la version d'Archicad et le traducteur.
1. Ouvrir chaque DXF de niveau en mm dans l'espace objet. Garder le même zéro XY,
   sans translation, rotation ou changement d'échelle. Appliquer les Z du Manifeste
   une seule fois. Contrôler la baie sur rue, la cour et les paliers par superposition.
2. Réexporter chaque niveau en DXF texte UTF-8 sous le nom initial dans un autre
   dossier. Conserver les calques SMK, les textes simples et les polylignes fermées.
   Compresser uniquement ces DXF de démonstration. Le contrôle du ZIP transmet
   les fichiers au serveur. Ne jamais y inclure un dossier client.
3. Ouvrir le fichier IFC4 séparément. Vérifier les unités, les altitudes, les marches
   et les ouvertures en coupe. Une traduction en objet natif n'est pas garantie.
   Les baies sont indicatives. Seuils, protections, poutres et structure à étudier.
Le contrôle automatique compare les tracés 2D ciblés. Il ne vérifie ni la structure,
ni l'IFC de retour, ni la mise en page, ni l'origine logicielle d'un fichier.
"""
    return """SMK / Concept only. Not for construction.
Unzip to a new folder. Print at actual size. Record Archicad and translator versions.
1. In an empty test project open each floor DXF in model millimetres. Keep common
   XY origin and orientation. Use manifest elevations just once. Check the street
   frontage, court, landings and opening by overlay.
2. Return each storey to a separate directory as a UTF-8 text DXF with its original
   name. Keep SMK layers, TEXT and closed polylines. ZIP only these test DXFs.
   ZIP verification sends the files to the server. Never include client data.
3. Open the IFC4 separately. Check storeys, treads and slab voids in section.
   Native object translation is not guaranteed. Openings are indicative. Verify
   thresholds, guards, beams and structure independently.
The archive check compares selected 2D linework only. Structure, returned IFC,
paper layout and software provenance are outside its scope.
"""


def package(stack, lang="fr"):
    names = _names(stack)
    target = BytesIO()
    pages = []
    meta = dict(units="mm", origin_xy=[0, 0], drawing="2D", levels=[], status="concept")
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for name, plan in zip(names, stack):
            source = guide_files.dxf(plan, lang)
            signature(source)
            archive.writestr(name, source)
            pages.append(guide_files.pdf(plan, lang))
            stair = plan["level"]["stairs"]
            meta["levels"].append(dict(
                file=name, label=plan["label"], elevation_mm=plan["elevation_mm"],
                height_mm=plan["height_mm"], stair=stair.get("kind", "u"),
                risers_up=stair["risers"] if stair["up"] else 0,
                going_mm=stair["going_mm"] if stair["up"] else None,
                slab_opening=bool(stair["down"]),
            ))
        if stack[0]["level"]["stairs"].get("kind") == "l":
            import vertical_section
            pages.append(vertical_section.pdf(stack, lang))
            archive.writestr("Coupe.pdf", pages[-1])
            archive.writestr("Coupe.dxf", vertical_section.dxf(stack, lang))
        archive.writestr("Planches.pdf", _merge(pages))
        archive.writestr("Maquette.ifc", building_ifc.export(stack, lang))
        archive.writestr("Manifeste.json", json.dumps(meta, ensure_ascii=False, indent=2))
        archive.writestr("Controle.txt", _instructions(lang == "fr"))
    return target.getvalue()


def _read(raw, names):
    """Do not extract paths, process nested archives or open user PDF/IFC content."""
    extras = {"coupe.pdf", "coupe.dxf", "planches.pdf", "maquette.ifc", "manifeste.json", "controle.txt"}
    if not raw.startswith(b"PK\x03\x04") or len(raw) > LIMIT:
        raise ValueError("Expected small ZIP")
    returned = {}
    with ZipFile(BytesIO(raw)) as archive:
        if len(archive.filelist) > 20:
            raise ValueError("Entry limit")
        allowed = {n.casefold(): n for n in names}
        for item in archive.infolist():
            path = item.filename.replace("\\", "/")
            if (path.startswith("/") or ":" in path or ".." in path.split("/") or
                    item.flag_bits & 1 or item.orig_filename != item.filename):
                raise ValueError("Unexpected path or encryption")
            if item.is_dir():
                continue
            base = path.rsplit("/", 1)[-1].casefold()
            if base in extras:
                continue
            key = allowed.get(base)
            if (not key or key in returned or item.file_size > _MAX_FILE or
                    item.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                raise ValueError("Unexpected member")
            with archive.open(item) as handle:
                buf = handle.read(_MAX_FILE+1)
            if len(buf) != item.file_size:
                raise ValueError("Size mismatch")
            returned[key] = buf
    return returned


def check(stack, lang, raw):
    """Compare each returned model with the server's own recomputed export."""
    names = _names(stack)
    fr = lang == "fr"
    try:
        returned = _read(raw, names)
    except (BadZipFile, UnicodeError, EOFError, CompressionError, ValueError, NotImplementedError):
        error = ("ZIP invalide. Garder uniquement les DXF des niveaux, avec les noms d’origine, sans doublon."
                 if fr else "Invalid ZIP. Keep only the floor DXFs, original names, no duplicates.")
        return dict(ok=False, levels=[], issues=[error])
    rows = []
    for name, plan in zip(names, stack):
        if name not in returned:
            issues = ["Niveau absent." if fr else "Missing level."]
        else:
            issues = compare(signature(guide_files.dxf(plan, lang)), returned[name], fr)
        rows.append(dict(label=plan["label"], file=name, elevation_mm=plan["elevation_mm"],
                         ok=not issues, issues=issues))
    return dict(ok=all(row["ok"] for row in rows), levels=rows, issues=[])
