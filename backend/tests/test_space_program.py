"""Geometric invariants, private versioned studies and vector exports."""
import asyncio
from itertools import combinations, product
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

import concept_files
with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import space_program as design


def room(name="Pièce", area="12.25", count=1, group="other"):
    return dict(name=name, count=count, area=area, group=group)


def study(**options):
    values = dict(text="Consigne privée", width="9.50", rooms=[
        room("Patio", "7.25", 1, "outdoor"), room("Chambre", "11.40", 2, "private"),
        room("Séjour", "24.50", 1, "living"), room("Cuisine", "8.75", 1, "service"),
    ])
    return {**values, **options}


def diagram(**options):
    return design.diagram(design.Study.model_validate(study(**options)))


class Geometry(unittest.TestCase):
    def check_geometry(self, plan):
        cells = plan["cells"]
        width, depth = plan["width"], plan["depth"]
        self.assertAlmostEqual(width * depth, plan["area"], delta=1e-5)
        self.assertAlmostEqual(sum(c["area"] for c in cells), plan["area"], places=7)
        self.assertEqual([c["number"] for c in cells], list(range(1, len(cells) + 1)))
        for c in cells:
            self.assertGreaterEqual(min(c["x"], c["y"]), 0)
            self.assertGreater(min(c["w"], c["h"]), 0)
            self.assertLessEqual(c["x"] + c["w"], width + 1e-7)
            self.assertLessEqual(c["y"] + c["h"], depth + 1e-7)
            self.assertAlmostEqual(c["w"] * c["h"], c["area"], delta=1e-5)
        for a, b in combinations(cells, 2):
            self.assertTrue(a["x"] + a["w"] <= b["x"] + 1e-7 or b["x"] + b["w"] <= a["x"] + 1e-7 or
                            a["y"] + a["h"] <= b["y"] + 1e-7 or b["y"] + b["h"] <= a["y"] + 1e-7,
                            msg=f"Overlapping cells {a} and {b}")

    def test_total_includes_outdoor_and_grouping_is_optional(self):
        for layout, grouped in product(("horizontal", "vertical"), (False, True)):
            with self.subTest(layout=layout, grouped=grouped):
                plan = diagram(layout=layout, grouped=grouped)
                self.check_geometry(plan)
                self.assertEqual(plan["area"], 63.30)
                self.assertEqual(plan["outdoor"], 7.25)
                self.assertEqual(plan["width"], 9.5)
                names = [c["name"] for c in plan["cells"]]
                self.assertEqual(names, ["Séjour", "Cuisine", "Chambre 1", "Chambre 2", "Patio"] if grouped
                                 else ["Patio", "Chambre 1", "Chambre 2", "Séjour", "Cuisine"])
                self.assertEqual(diagram(layout=layout, grouped=grouped), plan)

    def test_seeded_programs_and_maximum_number_of_cells(self):
        rng = random.Random(26)
        for size, orientation in product((1, 3, 10, 15, 30), ("horizontal", "vertical")):
            rows = [room(str(n), rng.randint(200, 6000) / 100, 1, rng.choice(design.GROUPS)) for n in range(size)]
            for width in ("3.25", "10", "23.35"):
                plan = diagram(rooms=rows, width=width, layout=orientation)
                self.check_geometry(plan)
                self.assertEqual(len(plan["cells"]), size)

    def test_model_space_millimetres_and_shared_edges(self):
        plan = diagram(width=8, rooms=[room("Bureau", 16, 2)])
        self.assertEqual(plan["depth"], 4)
        edges = set(concept_files.lines(plan["cells"]))
        self.assertEqual(edges, {(0, 0, 8000, 0), (0, 4000, 8000, 4000),
                                 (0, 0, 0, 4000), (4000, 0, 4000, 4000), (8000, 0, 8000, 4000)})
        data = concept_files.dxf(plan, "Projet", "fr").decode("ascii")
        self.assertEqual(data.splitlines().count("LINE"), len(edges))
        self.assertIn("AC1009", data)
        self.assertIn("1 UNIT = 1 mm", data)
        self.assertIn("NON EXECUTOIRE", data)
        self.assertIn("SMK-ZONES", data)
        self.assertIn("SMK-NOMS", data)
        self.assertTrue(data.endswith("EOF\r\n"))

    def test_dxf_label_and_number_fallback(self):
        plan = diagram(rooms=[room("Café %%%% <test>"), room("مكتب")])
        raw = concept_files.dxf(plan, "secret", "en").decode("ascii")
        self.assertIn("01 Cafe", raw)
        self.assertIn("02", raw)
        self.assertNotIn("%%%%", raw)
        self.assertNotIn("secret", raw)
        self.assertIn("NOT FOR CONSTRUCTION", raw)

    def test_two_sheet_pdf_contains_full_schedule_and_review_warning(self):
        plan = diagram(rooms=[room("Bureau", 10, 30)])
        for lang, warning in (("fr", "VÉRIFIER PAR KHAOULA"), ("en", "KHAOULA'S REVIEW")):
            raw = concept_files.pdf(plan, "Atelier fictif", lang)
            self.assertTrue(raw.startswith(b"%PDF-"))
            self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", raw)), 2)
            if shutil.which("pdftotext"):
                body = subprocess.check_output(["pdftotext", "-layout", "-", "-"], input=raw).decode()
                self.assertEqual(body.count(warning), 2)
                self.assertIn("Bureau 30", body)
                self.assertIn("300.00", body)
                self.assertIn("Atelier fictif", body)


class Studies(unittest.TestCase):
    def setUp(self):
        self.db = AsyncMongoMockClient().studio
        self.user = dict(id="studio", email="owner@example.org", role="direction")
        for context in (patch.object(design.org, "db", self.db),
                        patch.dict(os.environ, FOUNDER_EMAIL=self.user["email"])):
            context.start()
            self.addCleanup(context.stop)
        app = FastAPI()
        app.include_router(design.router)
        app.dependency_overrides[design.org.get_current_user] = lambda: self.user
        self.c = TestClient(app, base_url="http://testserver/api/org/projects/")
        self.addCleanup(self.c.close)
        projects = [dict(id=pid, name="Étude fictive", owner_id=owner, status="en_cours", surface="original")
                    for pid, owner in (("p", "studio"), ("second", "studio"), ("private", "another"))]
        asyncio.run(self.db.projects.insert_many(projects))

    def test_preview_and_export_never_save_or_change_project(self):
        result = self.c.post("p/design/analyse", json={"text": "Salon 20 m²"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(result.json()["rooms"]), 1)
        self.assertEqual(self.c.post("p/design/preview", json=study()).json(), diagram())
        for fmt, signature in (("pdf", b"%PDF-"), ("dxf", b"  0\r\nSECTION")):
            res = self.c.post("p/design/export/" + fmt, json=study())
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.content.startswith(signature))
            self.assertEqual(res.headers["content-type"], "application/" + fmt)
            self.assertIn("no-store", res.headers["cache-control"])
            self.assertIn("attachment", res.headers["content-disposition"])
            self.assertNotIn("Consigne privée".encode(), res.content)
        self.assertEqual(self.c.get("p/design/history").json(), {"items": []})
        self.assertEqual(asyncio.run(self.db.projects.find_one({"id": "p"}))["surface"], "original")

    def test_save_retry_and_history_scoped_by_project(self):
        first = self.c.post("p/design/save", json=study()).json()["id"]
        self.assertEqual(self.c.post("p/design/save", json=study()).json()["id"], first)
        item = self.c.get("p/design/history/" + first).json()
        self.assertEqual(item["plan"], diagram())
        self.assertEqual(item["study"]["text"], "Consigne privée")
        self.assertEqual(set(item), {"study", "plan"})
        self.assertEqual(self.c.get("second/design/history/" + first).status_code, 404)
        self.assertNotEqual(self.c.post("second/design/save", json=study()).json()["id"], first)
        second = self.c.post("p/design/save", json=study(layout="vertical")).json()["id"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.c.get("p/design/history/" + first).json(), item)
        rows = self.c.get("p/design/history").json()["items"]
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["id"] for row in rows}, {first, second})
        self.assertEqual(set(rows[0]), {"id", "created", "area", "layout", "count"})

    def test_studio_preview_requires_confirmation_before_save_and_export(self):
        source = Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")
        result = self.c.post("p/design/analyse", json={"text": source}).json()
        self.assertTrue(result["studio"])
        study = dict(text=source, rooms=result["rooms"], width=result["envelope"]["width"], studio=True)
        plan = self.c.post("p/design/preview", json=study).json()
        self.assertEqual((plan["width"], plan["depth"], plan["area"]), (7, 5, 29.95))
        self.assertEqual([c["area"] for c in plan["cells"]], [3, 17.95, 5, 4])
        for route in ("export/pdf", "export/dxf", "save"):
            for extra in ({}, {"accepted_area": 30}):
                self.assertEqual(self.c.post("p/design/"+route, json={**study, **extra}).status_code, 422)
        self.assertEqual(self.c.get("p/design/history").json(), {"items": []})
        ok = dict(study, accepted_area=29.95)
        pdf = self.c.post("p/design/export/pdf", json=ok)
        dxf = self.c.post("p/design/export/dxf", json=ok)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        self.assertIn("Séjour avec coin nuit", dxf.content.decode())
        self.assertEqual(pdf.headers["Cache-Control"], "private, no-store")
        if shutil.which("pdftotext"):
            text = subprocess.check_output(["pdftotext", "-", "-"], input=pdf.content).decode()
            for token in ("29,95", "1/25", "17,95", "7 000", "5 000", "SMK"):
                self.assertIn(token, text)
        self.assertEqual(self.c.get("p/design/history").json(), {"items": []})
        saved = self.c.post("p/design/save", json=ok).json()
        self.assertEqual(self.c.post("p/design/save", json=ok).json(), saved)
        stored = self.c.get("p/design/history/"+saved["id"]).json()
        self.assertEqual(stored["plan"], plan)
        self.assertNotIn("accepted_area", stored["study"])
        self.assertEqual(self.c.post("p/design/export/pdf", json=stored["study"]).status_code, 422)

    def test_studio_validates_overrides_and_still_allows_explicit_zoning(self):
        source = Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")
        result = self.c.post("p/design/analyse", json={"text": source}).json()
        doc = dict(text=source, rooms=result["rooms"], width=7)
        self.assertEqual(self.c.post("p/design/preview", json=doc).json()["kind"], "studio")
        zoning = self.c.post("p/design/preview", json=dict(doc, studio=False)).json()
        self.assertEqual(zoning["depth"], round(30/7, 8))
        for patch in ({"width": 10}, {"rooms": doc["rooms"][:3]}, {"text": source.replace("au nord", "au sud")},
                      {"text": source.replace("80 cm", "250 cm")}, {"text": source.replace("20 cm", "20 m")}):
            response = self.c.post("p/design/preview", json={**doc, **patch, "studio": True})
            self.assertEqual(response.status_code, 422)
        self.user["role"] = "viewer"
        self.assertEqual(self.c.post("p/design/preview", json=doc).status_code, 403)

    def test_architecture_consent_cannot_be_replayed_after_an_edit(self):
        text = Path(__file__).with_name("studio.txt").read_text(encoding="utf-8")
        parsed = self.c.post("p/design/analyse", json={"text": text}).json()
        body = dict(engine="2.8", rooms=parsed["rooms"], text=text, **parsed["envelope"])
        report = self.c.post("p/design/feasibility", json=body).json()
        self.assertTrue(report["feasible"])
        accepted = dict(body, token=report["token"], variant=report["variants"][0]["id"], confirmed=True)
        for route in ("preview", "save", "export/dxf", "export/pdf", "export/png"):
            self.assertEqual(self.c.post("p/design/"+route, json=body).status_code, 422)
            self.assertEqual(self.c.post("p/design/"+route, json=dict(accepted, depth=4)).status_code, 409)
        for change in ({"variant": "0"*16}, {"token": "0"*64}):
            self.assertEqual(self.c.post("p/design/preview", json=dict(accepted, **change)).status_code, 409)
        self.assertEqual(self.c.post("p/design/preview", json=dict(accepted, geometry={})).status_code, 422)
        self.assertEqual(self.c.get("p/design/history").json()["items"], [])
        self.assertEqual(self.c.post("p/design/export/png", json=accepted).headers["content-type"], "image/png")
        one = self.c.post("p/design/save", json=accepted).json()["id"]
        self.assertEqual(self.c.post("p/design/save", json=accepted).json()["id"], one)
        saved = self.c.get("p/design/history/"+one).json()
        self.assertEqual(saved["plan"]["kind"], "architecture")
        self.assertFalse({"token", "confirmed"}.intersection(saved["study"]))
        self.assertEqual(self.c.get("second/design/history/"+one).status_code, 404)
        self.assertEqual(self.c.post("private/design/feasibility", json=body).status_code, 404)

    def test_deep_landing_is_solved_without_living_consent(self):
        from test_apartment_search import TWO
        text = TWO.format(width=6.8, depth=9.65)
        parsed = self.c.post("p/design/analyse", json={"text": text}).json()
        body = dict(engine="2.8", text=text, rooms=parsed["rooms"], **parsed["envelope"])
        engine = design.architecture_engine
        with patch.object(engine, "layouts", wraps=engine.layouts) as search:
            report = self.c.post("p/design/feasibility", json=body).json()
        self.assertTrue(search.called)
        self.assertTrue(all(not c.kwargs["allow_living"] for c in search.call_args_list))
        self.assertTrue(report["feasible"])
        self.assertEqual(len(report["variants"]), 3)
        self.assertFalse(report.get("living_consent"))
        self.assertFalse(report.get("via_living"))

    def test_living_opt_in_is_separate_scoped_and_never_automatic(self):
        from test_apartment_search import TWO
        text = TWO.format(width=6.65, depth=9.85)
        parsed = self.c.post("p/design/analyse", json={"text": text}).json()
        body = dict(engine="2.8", text=text, rooms=parsed["rooms"], **parsed["envelope"])
        with patch.object(design.architecture_engine, "apartment",
                          side_effect=AssertionError("No indirect sketch before agreement")):
            refusal = self.c.post("p/design/feasibility", json=body).json()
        self.assertFalse(refusal["feasible"])
        self.assertFalse(refusal["variants"])
        self.assertIsNone(refusal["token"])
        self.assertEqual(refusal["issues"][0]["id"], "LIVING_CONSENT")
        challenge = refusal["living_consent"]
        self.assertRegex(challenge, "^[a-f0-9]{64}$")
        fields = ["width", "depth", "min_door", "partition", "wall"]
        mutations = [{key: value} for key, value in zip(fields, [7, 9, .85, .12, .25], strict=True)]
        for changes in [*mutations, {"balanced": True}, {"text": text+"\n- Séjour au sud."}, {"lang": "en"},
                        {"rooms": list(reversed(body["rooms"]))}]:
            changed = dict(body, living_consent=challenge, **changes)
            self.assertEqual(self.c.post("p/design/feasibility", json=changed).status_code, 409)
        echoed = dict(body, living_consent=challenge)
        self.assertEqual(self.c.post("second/design/feasibility", json=echoed).status_code, 409)
        self.assertEqual(self.c.post("private/design/feasibility", json=echoed).status_code, 404)
        # Permission to explore does not grant permission to draw or persist.
        for endpoint in ("preview", "save", "export/pdf", "export/dxf", "export/ifc"):
            self.assertEqual(self.c.post("p/design/"+endpoint, json=echoed).status_code, 422)
        self.assertFalse(self.c.get("p/design/history").json()["items"])

    def test_area_proposal_is_read_only_and_unambiguous(self):
        edit = dict(rooms=[room("Séjour")], text="Passe le séjour à 20,5 m²")
        self.assertEqual(self.c.post("p/design/edit", json=edit).json(), dict(index=0, name="Séjour", area=20.5))
        self.assertEqual(self.c.post("private/design/edit", json=edit).status_code, 404)
        for changes in ({"rooms": edit["rooms"]*2}, {"text": "Verrouille le séjour"}, {"text": "Modifie tout"}):
            self.assertEqual(self.c.post("p/design/edit", json=dict(edit, **changes)).status_code, 422)
        self.assertEqual(self.c.get("p/design/history").json()["items"], [])

    def test_numeric_spellings_do_not_duplicate_the_study(self):
        keys = set()
        for width, area in [(10, 25), (10.0, "25.0"), ("10.00", "25.00")]:
            response = self.c.post("p/design/save", json=study(width=width, rooms=[room(area=area)]))
            self.assertEqual(response.status_code, 200)
            keys.add(response.json()["id"])
        self.assertEqual(len(keys), 1)
        self.assertEqual(len(self.c.get("p/design/history").json()["items"]), 1)

    def test_archive_protects_history(self):
        first = self.c.post("p/design/save", json=study()).json()["id"]
        asyncio.run(self.db.projects.update_one({"id": "p"}, {"$set": {"status": "archive"}}))
        self.assertEqual(self.c.post("p/design/save", json=study(width=14)).status_code, 409)
        self.assertEqual(self.c.get("p/design/history/" + first).json()["plan"], diagram())
        self.assertEqual(len(self.c.get("p/design/history").json()["items"]), 1)

    def test_isolation_all_operations(self):
        for pid, role, expected in (("private", "direction", 404), ("p", "viewer", 403), ("p", "collaborator", 403)):
            self.user["role"] = role
            base = pid + "/design/"
            for route in ("history", "history/unknown"):
                self.assertEqual(self.c.get(base + route).status_code, expected)
            for route in ("analyse", "preview", "save", "export/pdf", "export/dxf"):
                body = {"text": "Salon 20 m²"} if route == "analyse" else study()
                self.assertEqual(self.c.post(base + route, json=body).status_code, expected)
        self.assertEqual(asyncio.run(self.db.design_studies.count_documents({})), 0)

    def test_invalid_dimensions_names_counts_and_exports(self):
        cases = [study(width=w) for w in [0, -1, "0.001", "NaN", "Infinity", "1000.01", True]]
        cases += [study(rooms=[room(area=a)]) for a in [0, "0.001", -1, "Infinity", "10000.01", None]]
        cases += [study(rooms=[room(count=n)]) for n in [0, 31, False, "1", 1.2]]
        cases += [study(rooms=[room(name=n)]) for n in ["  ", "a\n0\nLINE", "x" * 65]]
        cases += [study(rooms=[]), study(rooms=[room(count=30), room()]), study(layout="other"),
                  study(width=1000, rooms=[room(area="0.01")]), study(extra=1), study(grouped="true"),
                  study(rooms=[room(group="invalid")]), study(width="0.01", rooms=[room(area=10000)])]
        for body in cases:
            with self.subTest(body=body):
                self.assertEqual(self.c.post("p/design/save", json=body).status_code, 422)
        self.assertEqual(self.c.post("p/design/export/pln", json=study()).status_code, 422)
        self.assertEqual(self.c.post("p/design/analyse", json={"text": " "}).status_code, 422)
        self.assertEqual(asyncio.run(self.db.design_studies.count_documents({})), 0)
