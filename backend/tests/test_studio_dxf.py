"""Read exported files as DXF and measure model-space entities independently."""
from io import StringIO
import unittest

import ezdxf
from ezdxf import bbox

from studio_dxf import dxf
from studio_plan import generate


def export_studio(lang="fr", width=7):
    rooms = [
        dict(name="Entrée", count=1, group="circulation", area=3),
        dict(name="Séjour avec coin nuit", count=1, group="living", area=18),
        dict(name="Cuisine ouverte", count=1, group="service", area=5),
        dict(name="Salle d'eau avec WC", count=1, group="service", area=4),
    ]
    envelope = dict(width=width, depth=5, wall=.2, partition=.1, min_door=.8)
    plan = generate(rooms, envelope, lang)
    raw = dxf(plan, "Private project title", lang).decode("utf-8")
    return ezdxf.read(StringIO(raw)), raw


class StudioDXF(unittest.TestCase):
    def test_units_extent_and_readable_text(self):
        doc, raw = export_studio()
        self.assertNotIn("Private project title", raw)
        self.assertEqual(doc.dxfversion, "AC1027")
        self.assertEqual(doc.header["$INSUNITS"], 4)
        self.assertEqual(doc.header["$EXTMIN"], (0, 0, 0))
        self.assertEqual(doc.header["$EXTMAX"], (7000, 5000, 0))
        model = doc.modelspace()
        groups = model.groupby("layer")
        for name in ("MURS", "CLOISONS", "PORTES", "FENETRES", "LIMITES",
                     "SURFACES", "TEXTES", "COTES", "MOBILIER", "SANITAIRES"):
            self.assertIn("SMK-" + name, doc.layers)
            self.assertTrue(groups["SMK-" + name])
        for entities in (groups["SMK-MURS"], model):
            extent = bbox.extents(entities)
            self.assertTrue(extent.extmin.isclose((0, 0, 0), abs_tol=.001))
            self.assertTrue(extent.extmax.isclose((7000, 5000, 0), abs_tol=.001))
        labels = [t.plain_text() for t in model.query("TEXT")]
        for phrase in ("Entrée", "Séjour avec coin nuit", "29,95 m²", "N"):
            self.assertIn(phrase, labels)
        self.assertIn("Esquisse", raw)
        audit = doc.audit()
        self.assertFalse(audit.errors)
        self.assertFalse(audit.fixes)

    def test_polylines_are_closed_and_match_each_measured_area(self):
        measured = self.measured_areas(export_studio()[0])
        self.assertEqual(measured, {"Entrée": 3, "Séjour avec coin nuit": 17.95,
                                    "Cuisine ouverte": 5, "Salle d'eau avec WC": 4})

    def test_changed_envelope_keeps_unrounded_xdata(self):
        doc, _ = export_studio(width=7.25)
        self.assertEqual(doc.header["$EXTMAX"], (7250, 5000, 0))
        self.assertIn(7250, [dim.get_measurement() for dim in doc.modelspace().query("DIMENSION")])
        measured = self.measured_areas(doc)
        self.assertTrue(any(round(value, 2) != value for value in measured.values()))

    def measured_areas(self, doc):
        groups = doc.modelspace().groupby("layer")
        self.assertEqual(len(groups["SMK-SURFACES"]), 4)
        measured = {}
        for contour in groups["SMK-SURFACES"]:
            self.assertEqual(contour.dxftype(), "LWPOLYLINE")
            self.assertTrue(contour.closed)
            points = contour.get_points("xy")
            self.assertNotEqual(points[0], points[-1])
            pairs = zip(points, points[1:] + points[:1])
            area = abs(sum(x * v - y * u for (x, y), (u, v) in pairs)) / 2_000_000
            name, value, unit = contour.get_xdata("SMK")
            self.assertEqual(unit.value, "m²")
            self.assertAlmostEqual(value.value, area, places=6)
            measured[name.value] = area
        return measured

    def test_native_dimensions_and_english_legend(self):
        doc, raw = export_studio("en")
        self.assertIn("Sketch", raw)
        self.assertIn("29.95 m²", raw)
        measurements = []
        for entity in doc.modelspace().groupby("layer")["SMK-COTES"]:
            self.assertEqual(entity.dxftype(), "DIMENSION")
            self.assertEqual(entity.dxf.text, "<>")
            self.assertIn(entity.dxf.geometry, doc.blocks)
            measurements.append(round(entity.get_measurement(), 3))
        for expected in (7000, 5000, 900, 800, 2400):
            self.assertIn(expected, measurements)
