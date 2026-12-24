"""Offline P9 interoperability tests. Requires optional IfcOpenShell for QA."""

import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import ezdxf
import ifcopenshell

from scripts.verify_cad_p9 import generate_pair, read_dxf, verify_pair
from scripts.verify_diversity import CASES, load


class CrossFormat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        _, _, _, text, width, depth = CASES[0]
        options, _ = load(None, "01s", text, width, depth, False)
        cls.plan = options[0]
        cls.original = deepcopy(cls.plan)
        cls.dxf = cls.folder / "draft.dxf"
        cls.ifc = cls.folder / "draft.ifc"
        cls.result = generate_pair(cls.plan, cls.folder / "draft")

    def test_two_serializations_and_different_byte_order_keep_geometry(self):
        self.assertEqual(self.plan, self.original)
        self.assertEqual(self.result["rooms"], len(self.plan["cells"]))
        self.assertGreaterEqual(self.result["min_clear_mm"], 800)
        self.assertIn("Entrée", [o.Name for o in ifcopenshell.open(str(self.ifc)).by_type("IfcSpace")])
        doc = ezdxf.readfile(self.dxf)
        for entity in doc.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]'):
            entity.set_points(list(reversed(entity.get_points())))
        copy = self.folder / "reversed.dxf"
        doc.saveas(copy)
        self.assertEqual(verify_pair(self.plan, copy, self.ifc), self.result)

    def reject_ifc(self, model, reason):
        copy = self.folder / "altered.ifc"
        model.write(str(copy))
        with self.assertRaisesRegex(ValueError, reason):
            verify_pair(self.plan, self.dxf, copy)

    def reject_dxf(self, doc, reason):
        copy = self.folder / "altered.dxf"
        doc.saveas(copy)
        with self.assertRaisesRegex(ValueError, reason):
            verify_pair(self.plan, copy, self.ifc)

    def test_ifc_same_area_shifted_geometry_rejected(self):
        model = ifcopenshell.open(str(self.ifc))
        room = model.by_type("IfcSpace")[0]
        pos = model.createIfcCartesianPoint((1.0, 0.0, 0.0))
        room.ObjectPlacement.RelativePlacement = model.createIfcAxis2Placement3D(pos)
        self.reject_ifc(model, "Geometry mismatch")

    def test_ifc_empty_opening_relation_not_replaced_by_symbol(self):
        model = ifcopenshell.open(str(self.ifc))
        window = model.by_type("IfcWindow")[0]
        void = window.FillsVoids[0].RelatingOpeningElement
        model.remove(void.VoidsElements[0])
        self.reject_ifc(model, "IFC cut vs DXF")

    def test_ifc_wrong_clearance_detected_even_above_800_mm(self):
        model = ifcopenshell.open(str(self.ifc))
        qty = next(o for o in model.by_type("IfcQuantityLength") if o.Name == "ClearWidth")
        qty.LengthValue += 1
        self.reject_ifc(model, "clear width")

    def test_ifc_accents_and_units(self):
        model = ifcopenshell.open(str(self.ifc))
        next(o for o in model.by_type("IfcSpace") if o.Name == "Entrée").Name = "Entree"
        self.reject_ifc(model, "accents")
        next(q for q in model.by_type("IfcSIUnit") if q.UnitType == "LENGTHUNIT").Prefix = None
        self.reject_ifc(model, "unit")

    def test_ifc_window_height_disagrees_with_section(self):
        model = ifcopenshell.open(str(self.ifc))
        model.by_type("IfcWindow")[0].OverallHeight += 10
        self.reject_ifc(model, "Infill height")

    def test_dxf_erased_accent_in_schedule_with_intact_contours(self):
        doc = ezdxf.readfile(self.dxf)
        rows = doc.layouts.get("SMK-A3").query('TEXT[layer=="SMK-TABLEAU"]')
        next(item for item in rows if item.dxf.text == "Entrée").dxf.text = "Entree"
        self.reject_dxf(doc, "accents")

    def test_dxf_pocket_needs_wall_and_matching_arrow(self):
        _, _, _, text, width, depth = CASES[10]
        options, _ = load(None, "11s", text, width, depth, False)
        plan = options[0]
        from architecture_files import dxf

        path = self.folder / "pockets.dxf"
        path.write_bytes(dxf(plan))
        doc = ezdxf.readfile(path)
        read_dxf(doc, plan)
        op = next(o for o in plan["openings"] if o.get("pocket") == "left")
        op["pocket"] = "right"
        with self.assertRaisesRegex(ValueError, "pocket arrow"):
            read_dxf(doc, plan)
        op["pocket"] = "left"
        op["clear"] = width * 1000
        with self.assertRaisesRegex(ValueError, "insufficient return"):
            read_dxf(doc, plan)

    def test_dxf_shifted_opening_symbol_rejected(self):
        doc = ezdxf.readfile(self.dxf)
        for item in doc.modelspace().query('*[layer=="SMK-PORTES"]'):
            item.translate(1, 0, 0)
        self.reject_dxf(doc, "SMK-PORTES")

    def test_dxf_units_and_open_contours(self):
        doc = ezdxf.readfile(self.dxf)
        doc.header["$INSUNITS"] = 6
        self.reject_dxf(doc, "unit")
        doc.header["$INSUNITS"] = 4
        doc.modelspace().query('LWPOLYLINE[layer=="SMK-SURFACES"]')[0].closed = False
        self.reject_dxf(doc, "closed linear contour")


if __name__ == "__main__":
    unittest.main()
