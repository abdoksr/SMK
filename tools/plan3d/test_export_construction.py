"""Run from tools/plan3d with python -m unittest test_export_construction."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if importlib.util.find_spec("ifcopenshell") is None:
    raise unittest.SkipTest("Dépendance facultative absente, voir requirements-ifc.txt")

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.validate
from ifcopenshell.util.shape import get_volume
from ifcopenshell.util.unit import calculate_unit_scale

if __package__:
    from .export_construction import build_construction
else:
    from export_construction import build_construction


def sample():
    def rect(x, y, w, h):
        return [[x, y], [x+w, y], [x+w, y+h], [x, y+h]]

    # Focused fixture with a net sill, panel and lintel on the upper level.
    floors = [
        dict(label=name, elevation_mm=z, height_mm=2800,
             cells=[dict(name="Entrée", role="entry", polygon=rect(0, 0, 2000, 3000))],
             elements=[dict(kind="slab", z=z-200, height=200, polygon=rect(0, 0, 2000, 3000))])
        for name, z in [("RDC", 0), ("R+1", 2800)]
    ]
    floors[0]["elements"].extend(
        dict(kind="stair", z=175*i, height=175, polygon=rect(0, 280*i, 1000, 280)) for i in range(2)
    )
    floors[1]["cells"].append(dict(name="Terrasse", role="terrace", polygon=rect(0, 3000, 2000, 1000)))
    floors[1]["elements"].extend([
        dict(kind="wall", z=2800, height=900, polygon=rect(0, 0, 1200, 200)),
        dict(kind="window", z=3700, height=1200, polygon=rect(0, 75, 1200, 50)),
        dict(kind="wall", z=4900, height=500, polygon=rect(0, 0, 1200, 200)),
        dict(kind="door", z=2800, height=2100, polygon=rect(1200, 75, 800, 50)),
    ])
    return {"schema": "smk.construction.1", "unit": "mm", "floors": floors}


class ConstructionIFC(unittest.TestCase):
    def test_reopened_world_geometry(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "construction.json"
            target = Path(directory) / "étude.ifc"
            source.write_text(json.dumps(sample()), encoding="utf-8")
            cmd = [sys.executable, str(Path(__file__).with_name("export_construction.py")),
                   str(source), str(target)]
            subprocess.run(cmd, check=True, capture_output=True)
            model = ifcopenshell.open(str(target))
            before = target.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(target.read_bytes(), before)
        self.assertEqual(model.schema, "IFC4")
        logger = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(model, logger)
        self.assertEqual(logger.statements, [])
        self.assertAlmostEqual(calculate_unit_scale(model), .001)
        self.assertEqual(len(model.by_type("IfcSpace")), 2)
        self.assertEqual(len(model.by_type("IfcWall")), 2)
        self.assertEqual(len(model.by_type("IfcDoor")), 1)
        self.assertEqual(len(model.by_type("IfcOpeningElement")), 0)
        self.assertEqual(len(model.by_type("IfcElement")), 7)
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)
        for cls, level, base, top, volume in [
            ("IfcWindow", "R+1", 3.7, 4.9, 1.2*.05*1.2),
            ("IfcDoor", "R+1", 2.8, 4.9, .8*.05*2.1),
            ("IfcStair", "RDC", 0., .35, 2*.175*.28)
        ]:
            element, = model.by_type(cls)
            self.assertEqual(element.ContainedInStructure[0].RelatingStructure.Name, level)
            shape = ifcopenshell.geom.create_shape(settings, element)
            self.assertAlmostEqual(min(shape.geometry.verts[2::3]), base)
            self.assertAlmostEqual(max(shape.geometry.verts[2::3]), top)
            self.assertAlmostEqual(get_volume(shape.geometry), volume)

    def test_unsupported_data(self):
        for data in [dict(unit="mm", floors=[]), {**sample(), "unit": "m"}, {**sample(), "schema": "v0"}]:
            with self.assertRaises(ValueError):
                build_construction(data)
        for updates in [dict(height=0), dict(z=float("nan")), dict(kind="unknown"),
                        dict(polygon=[[0, 0], [1, 1], [2, 2]])]:
            data = sample()
            data["floors"][0]["elements"][0].update(updates)
            with self.assertRaises(ValueError):
                build_construction(data)
        data = sample()
        data["floors"][1]["elevation_mm"] = 0
        with self.assertRaises(ValueError):
            build_construction(data)


if __name__ == "__main__":
    unittest.main()
