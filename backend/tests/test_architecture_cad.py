"""Inspect the file an architect receives, including its paper space."""
from io import StringIO
import json
from pathlib import Path
import unittest

import ezdxf
from ezdxf.lldxf.const import VSF_LOCK_ZOOM
from shapely import Polygon

from architecture_brief import interpret
from architecture_cad import checked_bytes
from architecture_engine import evaluate
from architecture_files import dxf


def _study(name, lang):
    text = Path(__file__).with_name(name+".txt").read_text(encoding="utf-8")
    parsed = interpret(text)
    _, plans = evaluate(text, parsed["rooms"], parsed["envelope"])
    plan = json.loads(json.dumps(plans[0]))  # as stored, with arrays instead of tuples
    plan["revision"] = {"number": 3}
    return plan, dxf(plan, lang).decode("utf-8")


def _vertices(entity):
    if entity.dxftype() == "LINE":
        return [tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2]]
    points = entity.get_points("xy")
    return points + points[:1] if entity.closed else points


class ArchitectureCad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.studio = _study("studio", "fr")
        cls.apartment = _study("appartement_b", "en")

    def test_a3_presentation(self):
        for (plan, content), scale, fr in ((self.studio, 25, True), (self.apartment, 50, False)):
            doc = ezdxf.read(StringIO(content))
            sheet = doc.layouts.get("SMK-A3")
            self.assertEqual((sheet.dxf.paper_width, sheet.dxf.paper_height), (420, 297))
            view, = [v for v in sheet.query("VIEWPORT") if v.dxf.id != 1]
            self.assertTrue(view.dxf.flags & VSF_LOCK_ZOOM)
            self.assertAlmostEqual(view.get_scale(), 1/scale)
            self.assertTrue(view.is_frozen("SMK-NORD"))
            refs = {e.dxf.name: e for e in sheet.query("INSERT")}
            self.assertIn("SMK-NORD", refs)
            self.assertTrue(doc.modelspace().query('INSERT[name=="SMK-NORD"]'))
            title = refs["SMK-CARTOUCHE"]
            self.assertEqual(title.get_attrib_text("ECHELLE"), f"1/{scale}")
            self.assertEqual(title.get_attrib_text("INDICE"), "R03")
            labels = [e.dxf.text for e in sheet.query('TEXT[layer=="SMK-TABLEAU"]')]
            self.assertIn("Demandé" if fr else "Target", labels)
            self.assertIn("Obtenu" if fr else "Drawn", labels)
            self.assertIn("Total utile" if fr else "Net total", labels)
            for cell in plan["cells"]:
                self.assertIn(cell["name"], labels)
            for value in (plan["area"], plan["requested_area"]):
                number = f"{value:.2f}"
                self.assertIn(number.replace(".", ",") if fr else number, labels)

    def test_wall_hatches_are_cut_at_openings(self):
        for plan, content in (self.studio, self.apartment):
            model = ezdxf.read(StringIO(content)).modelspace()
            hatches = model.query('HATCH[layer=="SMK-HACHURES"]')
            regions = plan["geometry"]["walls"] + plan["geometry"]["partitions"]
            self.assertEqual(len(hatches), len(regions))
            for entity, points in zip(hatches, regions):
                loop, = entity.paths
                self.assertTrue(loop.is_closed)
                self.assertTrue(Polygon([v[:2] for v in loop.vertices]).equals(Polygon(points)))
            axes = model.query('LINE[layer=="SMK-AXES"]')
            inset = plan["envelope"]["wall"]*500
            self.assertIn([(inset, 0), (inset, plan["depth"]*1000)], map(_vertices, axes))
            self.assertIn([(0, inset), (plan["width"]*1000, inset)], map(_vertices, axes))

    def test_editable_blocks_preserve_world_coordinates(self):
        for plan, content in (self.studio, self.apartment):
            by_layer = ezdxf.read(StringIO(content)).modelspace().groupby("layer")
            for key, layer in (("fixtures", "SMK-MOBILIER"), ("sanitary", "SMK-SANITAIRES")):
                entities = by_layer[layer]
                self.assertTrue(any(e.dxftype() == "INSERT" for e in entities))
                strokes = []
                for e in entities:
                    items = e.virtual_entities() if e.dxftype() == "INSERT" else [e]
                    strokes.extend(_vertices(item) for item in items)
                expected = [list(map(tuple, path)) for path in plan["geometry"][key]]
                self.assertCountEqual(strokes, expected)

    def test_missing_contour_blocks_export_despite_clean_structural_audit(self):
        plan, content = self.studio
        doc = ezdxf.read(StringIO(content))
        model = doc.modelspace()
        model.delete_entity(model.groupby("layer")["SMK-SURFACES"][0])
        self.assertFalse(doc.audit().errors)
        with self.assertRaisesRegex(ValueError, "DXF validation"):
            checked_bytes(doc, plan)
