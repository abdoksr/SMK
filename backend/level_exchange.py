"""Checked transfer of a confirmed, rectangular multilevel study. No client file storage."""
from csv import writer
from io import BytesIO, StringIO
import json
from threading import BoundedSemaphore
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile
from zlib import error as CompressionError

from fastapi import HTTPException
from building_exchange import _read, LIMIT
from building_readback import signature, compare
from level_review import validate_stack
from architecture_engine import digest
import bim_geometry
import audit_openings
import spatial_ifc
import studio_cad
import studio_sheets
import plan_sheets
import site_review

# Limit full-building replays on the free single-instance worker.
_GATE = BoundedSemaphore(1)


def _paths(floors):
    validate_stack(floors)
    return ["01-RDC.dxf","02-R1.dxf","03-R2.dxf"][:len(floors)]


def _csv(floors,fr):
    out=StringIO(newline="")
    rows=writer(out, delimiter=";")
    rows.writerow(["Niveau","Altitude (mm)","N°","Pièce","Surface (m²)","Surface utile (m²)"] if fr else
                  ["Storey","Elevation (mm)","No.","Room","Area (m²)","Net area (m²)"])
    def text(v):
        return "'"+v if v.lstrip().startswith(("=","+","-","@")) else v
    for p in floors:
        level=p["level"]
        for c in p["cells"]:
            area=format(c["area_mm2"]/1e6,".6f").rstrip("0").rstrip(".")
            if fr:
                area=area.replace(".",",")
            rows.writerow([text(level["label"]),level["elevation_mm"],c["number"],text(c["name"]),area,
                           "0" if c["role"]=="stairs" else area])
    return out.getvalue().encode("utf-8-sig")


def _make(floors,lang):
    names=_paths(floors)
    access=audit_openings.require(floors)
    scene=bim_geometry.scene(floors,lang)
    audit_openings.compare_scene(access, scene["elements"])
    quantities=scene["quantities"]
    model=spatial_ifc.export(floors,lang)
    for k,entity in (("spaces","SPACE"),("storeys","BUILDINGSTOREY"),("walls","WALL"),
                     ("windows","WINDOW"),("doors","DOOR"),("stairs","STAIR")):
        if model.count(("=IFC"+entity+"(").encode())!=quantities[k]:
            raise ValueError("Inconsistent IFC counts")
    for row in access["openings"]:
        if model.count((",'"+row["tag"]+"',").encode("ascii")) != 1:
            raise ValueError("Missing or repeated IFC tag")
    if b"IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.)" not in model:
        raise ValueError("IFC length unit")
    fr=lang=="fr"
    meta={"format":"SMK-33","status":"concept","units":"mm","origin_xy":[0,0],"revision":digest(floors),
          "levels":[],"access":access,"quantities":quantities,"assumptions":bim_geometry.assumptions(floors,lang)}
    meta.update(services=site_review.services(floors),furniture=site_review.furniture(floors))
    buf=BytesIO()
    with ZipFile(buf,"w",compression=ZIP_DEFLATED,compresslevel=5) as z:
        z.writestr("Maquette.ifc",model)
        z.writestr("Surfaces.csv",_csv(floors,fr))
        if all(p["level"].get("studio")==95 for p in floors):
            from studio86 import assess
            from studio92 import review_pdf
            from studio102 import register_pdf
            from building_exchange import _merge
            meta["studio"]=assess(floors,lang)
            z.writestr("Revue.pdf",review_pdf(meta["studio"],meta["revision"],lang))
            z.writestr("Cotes.pdf",register_pdf(floors,meta["studio"],meta["revision"],lang))
            pages=[]
            for style,filename in (("presentation","Client.pdf"),("technique","Technique.pdf")):
                batch=[plan_sheets.export(f,lang,style,"pdf") for f in floors]
                z.writestr(filename,_merge(batch))
                pages.extend(batch)
            z.writestr("Planches.pdf",_merge(pages))
        else:
            z.writestr("Planches.pdf",plan_sheets.dossier(floors,lang))
        from roof_sheet import roof_pdf
        z.writestr("Toiture.pdf",roof_pdf(floors,lang))
        z.writestr("Coordination.pdf",site_review.coordination_pdf(floors,lang))
        from use_study56 import pdf as use_pdf
        z.writestr("Usages.pdf",use_pdf(floors,lang,access,meta["services"]))
        from bath_sheet74 import pdf as interior_pdf
        interiors = interior_pdf(floors, lang, access)
        if interiors:
            z.writestr("Interieurs.pdf", interiors)
        from profiles84 import pdf as profiles_pdf
        z.writestr("Profils.pdf", profiles_pdf(floors, lang, scene))
        for name,f in zip(names,floors,strict=True):
            info=f["level"]
            reference=None
            for style in ("technique","presentation"):
                drawing=studio_sheets.scene(f,lang,style)
                data=studio_cad.dxf(f,lang,style,drawing=drawing)
                marks=signature(data)
                if style=="technique":
                    reference=marks
                    signature(data,visible=True)
                    if sum(marks["SMK-COTES"].values())!=len(f["dimensions"]):
                        raise ValueError("Incomplete dimensions")
                    meta["levels"].append(dict(file=name,label=info["label"],elevation_mm=info["elevation_mm"],
                        height_mm=info["stairs"]["floor_height_mm"],dimensions=len(f["dimensions"]),
                        print_scale=drawing.scale,usable_m2=f["usable_area"]))
                elif marks!=reference:
                    raise ValueError("Mismatched geometry")
                z.writestr(name if style=="technique" else "Presentation/"+name,data)
        z.writestr("Manifeste.json",json.dumps(meta,ensure_ascii=False,indent=2).encode())
        notes=("Esquisse SMK · Hors exécution\nOuvrir les DXF de la racine en mm dans une copie de travail. "
               "Conserver l’origine XY. Reporter une seule fois les altitudes du manifeste. Imprimer le PDF en A3 à 100 %. "
               "Vérifier séparément les baies, les trémies et les niveaux de l’IFC4.\n"
               "Pour comparer une reprise, réexporter les niveaux en DXF texte UTF-8 avec les calques, données étendues SMK et noms d’origine. "
               "Compresser uniquement ces DXF. Le contrôle 2D porte sur certains calques, dont les points de cote. "
               "Il ne valide ni la mise en page, ni la structure, ni un IFC réimporté." if fr else
               "SMK concept · Not for construction\nUse a copy. Import root DXFs in mm keeping the XY origin. Apply manifest elevations once. "
               "Print at 100% on A3. Separately check openings, voids and storeys in IFC4.\n"
               "Re-export UTF-8 DXFs with original SMK layers, XDATA and filenames. Zip only the returned DXFs. "
               "Only selected 2D layers including dimension endpoints are compared. Layout, structure and returned IFC are outside this check.")
        notes+=("\nLes copies DXF de Presentation/ sont facultatives. Si fournies, leurs calques sont aussi comparés, séparément." if fr else
                "\nDXFs in Presentation/ are optional. If supplied, their layers are checked separately.")
        notes+=("\nLes gaines du diagnostic sont des propositions sans percement de dalle validé.\nRepères par niveau dans le manifeste, les données étendues SMK des DXF et le champ Tag de l’IFC. "
                "P désigne une porte, F une fenêtre. Les accès décrivent des liaisons et ne certifient pas les dégagements." if fr else
                "\nShaft positions are proposals only. No slab piercing is approved.\nStorey tags are in the manifest, DXF SMK XDATA and IFC Tag fields. "
                "P denotes a door, F a window. Logical connections do not certify clearance.")
        notes+=("\nUsages.pdf détaille les baies par étage. Les écrans et les branches en plafond sont des études hors IFC et métrés." if fr else
                "\nUsages.pdf lists openings by storey. Screen and ceiling duct options are excluded from IFC and quantities.")
        if "studio" in meta:
            notes+=("\nStudio SMK · Cotes.pdf pour le repérage par pièce, Client.pdf pour les vues meublées, Technique.pdf pour les plans cotés et Revue.pdf pour les neuf contrôles." if fr else
                    "\nSMK Studio · Cotes.pdf for room spans, Client.pdf for furnished views, Technique.pdf for dimensions, Revue.pdf for the nine design checks.")
        if interiors:
            notes+=("\nInterieurs.pdf présente les pièces d’eau en plan et en élévations partielles. Les finitions sont des variantes hors IFC." if fr else
                    "\nInterieurs.pdf shows bathroom plans and partial elevations. Alternative finishes are excluded from IFC.")
        notes+=("\nProfils.pdf projette les coupes A–A et B–B et les façades nord et sud du modèle sans décor. Les axes des baies se lisent depuis la gauche de chaque vue." if fr else
                "\nProfils.pdf projects sections A–A and B–B and north and south elevations without decorative overlays. Measure opening centres from the left of each view.")
        z.writestr("Controle.txt",(notes+"\n\n"+"\n".join(meta["assumptions"])).encode())
    if len(buf.getvalue())>LIMIT:
        raise ValueError("Archive exceeds roundtrip limit")
    return buf.getvalue()


def _check(floors,lang,raw):
    names=_paths(floors)
    fr=lang=="fr"
    try:
        files=_read(raw,names,studio=True,include_presentation=True,extra_names={"surfaces.csv","cotes.pdf","toiture.pdf","coordination.pdf","usages.pdf","interieurs.pdf","profils.pdf","revue.pdf","technique.pdf","client.pdf"})
    except (ValueError, EOFError, CompressionError, BadZipFile, UnicodeError, NotImplementedError) as exc:
        raise HTTPException(422,"ZIP illisible. Gardez les DXF d’origine, un par étage." if fr else
                            "Invalid ZIP. Keep one DXF per floor, original filenames.") from exc
    rows=[]
    for name,p in zip(names,floors,strict=True):
        if name not in files:
            issues=["Niveau absent." if fr else "Missing floor."]
        else:
            expected=signature(studio_cad.dxf(p,lang,"technique"),visible=True)
            issues=compare(expected,files[name],fr,visible=True)
        copy="Presentation/"+name
        if copy in files:
            furnished=signature(studio_cad.dxf(p,lang,"presentation"),visible=True)
            issues.extend(copy+" · "+item for item in compare(furnished,files[copy],fr,visible=True))
        rows.append(dict(file=name,label=p["level"]["label"],ok=not issues,issues=issues,
                         presentation=copy in files))
    return dict(ok=all(r["ok"] for r in rows),levels=rows,revision=digest(floors))


def exchange(floors,lang,raw=None):
    if not _GATE.acquire(timeout=10):
        raise HTTPException(503,"Export occupé. / Export busy.")
    try:
        return _make(floors,lang) if raw is None else _check(floors,lang,raw)
    finally:
        _GATE.release()
