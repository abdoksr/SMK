"""Export local IFC4 des volumes d'esquisse SMK. Hors exécution.

Installer requirements-ifc.txt dans un environnement Python isolé, puis lancer
python export_ifc.py plan.json maquette.ifc
Les polygones simples XY et les altitudes Z sont en mm. Les volumes représentent
les espaces du programme sur la hauteur du niveau, sans murs ni réseaux.
"""
import argparse
import json
import math
from pathlib import Path

import ifcopenshell
from ifcopenshell.api import aggregate, context, root, unit
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Mesure non numérique ou non finie.")
    return float(value)


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 255:
        raise ValueError("Libellé absent ou trop long.")
    return value.strip()


def items(value, key):
    rows = value[key]
    if not isinstance(rows, list) or not rows or not all(isinstance(x, dict) for x in rows):
        raise ValueError(f"Liste manquante ou incorrecte ({key}).")
    return rows


def outline(points):
    if not isinstance(points, list) or len(points) < 3 or not all(
        isinstance(p, list) and len(p) == 2 for p in points
    ):
        raise ValueError("Au moins trois points XY requis.")
    xy = [(number(x), number(y)) for x, y in points]
    if xy[0] == xy[-1]:
        xy.pop()
    if len(set(xy)) != len(xy) or len(xy) < 3:
        raise ValueError("Contour dégénéré.")
    poly = Polygon(xy)
    if not poly.is_valid or not math.isfinite(poly.area) or poly.area <= 0:
        raise ValueError("Contour invalide ou auto-intersecté.")
    return orient(poly).exterior.coords[:-1]


def build_ifc(data):
    if not isinstance(data, dict) or data.get("unit") != "mm":
        raise ValueError("L’unité attendue est mm.")
    model = ifcopenshell.file(schema="IFC4")
    project = root.create_entity(model, "IfcProject", name="SMK · Esquisse hors exécution")
    unit.assign_unit(model, units=[unit.add_si_unit(model, prefix="MILLI")])
    parent = context.add_context(model, context_type="Model")
    body = context.add_context(model, context_type="Model", context_identifier="Body",
                               target_view="MODEL_VIEW", parent=parent)
    up = model.createIfcDirection((0., 0., 1.))

    def spatial(kind, name, container, z=0.):
        obj = root.create_entity(model, kind, name=label(name))
        aggregate.assign_object(model, products=[obj], relating_object=container)
        base = model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0., 0., z)))
        obj.ObjectPlacement = model.createIfcLocalPlacement(
            getattr(container, "ObjectPlacement", None), base)
        return obj

    site = spatial("IfcSite", "Site", project)
    building = spatial("IfcBuilding", "Bâtiment", site)
    for floor in items(data, "floors"):
        z = number(floor["elevation_mm"])
        depth = number(floor["height_mm"])
        if depth <= 0:
            raise ValueError("La hauteur de chaque niveau doit être positive.")
        storey = spatial("IfcBuildingStorey", floor["label"], building, z)
        storey.Elevation = z
        for cell in items(floor, "cells"):
            space = spatial("IfcSpace", cell["name"], storey)
            points = [model.createIfcCartesianPoint(p) for p in outline(cell["polygon"])]
            curve = model.createIfcPolyline(points + points[:1])
            profile = model.createIfcArbitraryClosedProfileDef("AREA", None, curve)
            solid = model.createIfcExtrudedAreaSolid(profile, None, up, depth)
            shape = model.createIfcShapeRepresentation(body, "Body", "SweptSolid", [solid])
            space.Representation = model.createIfcProductDefinitionShape(None, None, [shape])
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        model = build_ifc(json.loads(args.source.read_text(encoding="utf-8-sig")))
        content = model.to_string()
        with args.output.open("x", encoding="utf-8") as target:
            target.write(content)
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
        parser.error(f"Export impossible · {exc}")
    print(f"IFC4 · {len(model.by_type('IfcSpace'))} espaces · esquisse hors exécution")


if __name__ == "__main__":
    main()
