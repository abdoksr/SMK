"""Offline quality checks on an SMK IFC4 file, using optional IfcOpenShell.

Default checks require the physical products of V2.11. For archived space-only
studies pass --legacy-spaces. Neither mode opens a CAD application.
"""
import argparse
from math import isclose
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.shape
import ifcopenshell.util.unit
import ifcopenshell.validate


def _expect(value, target, metric):
    if not isclose(value, target, abs_tol=1e-5):
        raise ValueError(f"Incorrect {metric} for {value} vs {target}")


def _mesh(settings, obj):
    mesh = ifcopenshell.geom.create_shape(settings, obj)
    verts = mesh.geometry.verts
    volume = ifcopenshell.util.shape.get_volume(mesh.geometry)
    if not verts or volume <= 0:
        raise ValueError(f"Empty or negative {obj.is_a()} geometry")
    spans = tuple((min(verts[k::3]), max(verts[k::3])) for k in range(3))
    return volume, spans


def _quantities(obj):
    return {q.Name: q[3] for rel in obj.IsDefinedBy for q in rel.RelatingPropertyDefinition.Quantities}


def _verify_product(settings, obj, base, ceiling, summary):
    vol, ((left, right), (bottom, top), (lo, hi)) = _mesh(settings, obj)
    q = _quantities(obj)
    if obj.is_a("IfcDoor") or obj.is_a("IfcWindow"):
        rel, = obj.FillsVoids
        opening = rel.RelatingOpeningElement
        host, = opening.VoidsElements
        if not host.RelatingBuildingElement.is_a("IfcWall"):
            raise ValueError("Infill must be attached to a wall")
        _, hole = _mesh(settings, opening)
        for a, b in zip(((left, right), (bottom, top), (lo, hi)), hole):
            if a[0] < b[0]-1e-6 or a[1] > b[1]+1e-6:
                raise ValueError("Infill outside its opening")
        width = max(right-left, top-bottom)
        _expect(obj.OverallWidth/1000, width, "opening width")
        _expect(obj.OverallHeight/1000, hi-lo, "opening height")
        _expect(q["Area"], width*(hi-lo), "infill area")
        if obj.is_a("IfcDoor"):
            _expect(lo, base, "door threshold")
            if not 0 < q["ClearWidth"] <= obj.OverallWidth:
                raise ValueError("Inconsistent clear width")
            summary["doors"] += 1
        else:
            summary["windows"] += 1
    elif obj.is_a("IfcWall"):
        _expect(lo, base, "wall base")
        _expect(hi, ceiling, "wall top")
        _expect(vol, q["NetVolume"], "wall net volume after openings")
        summary["partition_m3" if obj.PredefinedType == "PARTITIONING" else "wall_m3"] += vol
    elif obj.is_a("IfcSlab"):
        _expect(hi, base, "floor finish")
        _expect(vol, q["NetVolume"], "slab net volume after openings")
        _expect(vol/(hi-lo), q["NetArea"], "net slab area")
        summary["slab_m2"] += vol/(hi-lo)
        return lo
    else:
        raise ValueError("Unexpected element")
    return None


def _verify_stair(settings, stair, base, upper, shaft):
    parts = [obj for rel in stair.IsDecomposedBy for obj in rel.RelatedObjects]
    landing, = [p for p in parts if p.is_a("IfcSlab") and p.PredefinedType == "LANDING"]
    flights = [p for p in parts if p.is_a("IfcStairFlight")]
    if len(flights) != 2:
        raise ValueError("Two flights required")
    landing_vol, landing_bounds = _mesh(settings, landing)
    _expect(landing_bounds[2][1], (base+upper)/2, "landing elevation")
    _expect(landing_vol, _quantities(landing)["NetVolume"], "landing volume")
    height = 0
    _, hole = _mesh(settings, shaft)
    for part in [*flights, landing]:
        _, bounds = _mesh(settings, part)
        for (a, b), (x, y) in zip(bounds[:2], hole[:2]):
            if a < x-1e-6 or b > y+1e-6:
                raise ValueError("Stair outside the shaft")
        if part != landing:
            height += part.NumberOfRisers*part.RiserHeight/1000
            _expect(part.NumberOfTreads*part.TreadLength/1000, bounds[1][1]-bounds[1][0], "flight length")
    _expect(height, upper-base, "sum of riser heights")


def verify(path, legacy_spaces=False):
    model = ifcopenshell.open(str(path))
    if model.schema != "IFC4" or ifcopenshell.util.unit.calculate_unit_scale(model) != 0.001:
        raise ValueError("Expected IFC4 with millimetre lengths")
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(model, log, express_rules=True)
    if log.statements:
        raise ValueError(f"IFC validation produced {len(log.statements)} findings")
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    levels = sorted(model.by_type("IfcBuildingStorey"), key=lambda x: x.Elevation)
    if not levels or levels[0].Elevation != 0:
        raise ValueError("Missing ground level")
    summary = dict(storeys=len(levels), spaces=0, area_m2=0, stairs=0,
                   wall_m3=0, partition_m3=0, slab_m2=0, doors=0, windows=0)
    visited = set()
    previous_top = None
    stair = None
    for i, level in enumerate(levels):
        rooms = [room for rel in level.IsDecomposedBy for room in rel.RelatedObjects]
        if not rooms:
            raise ValueError("Empty storey")
        base = level.Elevation/1000
        ceiling = None
        for room in rooms:
            if room.GlobalId in visited or not room.is_a("IfcSpace"):
                raise ValueError("Unexpected spatial hierarchy")
            visited.add(room.GlobalId)
            volume, (_, _, (lo, hi)) = _mesh(settings, room)
            _expect(lo, base, "room elevation")
            if ceiling is not None:
                _expect(hi, ceiling, "room ceiling")
            ceiling = hi
            q = _quantities(room)
            _expect(volume, q["NetFloorArea"]*(hi-lo), "extruded room volume")
            if not legacy_spaces:
                _expect(volume, q["NetVolume"], "net volume")
            summary["area_m2"] += q["NetFloorArea"]
        if legacy_spaces:
            if i:
                _expect(previous_top, base, "level alignment")
        else:
            elements = [obj for rel in level.ContainsElements for obj in rel.RelatedElements]
            slab, = [o for o in elements if o.is_a("IfcSlab")]
            if not any(o.is_a("IfcWall") for o in elements):
                raise ValueError("Missing physical walls")
            for obj in elements:
                if not obj.is_a("IfcStair"):
                    bottom = _verify_product(settings, obj, base, ceiling, summary)
                    if obj == slab and i:
                        _expect(bottom, previous_top, "upper slab soffit")
            if i:
                shaft, = [r.RelatedOpeningElement for r in slab.HasOpenings]
                _verify_stair(settings, stair, levels[i-1].Elevation/1000, base, shaft)
            stairs = [o for o in elements if o.is_a("IfcStair")]
            if len(stairs) != int(i+1 < len(levels)):
                raise ValueError("Missing or additional stair")
            if stairs:
                stair, = stairs
                summary["stairs"] += 1
        previous_top = ceiling
    summary["spaces"] = len(visited)
    if len(visited) != len(model.by_type("IfcSpace")):
        raise ValueError("Orphan space")
    return summary


def check(path, legacy_spaces=False):
    q = verify(path, legacy_spaces)
    print(f"{path.name}   {q['storeys']} levels   {q['spaces']} spaces   {q['area_m2']:.2f} m²   "
          f"{q['doors']} doors   {q['windows']} windows   {q['stairs']} stairs")
    return q["storeys"], q["spaces"], q["area_m2"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--legacy-spaces", action="store_true", help="Verify room volumes of V2.10 exports only")
    args = parser.parse_args()
    for file in args.files:
        check(file, args.legacy_spaces)
