"""Depuis tools/plan3d, exécuter python -m unittest test_export_ifc."""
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
    from .export_ifc import build_ifc
else:
    from export_ifc import build_ifc


def example():
    return {"unit": "mm", "floors": [
        {"label": name, "elevation_mm": z, "height_mm": 2600, "cells": [
            {"name": "Séjour", "polygon": [[0, 0], [0, 3000], [4000, 3000], [4000, 0]]}
        ]} for name, z in [("RDC", 0), ("R+1", 2600)]
    ]}


class TestIFC(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            source, target = [Path(directory) / n for n in ("plan.json", "plan.ifc")]
            source.write_text(json.dumps(example()), encoding="utf-8")
            cmd = [sys.executable, str(Path(__file__).with_name("export_ifc.py")), str(source), str(target)]
            subprocess.run(cmd, check=True, capture_output=True)
            model = ifcopenshell.open(str(target))
            self.assertEqual(model.schema, "IFC4")
            logger = ifcopenshell.validate.json_logger()
            ifcopenshell.validate.validate(model, logger)
            self.assertEqual(logger.statements, [])
            self.assertAlmostEqual(calculate_unit_scale(model), .001)
            self.assertEqual(len(model.by_type("IfcBuildingStorey")), 2)
            spaces = model.by_type("IfcSpace")
            self.assertEqual(len(spaces), 2)
            settings = ifcopenshell.geom.settings()
            settings.set("use-world-coords", True)
            for room, z in zip(spaces, [0., 2.6]):
                self.assertEqual(room.Name, "Séjour")
                storey = room.Decomposes[0].RelatingObject
                self.assertEqual(storey.Elevation, z * 1000)
                shape = ifcopenshell.geom.create_shape(settings, room)
                self.assertAlmostEqual(get_volume(shape.geometry), 31.2)
                self.assertAlmostEqual(min(shape.geometry.verts[2::3]), z)
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def test_concave_closed_contour(self):
        data = example()
        data["floors"][0]["cells"][0]["polygon"] = [
            [0, 0], [4000, 0], [4000, 1000], [2000, 1000], [2000, 3000], [0, 3000], [0, 0]
        ]
        model = build_ifc(data)
        shape = ifcopenshell.geom.create_shape(ifcopenshell.geom.settings(), model.by_type("IfcSpace")[0])
        self.assertAlmostEqual(get_volume(shape.geometry), 20.8)

    def test_invalid_input(self):
        for obj in ({"unit": "m"}, {"unit": "mm", "floors": []}):
            with self.assertRaises(ValueError):
                build_ifc(obj)
        for points in ([[0, 0], [0, 10], [10, 0], [10, 10]],
                       [[0, 0], [1, 2], [2, float("nan")]]):
            data = example()
            data["floors"][0]["cells"][0]["polygon"] = points
            with self.assertRaises(ValueError):
                build_ifc(data)
        data = example()
        data["floors"][0]["height_mm"] = 0
        with self.assertRaises(ValueError):
            build_ifc(data)


if __name__ == "__main__":
    unittest.main()
