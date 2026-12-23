import base64
import io
import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient
from PIL import Image

with patch.dict(os.environ, MONGO_URL="mongodb://localhost", DB_NAME="test_fin", JWT_SECRET_ORG="test"):
    import org_routes as org
    from site_photos import annotated


def picture(target="finish"):
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), "#FFFFFF").save(buf, "JPEG", exif=b"Exif\0\0sensitive")
    return {"image": base64.b64encode(buf.getvalue()).decode(), "caption": "Mur & baie <A>",
            "target": target, "marks": [dict(x=.15, y=.2, x2=.85, y2=.8, kind="box")]}


class Evidence(unittest.TestCase):
    def setUp(self):
        self.user = {"id": "reviewer", "email": "test@example.org", "name": "Test"}
        for ctx in (patch.object(org, "db", AsyncMongoMockClient().org),
                    patch.dict(os.environ, SMK_KHAOULA_USER_ID="reviewer", FOUNDER_EMAIL=self.user["email"],
                               FOUNDER_PASSWORD="test-only", ADMIN_EMAIL="")):
            ctx.start()
            self.addCleanup(ctx.stop)
        app = FastAPI()
        app.include_router(org.org_router)
        app.dependency_overrides[org.get_current_user] = lambda: self.user
        self.c = TestClient(app, base_url="http://testserver/api/org/")
        self.addCleanup(self.c.close)
        self.pid = self.c.post("projects", json={"name": "Test"}).json()["id"]
        self.path = self.visit("2026-01-01")
        self.items = self.c.get("site-templates").json()["items"]

    def visit(self, day):
        r = self.c.post("meetings", json={"title": "PV", "project_id": self.pid, "date": day, "type": "visite_chantier"})
        return "meetings/" + r.json()["id"] + "/site"

    def form(self, path=None):
        r = self.c.get(path or self.path).json()
        return dict(revision=r["revision"], participants="Entreprise", phase="Lot",
                    follow=r["follow"], checks={k: {"result": "ok", "note": "Zone A"} for k in r["checks"]})

    def approve(self, item):
        return self.c.post("site-templates/" + item["code"] + "/approve",
                           json={"confirmed": True, "version": item["version"]})

    def test_full_catalog_approval_gate_and_locked_snapshot(self):
        self.assertEqual(len(self.items), 11)
        body = self.form()
        body["templates"] = {t["code"]: t["version"] for t in self.items}
        for item in self.items:
            self.assertNotIn("approved_at", item)
            for _, key, fr, en in item["points"]:
                self.assertTrue(fr and en)
                body["checks"][key] = {"result": "ok"}
        self.assertEqual(len(body["checks"]), 67)
        self.assertEqual(self.c.put(self.path, json=body).status_code, 200)
        self.assertEqual(self.c.get(self.path + "/pdf").status_code, 200)
        body.update(revision=1, finalize=True)
        self.assertEqual(self.c.put(self.path, json=body).status_code, 403)
        for t in self.items[:-1]:
            self.assertEqual(self.approve(t).status_code, 200)
        self.assertEqual(self.c.put(self.path, json=body).status_code, 403)
        self.approve(self.items[-1])
        result = self.c.put(self.path, json=body)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["specialties"][0]["reviewer"], "reviewer")
        self.assertEqual(self.c.get(self.path + "/pdf").status_code, 200)
        self.assertEqual(self.c.put(self.path, json=body).status_code, 409)

    def test_review_is_identity_and_version_bound(self):
        item = self.items[0]
        self.assertEqual(self.approve(dict(item, version="outdated")).status_code, 409)
        with patch.dict(os.environ, SMK_KHAOULA_USER_ID="different"):
            self.assertEqual(self.approve(item).status_code, 403)
        with patch.dict(os.environ, SMK_KHAOULA_USER_ID=""):
            self.assertEqual(self.approve(item).status_code, 403)
        self.assertEqual(self.approve(item).status_code, 200)
        import site_catalog
        with patch.dict(site_catalog.RAW, {item["code"]: ("Nouvel intitulé", "New", [])}):
            self.assertNotIn("approved_at", self.c.get("site-templates").json()["items"][0])

    def test_photo_roundtrip_privacy_pdf_and_follow_up(self):
        body = self.form()
        body["checks"]["finish"].update(result="issue", assignee="Entreprise", due="2026-01-10")
        body["photos"] = [picture()]
        r = self.c.put(self.path, json=body)
        self.assertEqual(r.status_code, 200, r.text[:100])
        photo = r.json()["photos"][0]
        img = base64.b64decode(photo["image"])
        self.assertNotIn(b"sensitive", img)
        annotated_img = Image.open(annotated(photo)[0])
        self.assertLess(annotated_img.getpixel((120, 39))[1], 170)
        for url in ["meetings", self.path[:-5], "dashboard"]:
            response = self.c.get(url)
            self.assertNotIn(photo["image"], response.text)
        body.update(photos=[dict(photo, image="")], finalize=True, revision=1)
        self.assertEqual(self.c.put(self.path, json=body).status_code, 200)
        pdf = self.c.get(self.path + "/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF") and b"/Subtype /Image" in pdf.content)
        self.assertIn("no-store", pdf.headers["cache-control"])
        second = self.visit("2026-01-11")
        review = self.form(second)
        key, = review["follow"]
        review["follow"][key].update(closed=True, note="Vérifié")
        review.update(finalize=True, photos=[picture(key)])
        self.assertEqual(self.c.put(second, json=review).status_code, 200)
        self.assertTrue(b"/Subtype /Image" in self.c.get(second + "/pdf").content)
        self.assertEqual(self.c.get(self.path).json()["photos"][0], photo)
        self.user["id"] = "other"
        for path in (self.path, self.path + "/pdf"):
            self.assertEqual(self.c.get(path).status_code, 404)

    def test_later_draft_keeps_evidence_after_parallel_closure(self):
        first = self.form()
        first["checks"]["finish"].update(result="issue", assignee="Entreprise", due="2026-01-10")
        self.assertEqual(self.c.put(self.path, json=dict(first, finalize=True)).status_code, 200)
        later = self.visit("2026-01-12")
        draft = self.form(later)
        key, = draft["follow"]
        draft["photos"] = [picture(key)]
        self.assertEqual(self.c.put(later, json=draft).status_code, 200)
        earlier = self.visit("2026-01-11")
        review = self.form(earlier)
        review["follow"][key].update(closed=True, note="Vérifié")
        self.assertEqual(self.c.put(earlier, json=dict(review, finalize=True)).status_code, 200)
        restored = self.c.get(later).json()
        self.assertTrue(restored["prior"][key]["closed_elsewhere"])
        self.assertTrue(restored["follow"][key]["closed"])
        self.assertEqual(restored["photos"][0]["target"], key)
        draft.update(revision=1, finalize=True)
        draft["follow"][key]["note"] = "Photo de reprise"
        self.assertEqual(self.c.put(later, json=draft).status_code, 409)
        draft["follow"][key]["closed"] = True
        self.assertEqual(self.c.put(later, json=draft).status_code, 200)
        self.assertEqual(self.c.get(later + "/pdf").status_code, 200)

    def test_invalid_uploads_and_unknown_references(self):
        body = self.form()
        photo = picture()
        for bad in ([dict(photo, target="unknown")], [dict(photo, image="QUJD")],
                    [dict(photo, marks=[dict(photo["marks"][0], x=5)])], [photo] * 13,
                    [dict(photo, image="", digest="0" * 64)]):
            self.assertEqual(self.c.put(self.path, json=dict(body, photos=bad)).status_code, 422)
        self.assertEqual(self.c.get(self.path).json()["revision"], 0)
        self.assertEqual(self.c.put(self.path, json=dict(body, photos=[photo])).status_code, 200)
        self.assertEqual(self.c.put(self.path, json=dict(body, revision=1)).status_code, 409)

    def test_pdf_failure_leaves_saved_draft_editable(self):
        body = dict(self.form(), photos=[picture()])
        draft = self.c.put(self.path, json=body).json()
        body.update(revision=1, finalize=True, photos=[dict(draft["photos"][0], image="")])
        with patch("site_pdf.render", side_effect=ValueError("layout")):
            self.assertEqual(self.c.put(self.path, json=body).status_code, 422)
        self.assertEqual(self.c.get(self.path).json(), draft)
        self.assertTrue(self.c.put(self.path, json=body).json()["final"])

    def test_damaged_photo_prevents_locking(self):
        import asyncio
        draft = self.c.put(self.path, json=dict(self.form(), photos=[picture()])).json()
        body = dict(self.form(), finalize=True, photos=[dict(draft["photos"][0], image="")])
        asyncio.run(org.db.meetings.update_one(
            {"id": self.path.split("/")[1]}, {"$set": {"site.photos.0.image": "QUJD"}}))
        self.assertEqual(self.c.put(self.path, json=body).status_code, 409)
        self.assertFalse(self.c.get(self.path).json()["final"])
        body["photos"] = [picture()]
        self.assertEqual(self.c.put(self.path, json=body).status_code, 200)

    def test_legacy_final_unchanged(self):
        import asyncio
        old = self.c.get(self.path).json()
        old.update(final=True, revision=4, author="Studio", saved_at="2026-01-01T00:00:00")
        asyncio.run(org.db.meetings.update_one({"id": self.path.split("/")[1]}, {"$set": {"site": old}}))
        self.assertEqual(self.c.get(self.path).json(), old)
        self.assertEqual(self.c.get(self.path + "/pdf").status_code, 200)
        self.assertEqual(self.c.put(self.path, json=self.form()).status_code, 409)
