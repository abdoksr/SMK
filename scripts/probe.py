"""Execute inside the disposable test API container only."""
import os
import time
import httpx

if os.getenv("DB_NAME") != "test_fin" or os.getenv("DB_NAME_ORG") != "test_org":
    raise RuntimeError("Isolated test databases required")

with httpx.Client(base_url="http://127.0.0.1:8000/api/", trust_env=False, timeout=15) as client:
    for _ in range(60):
        try:
            if client.get("health").is_success:
                break
        except httpx.TransportError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("API did not become healthy")
    for prefix, key, field in (("org/", "FOUNDER", "token"), ("", "ADMIN", "access_token")):
        path = prefix + "auth/"
        result = client.post(path + "login", json={"email": os.environ[key + "_EMAIL"],
                                                   "password": os.environ[key + "_PASSWORD"]})
        token = result.raise_for_status().json()[field]
        auth = {"Authorization": "Bearer " + token}
        client.get(path + "me", headers=auth).raise_for_status()
        if key == "ADMIN":
            def post(route, payload):
                return client.post(route, json=payload, headers=auth).raise_for_status().json()

            customer = post("clients", {"raison_sociale": "Test Docker"})
            quote = post("devis", {"client_id": customer["id"], "date": "2026-01-10",
                                   "montant_ht": 100, "tva_pct": 20})
            route = "devis/" + quote["id"]
            issue = {"date_emission": "2026-01-10"}
            invoice = post(route + "/convertir", issue)
            assert post(route + "/convertir", issue)["id"] == invoice["id"]
            receipt = {"date": "2026-01-10", "montant": 100, "facture_id": invoice["id"]}
            post("paiements", receipt)
            assert client.post("paiements", json=receipt, headers=auth).status_code == 409
            for record in (route, "factures/" + invoice["id"]):
                pdf = client.get(record + "/pdf", headers=auth).raise_for_status().content
                assert pdf.startswith(b"%PDF-") and b"/Subtype /Image" in pdf
            print("SMK quote conversion, payment limit and both branded PDFs passed")
        client.post(path + "logout", headers=auth).raise_for_status()
        if client.get(path + "me", headers=auth).status_code != 401:
            raise RuntimeError("Session revocation failed")

from contracts import pdf
from io import BytesIO
from zipfile import ZipFile

word = BytesIO()
with ZipFile(word, "w") as doc:
    doc.writestr("[Content_Types].xml", """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
    </Types>""")
    doc.writestr("_rels/.rels", """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
    </Relationships>""")
    doc.writestr("word/document.xml", """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body><w:p><w:r><w:t>SMK</w:t></w:r></w:p></w:body></w:document>""")
pdf(word.getvalue())
print("SMK API, MongoDB, both logins, logout and Word to PDF passed")
