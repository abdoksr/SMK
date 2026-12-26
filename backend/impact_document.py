"""Offline reading of labelled site-plan measurements.

The original source remains authoritative. No pixel-to-world guessing: a
generic dimension pair is recorded without asserting its street orientation.
"""
from collections import defaultdict
from contextlib import closing
from decimal import Decimal
from io import BytesIO
import os
import re
import subprocess
import unicodedata
import warnings

MAX_BYTES = 8*1024**2
MAX_PAGES = 4
MAX_PIXELS = 16_000_000
MAX_EDGE = 2400
MAX_CHARS = 36000

_NUM = r"\d{1,5}(?:[.,]\d{1,3})?"
_QTY = rf"({_NUM})\s*(mm|cm|m)(?![a-z0-9²])"
_PAIR = re.compile(rf"(?<![\d.,])({_NUM})\s*(mm|cm|m)?\s*(?:x|sur|by|\*)\s*({_NUM})\s*(mm|cm|m)(?![a-z0-9²])")
_LOT = re.compile(r"\b(?:lot|parcelle|plot)\s*(?:n(?:o|umero|°)?\s*)?[:#.-]?\s*([a-z]?\d{1,6})\b(?!\s*(?:mm|cm|m|x|sur|by)\b)")
_SITE = r"(?:terrain|parcelle|site|lotissement|plot|parcel)"
_COURT = r"(?:cour\b|patio\b|courtyard\b)"
_FRONTAGE = r"(?:facade(?:\s+(?:sur|cote)\s+(?:la\s+)?rue)?|frontage|largeur\s+(?:du\s+)?terrain)"
_DEPTH = r"(?:profondeur(?:\s+(?:du|de\s+la)\s+(?:terrain|parcelle))?|(?:plot\s+)?depth|longueur\s+(?:du\s+)?terrain)"
_DELIM = r"\s*(?:[:=]|de)?\s*"
_CARD = {"nord":"north","north":"north","sud":"south","south":"south",
         "est":"east","east":"east","ouest":"west","west":"west"}
_CORNER = {"gauche":"left","left":"left","droite":"right","right":"right"}


class ImpactError(ValueError):
    """Malformed, unsupported or oversized drawing."""


def normal(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.lower())
                   if not unicodedata.combining(c)).replace("×","x").replace("’","'")


def metres(number, unit):
    v=Decimal(number.replace(",","."))/{"m":1,"cm":100,"mm":1000}[unit]
    return float(v) if 0<v<1000 else None


def _parse(text,page,source):
    lines=[]
    # Join a dimension alone to the immediately preceding label, never to
    # another paragraph or a different parcel annotation.
    for line in (s.strip() for s in text.splitlines() if s.strip()):
        if lines and (re.fullmatch(_QTY,normal(line)) or _PAIR.fullmatch(normal(line))) and re.search(
                rf"(?:{_FRONTAGE}|{_DEPTH}|{_COURT}|{_SITE}|largeur|width|depth)\s*[:=]?\s*$",normal(lines[-1])):
            lines[-1]+=" "+line
        else:
            lines.append(line)
    for original in lines:
        s=normal(original)
        if len(s)>1500:
            continue
        def emit(field,value):
            if value is not None:
                return dict(field=field,value=value,page=page,source=source,excerpt=original[:240])
        candidates=[]
        for m in _LOT.finditer(s):
            candidates.append(emit("lot",m[1].upper()))
        has_court=bool(re.search(_COURT,s))
        for m in _PAIR.finditer(s):
            a,u,b,v=m.groups()
            val=[metres(a,u or v),metres(b,v)]
            if None in val:
                continue
            prefix=s[:m.start()]
            tags=re.findall(rf"\b(?:{_COURT}|{_SITE})\b",prefix)
            if tags and re.fullmatch(_COURT,tags[-1]):
                if re.search(r"(?:largeur|width)\s*(?:x|sur|/|\*)\s*(?:profondeur|depth)\s*[:=]?\s*$",prefix):
                    candidates.append(emit("court",val))
                elif re.search(r"(?:profondeur|depth)\s*(?:x|sur|/|\*)\s*(?:largeur|width)\s*[:=]?\s*$",prefix):
                    candidates.append(emit("court",val[::-1]))
                else:
                    candidates.append(emit("court_dimensions",sorted(val)))
            elif re.search(rf"{_FRONTAGE}\s*(?:x|sur|/|\*)\s*{_DEPTH}\s*[:=]?\s*$",prefix):
                candidates.append(emit("size",val))
            elif re.search(rf"{_DEPTH}\s*(?:x|sur|/|\*)\s*{_FRONTAGE}\s*[:=]?\s*$",prefix):
                candidates.append(emit("size",val[::-1]))
            elif tags and re.fullmatch(_SITE,tags[-1]):
                candidates.append(emit("site_dimensions",sorted(val)))
        for field,label in ((("court_width","largeur|width"),("court_depth","profondeur|depth")) if has_court
                            else (("frontage",_FRONTAGE),("depth",_DEPTH))):
            for m in re.finditer(rf"\b(?:{label})"
                                 rf"(?:\s*(?:de\s+la|du|de)?\s*{_COURT})?{_DELIM}{_QTY}",s):
                if re.match(r"\s*(?:x|sur|by|\*)\s*\d",s[m.end():]):
                    continue
                candidates.append(emit(field,metres(m[1],m[2])))
        if has_court and re.search(r"\b(?:fond|arriere|rear|back)\b",s):
            for m in re.finditer(r"\b(gauche|droite|left|right)\b",s):
                relative=bool(re.search(r"(?:vu(?:e)?|depuis|from|facing).{0,25}(?:rue|street)",s))
                candidates.append(emit("side" if relative else "corner_label",_CORNER[m[1]]))
        for m in re.finditer(rf"\b(?:facade(?:\s+sur\s+rue)?|rue|street|frontage)\s*(?:orientee?\s*(?:au|vers)?|au|cote|[:=])\s*({'|'.join(_CARD)})\b",s):
            candidates.append(emit("street_orientation",_CARD[m[1]]))
        for m in re.finditer(r"\b(?:nord|north)\s*(?:vers|en|a|to|at|[:=])\s*(?:le\s+|la\s+|the\s+)?(haut|bas|gauche|droite|top|bottom|left|right)\b",s):
            candidates.append(emit("north",{"haut":"north","top":"north","bas":"south","bottom":"south","gauche":"west","left":"west","droite":"east","right":"east"}[m[1]]))
        if re.search(rf"\b{_SITE}\b",s):
            if re.search(r"\b(?:irregulier\w*|trapez\w*|non\s+rectangulaire|irregular|trapezoid\w*)\b",s):
                candidates.append(emit("shape","irregular"))
            elif re.search(r"\b(?:rectangulaire|rectangular|rectangle)\b",s):
                candidates.append(emit("shape","rectangular"))
        yield from (v for v in candidates if v is not None)


def _ocr(im):
    im.thumbnail((MAX_EDGE,MAX_EDGE))
    with BytesIO() as buf:
        im.save(buf,"PNG")
        try:
            result=subprocess.run(["tesseract","stdin","stdout","-l","fra+eng","--psm","11"],
                                  input=buf.getvalue(),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                  timeout=7,check=True,env={"PATH":os.defpath,"LANG":"C.UTF-8","OMP_THREAD_LIMIT":"1"})
        except (OSError,subprocess.SubprocessError):
            return None
    return result.stdout.decode("utf-8","replace")[:MAX_CHARS]


def _pdf_find(data):
    import pypdfium2 as pdfium
    result=[]
    incomplete=False
    with pdfium.PdfDocument(data) as doc:
        count=len(doc)
        if not 1<=count<=MAX_PAGES:
            raise ImpactError("Isolez les pages du plan d’impact (4 maximum). / Select relevant pages (maximum 4).")
        for i in range(count):
            with closing(doc[i]) as page:
                w,h=page.get_size()
                if not 0<min(w,h) or max(w,h)>25000:
                    raise ImpactError("Page hors plage. / Page size out of range.")
                with closing(page.get_textpage()) as tp:
                    if tp.count_chars()>MAX_CHARS:
                        raise ImpactError("Plan trop complexe. / Drawing too complex.")
                    native=list(_parse(tp.get_text_range(),i+1,"text"))
                result.extend(native)
                labels={v["field"] for v in native}
                # Read scanned labels even when a title block contains native text.
                has_image=next(iter(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE],max_depth=4)),None) is not None
                full=(("size" in labels or {"frontage","depth"}<=labels) and
                      ("court" in labels or {"court_width","court_depth"}<=labels) and "side" in labels)
                if has_image or not full:
                    bm=page.render(scale=min(4,MAX_EDGE/max(w,h)),may_draw_forms=False)
                    try:
                        with bm.to_pil().convert("L") as image:
                            read=_ocr(image)
                        if read is None:
                            incomplete=True
                        else:
                            result.extend(_parse(read,i+1,"ocr"))
                    finally:
                        bm.close()
    return result,count,incomplete


def _image_find(data):
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(BytesIO(data),formats=["PNG","JPEG"]) as original:
                if not 1<=original.width*original.height<=MAX_PIXELS or getattr(original,"n_frames",1)!=1:
                    raise ImpactError("Image trop grande ou animée. / Image too large or animated.")
                with ImageOps.exif_transpose(original) as oriented:
                    if oriented.mode in ("RGBA","LA") or "transparency" in oriented.info:
                        with oriented.convert("RGBA") as alpha, Image.new("RGBA",oriented.size,"white") as white:
                            white.alpha_composite(alpha)
                            image=white.convert("L")
                    else:
                        image=oriented.convert("L")
                    with image:
                        read=_ocr(image)
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning) as error:
        raise ImpactError("Image illisible. / Unreadable image.") from error
    return list(_parse(read or "",1,"ocr")),1,read is None


def resolve(candidates):
    values=defaultdict(list)
    evidence=[]
    for row in candidates:
        field,value=row["field"],row["value"]
        if row not in evidence:
            evidence.append(row)
        if value not in values[field]:
            values[field].append(value)
        if len(evidence)>180:
            raise ImpactError("Trop de cotes. Isolez le lot concerné. / Too many labels. Select one lot.")
    fields={k:v[0] for k,v in values.items() if len(v)==1}
    conflicts={k for k,v in values.items() if len(v)>1}
    def join(a,b,key):
        direct=fields.get(key)
        parts=[fields.get(a),fields.get(b)]
        if a in conflicts or b in conflicts or key in conflicts or (direct and any(
                v is not None and direct[i]!=v for i,v in enumerate(parts))):
            conflicts.add(key)
            fields.pop(key,None)
        elif all(v is not None for v in parts):
            fields[key]=parts
    join("frontage","depth","size")
    join("court_width","court_depth","court")
    for name,pair in (("site_dimensions","size"),("court_dimensions","court")):
        if name in conflicts or pair in fields and name in fields and sorted(fields[pair])!=fields[name]:
            conflicts.add(pair)
            fields.pop(pair,None)
    if ("side" in fields and "corner_label" in fields and fields["side"]!=fields["corner_label"]) or "corner_label" in conflicts:
        conflicts.add("side")
        fields.pop("side",None)
    return fields,sorted(conflicts),evidence


def extract(data):
    if not isinstance(data,bytes) or not 1<=len(data)<=MAX_BYTES:
        raise ImpactError("Plan de 8 Mio maximum. / Drawing must not exceed 8 MiB.")
    if data.startswith(b"%PDF-"):
        kind="pdf"
        try:
            candidates,n,incomplete=_pdf_find(data)
        except ImpactError:
            raise
        except Exception as error:
            raise ImpactError("PDF illisible. / Unreadable PDF.") from error
    elif data.startswith((b"\x89PNG\r\n\x1a\n",b"\xff\xd8\xff")):
        kind="image"
        candidates,n,incomplete=_image_find(data)
    else:
        raise ImpactError("Choisissez un PDF, un PNG ou un JPEG. / Choose a PDF, PNG or JPEG.")
    fields,conflicts,evidence=resolve(candidates)
    fr=["Cotes lues à vérifier sur l’original. Ni levé topographique ni visa du plan."]
    en=["Read dimensions require checking on the original. No survey or legal validation."]
    if incomplete:
        fr.append("Lecture OCR partielle ou indisponible.")
        en.append("OCR incomplete or unavailable.")
    if any(e["source"]=="ocr" for e in evidence):
        fr.append("Des cotes proviennent de l’OCR. Vérifiez chaque chiffre.")
        en.append("Some dimensions come from OCR. Check every digit.")
    if not evidence:
        fr.append("Aucune cote légendée lisible. Saisissez les mesures après contrôle.")
        en.append("No readable labelled dimensions. Transcribe verified measurements.")
    if conflicts:
        fr.append("Cotes contradictoires. Séparez les lots et relisez le plan.")
        en.append("Conflicting evidence. Isolate the lot and review the original.")
    return dict(kind="impact",pages=n,format=kind,fields=fields,evidence=evidence,
                conflicts=conflicts,warnings=fr,warnings_en=en)


def compare(doc,*,size,court,side,lot=None):
    """Numeric comparison within 1 mm; matching labels are not legal approval."""
    fields=doc["fields"]
    conflicts=set(doc["conflicts"])
    missing=[]
    def same(a,b):
        return abs(float(a)-float(b))<=.001000001
    def equal(a,b):
        if isinstance(b,(list,tuple)):
            return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
        return same(a,b) if isinstance(b,(float,int)) else a==b
    def check(key,val,required=True):
        if key in fields and not equal(fields[key],val):
            conflicts.add(key)
        elif key not in fields and required:
            missing.append(key)
    for k,v in (("size",size),("court",court),("side",side)):
        check(k,v)
    for k,v in (("site_dimensions",sorted(size)),("court_dimensions",sorted(court)),
                ("frontage",size[0]),("depth",size[1]),("court_width",court[0]),
                ("court_depth",court[1]),("shape","rectangular")):
        check(k,v,False)
    if lot is not None:
        check("lot",str(lot).upper())
    return dict(status="conflict" if conflicts else "partial" if missing else "match",
                conflicts=sorted(conflicts),missing=sorted(missing))
