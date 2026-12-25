"""Project-bound evidence, consent and exports. No PDF or plan cache."""
from base64 import urlsafe_b64encode
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from threading import BoundedSemaphore
from typing import Literal
import zlib

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict, Field
from fastapi import HTTPException

import guide
import guide_rules

PDF_LIMIT = 8*1024**2
JSON_LIMIT = 768*1024
_gate = BoundedSemaphore(1)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Reply(Input):
    key: str = Field(min_length=1, max_length=30)
    value: str = Field(min_length=1, max_length=500)


class Evidence(Input):
    receipt: str = Field(min_length=1, max_length=600000)


class Review(Input):
    text: str = Field(max_length=4000, default="")
    answers: list[Reply] = Field(default_factory=list, max_length=16)
    document: Evidence | None = None
    balanced: bool = Field(default=False, strict=True)
    lang: Literal["fr", "en"] = "fr"


class Choice(Review):
    token: str = Field(pattern="^[a-f0-9]{64}$")
    confirmed: bool = Field(strict=True)
    index: int = Field(ge=0, le=2, strict=True)
    floor: int = Field(default=0, ge=0, le=3, strict=True)


def worker(data, page=None, box=None):
    if not data.startswith(b"%PDF-") or len(data) > PDF_LIMIT:
        raise HTTPException(422, "PDF invalide ou trop volumineux. / Invalid or oversized PDF.")
    args = [sys.executable, "-B", str(Path(__file__).with_name("guide_worker.py"))]
    if page is not None:
        args.extend([str(page), json.dumps(box, allow_nan=False)])
    if not _gate.acquire(timeout=4):
        raise HTTPException(503, "Lecture occupée. Réessayez. / Reader busy.")
    try:
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=dict(PATH=os.defpath, LANG="C.UTF-8", OPENBLAS_NUM_THREADS="1",
                                       OMP_THREAD_LIMIT="1", PYTHONNOUSERSITE="1"),
                              start_new_session=True) as child:
            try:
                output, _ = child.communicate(data, timeout=110 if page is None else 18)
            except subprocess.TimeoutExpired as err:
                if os.name == "posix":
                    os.killpg(child.pid, signal.SIGKILL)
                else:
                    child.kill()
                child.communicate()
                raise HTTPException(422, "Lecture trop longue. Isolez les pages utiles. / Reader timed out.") from err
            if child.returncode == 2:
                raise HTTPException(422, output[:400].decode(errors="replace"))
            if child.returncode or not output or len(output) > 2500000:
                raise HTTPException(422, "Échec de lecture PDF. Vérifiez le fichier. / PDF read failure.")
            return output
    finally:
        _gate.release()


def signature(secret, scope, purpose, payload):
    context = json.dumps([purpose, scope], sort_keys=True).encode()
    return hmac.digest(secret.encode(), b"smk.guide.v1\0"+context+b"\0"+payload, "sha256")


def cipher(secret, scope):
    return Fernet(urlsafe_b64encode(signature(secret, scope, "document", b"")))


def document(data, secret, scope):
    content = worker(data)
    receipt = cipher(secret, scope).encrypt(zlib.compress(content))
    if len(receipt) > 600000:
        raise HTTPException(413, "Trop de lignes. Isolez la tranche. / Too many rows.")
    result = json.loads(content)
    return dict(document=dict(receipt=receipt.decode()), pages=result["pages"], lots=len(result["lots"]),
                rules=guide_rules.public(result["rules"], "fr"), warnings=result["warnings"])


def evidence(body, secret, scope):
    if body.document:
        try:
            compressed = cipher(secret, scope).decrypt(body.document.receipt.encode(), ttl=3600)
            return json.loads(zlib.decompress(compressed))
        except InvalidToken as err:
            raise HTTPException(409, "Lecture expirée ou invalide. Réimportez le PDF. / Upload again.") from err


def evaluate(body, secret, scope):
    doc = evidence(body, secret, scope)
    if not body.text and doc is None:
        raise HTTPException(422, "Ajoutez une phrase ou un PDF. / Add a brief or PDF.")
    data = body.model_dump(include=set(Review.model_fields))
    try:
        result, plans = guide.Conversation(body.text, data["answers"], doc, body.lang, body.balanced).run()
    except guide.InvalidReply as error:
        raise HTTPException(422, str(error)) from error
    except (ValueError, ArithmeticError) as error:
        raise HTTPException(422, "Programme non vérifiable. Revoyez les cotes. / Cannot verify dimensions.") from error
    if plans:
        views = [[{k: p.get(k) for k in ("cells", "geometry", "openings", "objects", "level", "width",
                                          "depth", "court_mm", "height_mm", "elevation_mm")} for p in stack]
                 for stack in plans]
        payload = json.dumps([data, views], sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
        result["token"] = signature(secret, scope, "review", sha256(payload).digest()).hex()
    return result, plans


def serve(body, secret, scope, fmt):
    import guide_files
    if not _gate.acquire(timeout=5):
        raise HTTPException(503, "Calcul occupé. Réessayez. / Busy, try again.")
    try:
        result, plans = evaluate(body, secret, scope)
        if fmt == "review":
            return result
        if not body.confirmed or not hmac.compare_digest(result["token"] or "", body.token):
            raise HTTPException(409, "Relancez et confirmez l’analyse. / Review and confirm again.")
        if body.index >= len(plans) or body.floor >= len(plans[body.index]):
            raise HTTPException(422, "Variante ou niveau absent. / Invalid option or level.")
        stack = plans[body.index]
        if fmt == "preview":
            return dict(floors=[dict(guide.floor_summary(p), svg=guide_files.svg(p, body.lang)) for p in stack],
                        warnings=result["warnings"])
        return {"pdf": guide_files.pdf, "dxf": guide_files.dxf}[fmt](stack[body.floor], body.lang)
    finally:
        _gate.release()
