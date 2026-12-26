"""Export IFC4 local de la maquette d’étude SMK P14, hors exécution.

python export_construction.py smk-construction.json maquette.ifc
Les espaces reprennent la convention P13, de plancher à plancher. Les murs
sont des fragments nets. Les portes et fenêtres sont des panneaux indicatifs,
sans relation d’hébergement. Mobilier, garde-corps de détail et réseaux exclus.
"""
import argparse
import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.validate
from ifcopenshell.api import root, spatial, style

if __package__:
    from .export_ifc import build_ifc, items, number, outline
else:
    from export_ifc import build_ifc, items, number, outline


# Class, IFC predefined type, label and presentation colour (illustrative only).
TYPES = {
    "wall": ("IfcWall", "STANDARD", "Mur", "e7dac8"),
    "partition": ("IfcWall", "PARTITIONING", "Cloison", "f4eee5"),
    "parapet": ("IfcWall", "PARAPET", "Acrotère", "e7dac8"),
    "slab": ("IfcSlab", "FLOOR", "Dalle", "c8b69d"),
    "landing": ("IfcSlab", "LANDING", "Palier", "c9ac8f"),
    "roof": ("IfcSlab", "ROOF", "Toiture", "c5b9ad"),
    "court": ("IfcCovering", "FLOORING", "Sol de cour", "b5b49c"),
    "stair": ("IfcStair", "NOTDEFINED", "Escalier", "b88e6a"),
    "door": ("IfcDoor", "DOOR", "Porte", "97633e"),
    "window": ("IfcWindow", "WINDOW", "Fenêtre", "719cae"),
}


def build_construction(data):
    if not isinstance(data, dict) or data.get("schema") != "smk.construction.1" or data.get("unit") != "mm":
        raise ValueError("Un export de construction SMK P14 en millimètres est requis.")
    floors = items(data, "floors")
    # Preserve the original room volumes without enclosing the open terrace.
    model = build_ifc({"unit": "mm", "floors": [
        {**f, "cells": [c for c in items(f, "cells") if c["role"] != "terrace"]}
        for f in floors
    ]})
    model.by_type("IfcProject")[0].Description = (
        "SMK P14 · Éléments nets et espaces sol à sol. Menuiseries sans relation d’hébergement. "
        "Mobilier et réseaux exclus. Esquisse hors exécution."
    )
    body = model.by_type("IfcGeometricRepresentationSubContext")[0]
    up = model.createIfcDirection((0., 0., 1.))
    styles = {}
    storeys = {s.Elevation: s for s in model.by_type("IfcBuildingStorey")}
    if len(storeys) != len(floors):
        raise ValueError("Plusieurs niveaux à la même altitude.")

    for floor in floors:
        storey = storeys[floor["elevation_mm"]]
        products, steps = [], []
        for part in items(floor, "elements"):
            kind = part["kind"]
            if kind not in TYPES:
                raise ValueError("Type d’élément non pris en charge.")
            cls, subtype, name, colour = TYPES[kind]
            depth = number(part["height"])
            if depth <= 0:
                raise ValueError("Hauteur d’élément non positive.")
            if kind not in styles:
                styles[kind] = style.add_style(model, name=name)
                rgb = dict(zip(("Red", "Green", "Blue"), (v/255 for v in bytes.fromhex(colour))))
                style.add_surface_style(model, style=styles[kind], ifc_class="IfcSurfaceStyleShading",
                                        attributes={"SurfaceColour": rgb, "Transparency": .55 if kind == "window" else 0.})
            vertices = [model.createIfcCartesianPoint(p) for p in outline(part["polygon"])]
            curve = model.createIfcPolyline(vertices + vertices[:1])
            profile = model.createIfcArbitraryClosedProfileDef("AREA", None, curve)
            # Absolute source z becomes relative to its storey exactly once.
            origin = model.createIfcCartesianPoint((0., 0., number(part["z"])-storey.Elevation))
            position = model.createIfcAxis2Placement3D(origin)
            solid = model.createIfcExtrudedAreaSolid(profile, position, up, depth)
            style.assign_item_style(model, item=solid, style=styles[kind])
            if kind == "stair":
                steps.append(solid)
            else:
                products.append((cls, subtype, name, [solid]))
        # One stair per storey, not a new stair for every single tread.
        if steps:
            products.append((*TYPES["stair"][:3], steps))
        elements = []
        for i, (cls, subtype, name, solids) in enumerate(products, 1):
            obj = root.create_entity(model, cls, name=f"{name} {i}", predefined_type=subtype)
            rep = model.createIfcShapeRepresentation(body, "Body", "SweptSolid", solids)
            obj.Representation = model.createIfcProductDefinitionShape(None, None, [rep])
            elements.append(obj)
        spatial.assign_container(model, products=elements, relating_structure=storey)
        for obj in elements:
            origin = model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0., 0., 0.)))
            obj.ObjectPlacement = model.createIfcLocalPlacement(storey.ObjectPlacement, origin)
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".ifc":
            raise ValueError("Choisir un nouveau fichier .ifc.")
        model = build_construction(json.loads(args.source.read_text(encoding="utf-8-sig")))
        content = model.to_string()
        check = ifcopenshell.file.from_string(content)
        logger = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(check, logger)
        if logger.statements:
            raise ValueError(logger.statements[0]["message"])
        with args.output.open("x", encoding="utf-8") as target:
            target.write(content)
    except (KeyError, TypeError, ValueError, RuntimeError, OverflowError, OSError) as exc:
        parser.error(f"Export impossible · {exc}")
    print(f"IFC4 · {len(check.by_type('IfcSpace'))} espaces · {len(check.by_type('IfcElement'))} éléments "
          "· murs fragmentés, sans mobilier ni réseaux · esquisse hors exécution")


if __name__ == "__main__":
    main()
