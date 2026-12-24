"""Non-binding DOCX layout checks. No client data, database writes or confirmation tickets."""
from base64 import b64encode
from io import BytesIO
from zipfile import ZipFile

from fastapi import HTTPException
from lxml import etree as xml

import contracts

LABELS = {
    "client": "Nom du client", "adresse_client": "Adresse du client",
    "adresse_projet": "Adresse du terrain", "titre_foncier": "Titre foncier",
    "superficie_terrain": "Superficie du terrain", "superficie_projet": "Superficies du projet",
    "honoraires": "Honoraires", "projet": "Projet", "reference": "Référence", "ville": "Ville",
}
BANNER = "ESSAI DE MISE EN PAGE · SANS VALEUR CONTRACTUELLE"
W = contracts.W


def sample():
    """A field sheet with a real Word table. The sheet is never offered for registration."""
    out = BytesIO()
    with ZipFile(out, "w") as doc:
        doc.writestr("[Content_Types].xml", """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
          <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
          <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
        </Types>""")
        doc.writestr("_rels/.rels", """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
          <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
        </Relationships>""")
        root = xml.Element(W + "document", nsmap={"w": W[1:-1]})
        body = xml.SubElement(root, W + "body")
        para = xml.SubElement(body, W + "p")
        xml.SubElement(xml.SubElement(para, W + "r"), W + "t").text = "SMK     /     Fiche des champs Word"
        table = xml.SubElement(body, W + "tbl")
        grid = xml.SubElement(table, W + "tblGrid")
        for size in ("4350", "5050"):
            xml.SubElement(grid, W + "gridCol", {W+"w": size})
        for tag, name in LABELS.items():
            row = xml.SubElement(table, W + "tr")
            for word in (name, "{{" + tag + "}}"):
                cell = xml.SubElement(row, W + "tc")
                run = xml.SubElement(xml.SubElement(cell, W + "p"), W + "r")
                xml.SubElement(run, W + "t").text = word
        doc.writestr("word/document.xml", xml.tostring(root, encoding="UTF-8", xml_declaration=True))
    return out.getvalue()


def stamp(word):
    out = BytesIO()
    with ZipFile(BytesIO(word)) as src, ZipFile(out, "w", compression=8) as dest:
        for key in src.namelist():
            data = src.read(key)
            if key == "word/document.xml":
                root = xml.fromstring(data, xml.XMLParser(no_network=True, resolve_entities=False))
                body = root.find(W + "body")
                if body is None:
                    raise HTTPException(422, "Corps du document manquant.")
                heading = xml.Element(W + "p")
                run = xml.SubElement(heading, W + "r")
                props = xml.SubElement(run, W + "rPr")
                xml.SubElement(props, W + "b")
                xml.SubElement(props, W + "color", {W+"val": "751633"})
                xml.SubElement(run, W + "t").text = BANNER
                body.insert(0, heading)
                data = xml.tostring(root, encoding="UTF-8", xml_declaration=True)
            dest.writestr(key, data)
    return out.getvalue()


def render(raw):
    # Text labels, never guessed customer details, dimensions or fees.
    values = {target: "[" + tag + "]" for tag, target in contracts.FIELDS.items()}
    word, result = contracts.analyse(raw or sample(), values)
    result.pop("values", None)
    result["sample"] = not raw
    if word is not None:
        word = stamp(word)
        document = contracts.pdf(word)
        if len(word) + len(document) > 14_000_000:
            raise HTTPException(413, "Aperçu trop volumineux.")
        result.update(docx=b64encode(word).decode("ascii"), pdf=b64encode(document).decode("ascii"))
    return result
