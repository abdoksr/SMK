"""Synthetic roundtrips through the real package writer. No native CAD needed."""
from copy import deepcopy
from io import BytesIO, StringIO
from unittest import TestCase
from zipfile import ZipFile, ZIP_DEFLATED

import ezdxf

import building_exchange
import building_ifc
from building_readback import signature, compare
from stepped_levels import propose
from verify_exchange21 import exercise, validate_ifc


def _project(side="right", kind="l", balanced=False):
    result = propose(stair_kind=kind, width=8, depth=10, court_width=3, court_depth=4,
                     side=side, balanced=balanced, heights=(3,3,3),
                     profile=dict(reception="modern", kitchen="open", privacy=False))
    return result["variants"][0]["floors"]


def _zip(items):
    raw = BytesIO()
    with ZipFile(raw, "w", compression=ZIP_DEFLATED) as out:
        for path, data in items:
            out.writestr(path, data)
    return raw.getvalue()


def _write(doc):
    out = StringIO()
    doc.write(out)
    return out.getvalue().encode()


class BuildingExchange(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stack = _project()
        with ZipFile(BytesIO(building_exchange.package(cls.stack, "fr"))) as archive:
            cls.levels = [(n, archive.read(n)) for n in archive.namelist()
                          if n.endswith(".dxf") and n != "Coupe.dxf"]
            cls.ifc = archive.read("Maquette.ifc")
        cls.example = cls.levels[1][1]

    def test_balanced_mirror_and_readback(self):
        result = exercise(_project("left", balanced=True))
        self.assertEqual(result["pdf_pages"], 5)
        self.assertEqual(result["returned_dxf"], 4)
        self.assertEqual(result["rejected_offsets"], 15)
        self.assertEqual(result["ifc"]["stairs"], 3)
        self.assertEqual(result["ifc"]["voids"], 3)

    def test_original_half_turn_retained(self):
        result = exercise(_project("left", kind="u"), "en")
        self.assertEqual(result["pdf_pages"], 4)
        self.assertEqual(result["returned_dxf"], 4)

    def test_consistent_ifc_rejects_displaced_tread_or_missing_opening(self):
        counts = validate_ifc(self.stack, self.ifc)
        self.assertEqual(counts["treads_including_landings"], 51)
        source = deepcopy(self.stack)
        step = source[0]["level"]["stairs"]["steps"][0]
        step["polygon"][0] = (123, 456)
        with self.assertRaisesRegex(ValueError, "tread outline"):
            validate_ifc(source, self.ifc)
        source = deepcopy(self.stack)
        source[1]["level"]["stairs"]["opening_polygon"] = []
        with self.assertRaisesRegex(ValueError, "Opening differs"):
            building_ifc.export(source)

    def test_3d_solids_have_no_overlap_in_guided_stack(self):
        from itertools import combinations
        parts = []
        for _, _, _, _, hosts, stair in building_ifc._parts(self.stack, True, 180):
            for host in hosts:
                parts.extend(host.parts())
                parts.extend(cut.panel() for cut in host.cuts if cut.kind in ("door", "window"))
            if stair:
                parts.append(stair["landing"])
                for flight in stair["flights"]:
                    parts.extend(flight)
        for a, b in combinations(parts, 2):
            overlap = min(a.z + a.height, b.z + b.height) - max(a.z, b.z)
            if overlap > .01 and a.shape.intersects(b.shape):
                self.assertLess(a.shape.intersection(b.shape).area, .01)

    def test_compressed_members_and_names_are_bounded(self):
        name, data = self.levels[0]
        for raw in (b"no ZIP", _zip([("../"+name, data)]), _zip([("other.txt", data)]),
                    _zip([(name, data), ("dup/"+name, data)]), _zip([(name, b"a"*2_000_001)])):
            result = building_exchange.check(self.stack, "fr", raw)
            self.assertFalse(result["ok"])
            self.assertTrue(result["issues"])
            self.assertEqual(result["levels"], [])

    def test_only_relevant_levels_flagged(self):
        name, data = self.levels[0]
        doc = ezdxf.read(StringIO(data.decode()))
        doc.modelspace().query('LINE[layer=="SMK-MARCHES"]').first.translate(20, 0, 0)
        items = [(name, _write(doc)), *self.levels[1:-1]]
        result = building_exchange.check(self.stack, "fr", _zip(items))
        self.assertFalse(result["ok"])
        self.assertEqual([r["ok"] for r in result["levels"]], [False, True, True, False])
        self.assertIn("SMK-MARCHES", result["levels"][0]["issues"][0])
        self.assertIn("absent", result["levels"][3]["issues"][0])

    def test_return_uses_reference_origin_units_and_text(self):
        expected = signature(self.example)
        for key, value in (("$INSUNITS", 6), ("$INSBASE", (0, 30, 0))):
            doc = ezdxf.read(StringIO(self.example.decode()))
            doc.header[key] = value
            self.assertTrue(compare(expected, _write(doc), False))
        doc = ezdxf.read(StringIO(self.example.decode()))
        label = doc.modelspace().query('TEXT[layer=="SMK-NUMEROS-ESCALIER"]').first
        label.dxf.text = "00"
        self.assertIn("Changed layer SMK-NUMEROS-ESCALIER", compare(expected, _write(doc), False))

    def test_collinear_subdivision_permitted_but_not_duplicate_ink(self):
        expected = signature(self.example)
        doc = ezdxf.read(StringIO(self.example.decode()))
        model = doc.modelspace()
        item = model.query('LINE[layer=="SMK-MARCHES"]').first
        start, end = item.dxf.start, item.dxf.end
        middle = start.lerp(end, .5)
        item.dxf.end = middle
        model.add_line(middle, end, dxfattribs={"layer":"SMK-MARCHES"})
        self.assertEqual(compare(expected, _write(doc), False), [])
        model.add_line(middle, end, dxfattribs={"layer":"SMK-MARCHES"})
        self.assertIn("Changed layer SMK-MARCHES", compare(expected, _write(doc), False))
