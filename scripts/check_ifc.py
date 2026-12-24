"""Check SMK space-only IFC4 exports with optional IfcOpenShell, off-server."""
import argparse
from math import isclose
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape
import ifcopenshell.util.unit
import ifcopenshell.validate


def check(path):
    model = ifcopenshell.open(str(path))
    if model.schema != "IFC4" or ifcopenshell.util.unit.calculate_unit_scale(model) != 0.001:
        raise ValueError("Expected IFC4 with millimetre lengths")
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model, log)
    if log.statements:
        raise ValueError(f"IFC validation produced {len(log.statements)} findings")
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    levels = sorted(model.by_type("IfcBuildingStorey"), key=lambda x: x.Elevation)
    if not levels or levels[0].Elevation != 0:
        raise ValueError("Missing ground level")
    visited = set()
    area = 0.0
    for i, level in enumerate(levels):
        rooms = [room for rel in level.IsDecomposedBy for room in rel.RelatedObjects]
        if not rooms:
            raise ValueError("Empty storey")
        for room in rooms:
            if room.GlobalId in visited or not room.is_a("IfcSpace"):
                raise ValueError("Unexpected spatial hierarchy")
            visited.add(room.GlobalId)
            shape = ifcopenshell.geom.create_shape(settings, room)
            z = shape.geometry.verts[2::3]
            if not z or not isclose(min(z), level.Elevation / 1000, abs_tol=1e-6):
                raise ValueError("Incorrect room elevation")
            if i + 1 < len(levels) and not isclose(max(z), levels[i+1].Elevation / 1000, abs_tol=1e-6):
                raise ValueError("Room top does not match next storey")
            net, = (q.AreaValue for rel in room.IsDefinedBy for q in rel.RelatingPropertyDefinition.Quantities
                    if q.Name == "NetFloorArea")
            volume = ifcopenshell.util.shape.get_volume(shape.geometry)
            if volume <= 0 or not isclose(volume, net * (max(z) - min(z)), abs_tol=1e-5):
                raise ValueError("Mismatch between extruded space and reported floor area")
            area += net
    if len(visited) != len(model.by_type("IfcSpace")):
        raise ValueError("Orphan space")
    print(f"{path.name}   {len(levels)} levels   {len(visited)} spaces   {area:.2f} m²")
    return len(levels), len(visited), area


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    for file in parser.parse_args().files:
        check(file)
