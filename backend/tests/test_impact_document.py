"""Independent site-plan fixtures: no live data, no external API or survey assumption."""
from io import BytesIO
from pathlib import Path
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch
from reportlab.pdfgen.canvas import Canvas

import impact_document as impact


ROWS=(
    "PLAN D'IMPACT - LOT 208",
    "Terrain rectangulaire",
    "Façade sur rue : 8000 mm",
    "Profondeur du terrain : 10,00 m",
    "Cour arrière gauche (vue depuis la rue)",
    "Cour largeur : 300 cm",
    "Cour profondeur : 4 m",
    "Nord en haut",
    "Rue orientée au sud",
)


def vector_pdf(rows=ROWS, second=None):
    buffer=BytesIO()
    c=Canvas(buffer,pagesize=(650,600))
    for page in (rows,second):
        if page is None:
            continue
        # Draw a separate synthetic outline with a rear notch. The text
        # describes this sketch; no pixel-based land measurement is asserted.
        c.rect(50,60,160,200,stroke=1,fill=0)
        c.rect(50,180,60,80,stroke=1,fill=0)
        c.drawString(92,43,"RUE")
        c.setFont("Helvetica",12)
        for i,row in enumerate(page):
            c.drawString(28,560-21*i,row)
        c.showPage()
    c.save()
    return buffer.getvalue()


def image_plan(rows=ROWS,fmt="PNG"):
    from PIL import Image, ImageDraw, ImageFont
    with Image.new("RGB",(1500,1250),"white") as im:
        draw=ImageDraw.Draw(im)
        font=ImageFont.truetype("DejaVuSans.ttf",32)
        for i,row in enumerate(rows):
            draw.text((55,35+60*i),row,font=font,fill="black")
        draw.rectangle((80,650,400,1050),outline="black",width=4)
        draw.rectangle((80,650,200,810),outline="black",width=4)
        draw.text((130,1080),"RUE",font=font,fill="black")
        with BytesIO() as buf:
            im.save(buf,format=fmt)
            return buf.getvalue()


def matching(d,**kwargs):
    return impact.compare(d,**dict(dict(size=[8,10],court=[3,4],side="left",lot="208"),**kwargs))


class ImpactDocument(unittest.TestCase):
    def test_native_labelled_vector_pdf(self):
        d=impact.extract(vector_pdf())
        self.assertEqual(d["fields"]["size"],[8,10])
        self.assertEqual(d["fields"]["court"],[3,4])
        self.assertEqual(d["fields"]["side"],"left")
        self.assertEqual(d["fields"]["north"],"north")
        self.assertEqual(d["fields"]["street_orientation"],"south")
        self.assertEqual(d["pages"],1)
        self.assertTrue(all(e["page"]==1 and e["source"]=="text" and e["excerpt"] for e in d["evidence"]))
        self.assertEqual(matching(d)["status"],"match")
        self.assertEqual(matching(d,lot="209")["conflicts"],["lot"])
        self.assertIn("size",matching(d,size=[10,8])["conflicts"])
        self.assertIn("court",matching(d,court=[4,3])["conflicts"])
        self.assertIn("side",matching(d,side="right")["conflicts"])

    def test_ambiguous_unordered_geometry(self):
        rows=("LOT 208","Terrain 10 x 8 m","Cour 4 x 3 m","Cour arrière gauche")
        with patch.object(impact,"_ocr",return_value=None):
            d=impact.extract(vector_pdf(rows))
        self.assertEqual(d["fields"]["site_dimensions"],[8,10])
        self.assertNotIn("size",d["fields"])
        self.assertNotIn("side",d["fields"])
        self.assertEqual(matching(d)["status"],"partial")
        self.assertIn("site_dimensions",matching(d,size=[9,10])["conflicts"])

    def test_conflicting_pages_and_not_a_rectangular_site(self):
        with patch.object(impact,"_ocr",return_value=None):
            d=impact.extract(vector_pdf(ROWS,second=("LOT 209","Façade sur rue : 9 m","Terrain trapézoïdal")))
        self.assertIn("lot",d["conflicts"])
        self.assertIn("size",d["conflicts"])
        self.assertIn("shape",d["conflicts"])
        self.assertEqual(d["pages"],2)
        self.assertEqual(matching(d)["status"],"conflict")
        self.assertTrue(any(e["page"]==2 for e in d["evidence"]))
        with patch.object(impact,"_ocr",return_value=None):
            d=impact.extract(vector_pdf(("LOT 208","Parcelle non rectangulaire")))
        self.assertIn("shape",matching(d)["conflicts"])

    def test_unit_and_order_separation(self):
        text=("LOT 208\nFaçade x profondeur : 8 x 10 m\n"
              "Cour profondeur x largeur : 4 x 3 m\n"
              "Cour arrière gauche vue depuis la rue\n")
        fields,conflicts,_=impact.resolve(impact._parse(text,1,"text"))
        self.assertEqual(conflicts,[])
        self.assertEqual(fields["size"],[8,10])
        self.assertEqual(fields["court"],[3,4])
        self.assertNotIn("depth",fields)

    def test_worker_process(self):
        result=subprocess.run([sys.executable,str(Path(impact.__file__).with_name("impact_worker.py"))],
                              input=vector_pdf(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              timeout=35,env=dict(PATH=os.defpath,LANG="C.UTF-8",OPENBLAS_NUM_THREADS="1"))
        self.assertEqual(result.returncode,0,result.stderr.decode())
        self.assertEqual(matching(json.loads(result.stdout))["status"],"match")

    def test_reject_non_document(self):
        for b in (b"",b"GIF89a",b"%PDF-invalid",b"\x89PNG\r\n\x1a\ninvalid",b"x"*(impact.MAX_BYTES+1)):
            with self.assertRaises(impact.ImpactError):
                impact.extract(b)

    @unittest.skipUnless(__import__("shutil").which("tesseract"),"local OCR unavailable")
    def test_local_raster_labels(self):
        for fmt in ("PNG","JPEG"):
            d=impact.extract(image_plan(fmt=fmt))
            self.assertEqual(d["fields"]["size"],[8,10],d)
            self.assertEqual(d["fields"]["court"],[3,4],d)
            self.assertTrue(all(e["source"]=="ocr" for e in d["evidence"]))
            self.assertEqual(matching(d)["status"],"match")


if __name__=="__main__":
    unittest.main()
