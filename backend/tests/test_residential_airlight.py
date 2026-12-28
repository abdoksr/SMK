"""Climate evidence on synthetic, reproducible SMK drawings."""
from copy import deepcopy
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

import ezdxf
from shapely import Polygon, box

from guide_files import dxf, pdf
from residential_climate import assess, diagnostics
from stepped_levels import propose
from verify_climate18 import compare_floor, inspect_fronts


def _sample(side="right", **extra):
    args = dict(width=8.2, depth=10.1, court_width=3, court_depth=4, bedrooms=3,
                side=side, profile=dict(reception="modern", kitchen="open"))
    args.update(extra)
    result = propose(**args)
    if len(result["variants"]) != 3:
        raise AssertionError(result["issues"])
    return result["variants"][0]["floors"]


class AirAndLight(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stack = _sample()
        with patch("residential_climate.add_court_window"):
            cls.old = _sample()

    def test_before_after_cuts_only_preserve_other_openings(self):
        self.assertGreaterEqual(sum(compare_floor(a, b) for a,b in zip(self.old,self.stack)), 2)
        a, b = (diagnostics(stack)["summary"] for stack in (self.old, self.stack))
        self.assertGreater(b["dual_door"], a["dual_door"])
        self.assertGreater(b["landing_visible"], a["landing_visible"])
        self.assertEqual((b["direct_window"], b["dual_direct"]), (a["direct_window"], a["dual_direct"]))

    def test_portal_evidence_tracks_only_drawn_openings(self):
        snapshot = deepcopy(self.stack)
        d = assess(self.stack, phrase="Façade sur rue nord", rules=[])["diagnostics"]
        self.assertEqual(self.stack,snapshot)
        self.assertEqual(d,diagnostics(self.stack, "north"))
        self.assertEqual(d["summary"]["landing_bays"], len(d["landings"]))
        self.assertTrue(all(b["mask"] is None for r in d["rooms"] for b in r["bays"]))
        self.assertTrue(any(b["orientation"] == "south" for r in d["rooms"] for b in r["bays"]))
        self.assertTrue(all(b["orientation"] is None for r in diagnostics(self.stack)["rooms"] for b in r["bays"]))

    def test_no_crossflow_through_fixed_glazing_or_private_units(self):
        ref = diagnostics(self.stack)["summary"]
        self.assertGreater(ref["dual_total"], 0)
        stack = deepcopy(self.stack)
        for p in stack:
            for o in p["openings"]:
                if o["kind"] == "window":
                    o["operable"] = False
        fixed = diagnostics(stack)["summary"]
        self.assertEqual(fixed["dual_total"],0)
        self.assertEqual(fixed["visible"],ref["visible"])
        stack = deepcopy(self.stack)
        for p in stack:
            for o in p["openings"]:
                if o["kind"] == "door":
                    o["unit_access"] = True
        self.assertEqual(diagnostics(stack)["summary"]["dual_door"],0)

    def test_paths_do_not_borrow_bedrooms_or_bathrooms(self):
        d = diagnostics(self.old)
        self.assertTrue(any(r["path"] is None and r["role"]=="bedroom" for r in d["rooms"]))
        for stack in (self.old,self.stack):
            for row in diagnostics(stack)["rooms"]:
                if row["path"]:
                    p = next(p for p in stack if p["label"] == row["level"])
                    cells = row["path"]["cells"]
                    for i,j in zip(cells,cells[1:]):
                        role = next(c["role"] for c in p["cells"] if c["number"]==j)
                        self.assertNotIn(role,("bedroom","wc","stairs","garage"))
                        self.assertTrue(any(o["kind"] in ("door","open") and {i,j}=={o["a"],o["b"]}
                                            for o in p["openings"]))

    def test_mirror_and_street_orientation_do_not_change_totals(self):
        mirrored = _sample(side="left")
        self.assertEqual(diagnostics(self.stack,"west")["summary"],diagnostics(mirrored,"east")["summary"])

    def test_patio_self_shading_matches_independent_normal_section(self):
        patio = _sample(side="center",width=12.3,depth=13.8,court_width=3.2,court_depth=3.1,
                        storeys=4,heights=(3.05,3,2.8,3),bedrooms=5,
                        profile=dict(reception="moroccan",kitchen="closed"))
        d = diagnostics(patio)
        checked = 0
        for room in d["rooms"]:
            for b in room["bays"]:
                if b["side"] != "court":
                    self.assertIsNone(b["mask"])
                    continue
                x,y,r,t = b["box"]
                span = 3200 if r-x < t-y else 3100
                height = 11850-room["elevation_mm"]-2100
                self.assertEqual(b["mask"]["reach_mm"],max(0,round(1300*span/height-200)))
                checked += 1
        self.assertGreater(checked,4)
        self.assertEqual(checked,d["summary"]["masked"])

    def test_real_dxf_court_opening_and_pdf(self):
        p = self.stack[1]
        b = next(o for o in p["openings"] if o.get("court_landing_bay"))
        self.assertTrue(pdf(p).startswith(b"%PDF"))
        doc = ezdxf.read(StringIO(dxf(p).decode("utf-8")))
        self.assertFalse(doc.audit().errors)
        self.assertEqual(doc.header["$INSUNITS"],4)
        x,y,r,t = b["box"]
        self.assertTrue(any({tuple(e.dxf.start)[:2],tuple(e.dxf.end)[:2]} ==
                            {(x,(y+t)/2),(r,(y+t)/2)} for e in doc.modelspace().query('LINE[layer=="SMK-FENETRES"]')))
        self.assertFalse(any(Polygon(w).intersection(box(*b["box"])).area for w in p["geometry"]["walls"]))

    def test_misassigned_window_does_not_count(self):
        stack = deepcopy(self.stack)
        p = stack[1]
        bay = next(o for o in p["openings"] if o.get("court_landing_bay"))
        bay["a"] = next(c["number"] for c in p["cells"] if c["role"]=="stairs")
        self.assertLess(diagnostics(stack)["summary"]["dual_door"], diagnostics(self.stack)["summary"]["dual_door"])

    def test_secondary_street_must_be_declared_and_reveal_must_be_clear(self):
        stack = deepcopy(self.stack)
        floor = stack[1]
        total = sum(inspect_fronts(p,None)["visible"] for p in stack)
        self.assertEqual(total,diagnostics(stack)["summary"]["visible"])
        floor["openings"].append(dict(kind="window", a=3, b=0, box=[0,500,200,1400],
                                      side_street=True, clear=900))
        with self.assertRaisesRegex(AssertionError, "undeclared neighbour"):
            inspect_fronts(floor,None)
        self.assertGreater(inspect_fronts(floor,"left")["exterior_windows"],0)
