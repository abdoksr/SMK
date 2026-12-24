"""Read-only setup checks. Never call an external provider, deliver mail or approve an item."""
from collections import Counter
from datetime import datetime, time
from io import BytesIO
import os
from urllib.parse import urlsplit
from zipfile import ZipFile

from fastapi import APIRouter, Depends, HTTPException, Response
from lxml import etree as xml

import account_security
import billing
from config import COMPANY_NAME
import drive_sync
import layout_review
import org_routes as org
import project_sync
import reminders
import site_catalog
from studio_ops import director

router = APIRouter(prefix="/api/org")


def configured(*keys):
    return all(os.getenv(name, "").strip() for name in keys)


def email_present(name):
    try:
        return bool(reminders.address(os.getenv(name, "")))
    except ValueError:
        return False


def secure_url(value, path=""):
    try:
        parts = urlsplit(value)
        return bool(parts.scheme == "https" and parts.hostname and not parts.username
                    and parts.password is None and not parts.query and not parts.fragment
                    and parts.path == path and parts.port != 0 and "@" not in parts.netloc)
    except ValueError:
        return False


async def drive_checks(db, user):
    app = os.getenv("SMK_DRIVE_APP_URL", "").rstrip("/")
    redirect = os.getenv("SMK_DRIVE_REDIRECT_URI", "")
    host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
    frontend = [url.strip() for url in os.getenv("FRONTEND_URL", "").split(",")]
    callback = "/api/org/drive/callback"
    try:
        drive_sync.cipher()
        key = all(os.environ["SMK_DRIVE_KEY"] != os.getenv(k) for k in
                  ("SMK_MFA_KEY", "SMK_BACKUP_KEY", "JWT_SECRET", "JWT_SECRET_ORG"))
    except (KeyError, ValueError):
        key = False
    checks = {
        "origins": bool(secure_url(app) and app in frontend and secure_url(redirect, callback)
                        and (not host or redirect == "https://" + host + callback)),
        "oauth": configured("SMK_DRIVE_CLIENT_ID", "SMK_DRIVE_CLIENT_SECRET"),
        "account": email_present("SMK_DRIVE_EMAIL"), "key": key,
    }
    linked = all(checks.values()) and bool(await db.drive_tokens.find_one(
        {"_id": user["id"], "email": os.environ["SMK_DRIVE_EMAIL"].strip().lower(),
         "token": {"$type": "string", "$ne": ""}}, {"_id": 1}))
    return {"checks": checks, "linked": linked}


async def mail_preview(db, finance, user, now):
    """Same eligibility and formatting as delivery, without constructing any recipient headers."""
    transport = os.getenv("SMK_MAIL_TRANSPORT", "smtp")
    if transport == "gmail":
        provider = configured("SMK_GMAIL_CLIENT_ID", "SMK_GMAIL_CLIENT_SECRET", "SMK_GMAIL_REFRESH_TOKEN")
    elif transport == "smtp":
        try:
            provider = (configured("SMK_SMTP_HOST", "SMK_SMTP_LOGIN", "SMK_SMTP_PASSWORD")
                        and 0 < int(os.getenv("SMK_SMTP_PORT", "465")) < 65536)
        except ValueError:
            provider = False
    else:
        provider, transport = False, "unknown"
    try:
        audience = user["email"].strip().lower() in reminders.recipients()
    except ValueError:
        audience = False
    try:
        start = time.fromisoformat(os.getenv("SMK_MAIL_TIME", "08:00"))
        hour = start.isoformat() if start.tzinfo is None else None
    except ValueError:
        hour = None
    checks = {"sender": email_present("SMK_MAIL_FROM"), "recipient": audience, "provider": provider,
              "origin": secure_url(os.getenv("FRONTEND_URL", "").split(",")[0].strip()), "hour": bool(hour)}
    rows = await reminders.pending(db, finance, user, now, scheduled=True) if hour else []
    return {"mode": "preview", "delivery": False, "checks": checks, "hour": hour,
            "counts": dict(Counter(row["kind"] for row in rows)), "transport": transport,
            "subject": reminders.SUBJECT, "body": reminders.digest_text(rows, "") if rows else ""}


async def security_checks(db, user):
    # Existence only. Never fetch a password hash, an MFA seed or any recovery code.
    query = {"id": user["id"], "email": user["email"]}
    try:
        account_security.cipher()
        available = True
    except HTTPException:
        available = False
    return {
        "available": available,
        "mfa": bool(await db.users.find_one({**query, "mfa_secret": {"$exists": True}}, {"_id": 1})),
        "recovery": bool(await db.users.find_one({**query, "password_recovery.0": {"$exists": True}}, {"_id": 1})),
    }


@router.get("/studio/readiness")
async def readiness(user=Depends(director)):
    db = org.db
    catalog = await site_catalog.catalog(db, user)
    finance = {"linked": project_sync.enabled(user)}
    if finance["linked"]:
        issuer = await billing.issuer(org.finance_db)
        finance.update(name=bool(COMPANY_NAME.strip()), address=bool(str(issuer.get("adresse") or "").strip()),
                       ice=bool(str(issuer.get("ice") or "").strip()))
    return {
        "word": {"saved": bool(await db.contract_templates.find_one({"_id": user["id"]}, {"_id": 1})),
                 "tags": len(layout_review.LABELS)},
        "drive": await drive_checks(db, user),
        "mail": await mail_preview(db, org.finance_db, user, datetime.now(reminders.ZONE)),
        "site": {"approved": sum(bool(item.get("approved_at")) for item in catalog),
                 "total": len(catalog), "reviewer": site_catalog.reviewer(user)},
        "security": await security_checks(db, user), "finance": finance,
    }


@router.get("/studio/word-tags.docx")
def word_tags(user=Depends(director)):
    # Deliberate syntax example: this complete aid fails the existing merge check.
    # Only individual tags in the table are meant to be copied into the studio DOCX.
    output = BytesIO()
    w = layout_review.W
    with ZipFile(BytesIO(layout_review.sample())) as source, ZipFile(output, "w", compression=8) as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "word/document.xml":
                root = xml.fromstring(data)
                body = root.find(w + "body")
                for i, text in enumerate((
                    "Copiez uniquement les balises du tableau dans une copie de votre gabarit.",
                    "L’exemple {{nom_du_champ}} illustre la syntaxe. Cette fiche ne doit pas être importée.",
                ), start=1):
                    paragraph = xml.Element(w + "p")
                    xml.SubElement(xml.SubElement(paragraph, w + "r"), w + "t").text = text
                    body.insert(i, paragraph)
                data = xml.tostring(root, encoding="UTF-8", xml_declaration=True)
            target.writestr(name, data)
    return Response(content=layout_review.stamp(output.getvalue()),
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": 'attachment; filename="SMK-AIDE-BALISES.docx"',
                             "Cache-Control": "private, no-store"})
