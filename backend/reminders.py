"""Private opt-in agenda digests. Execute from a scheduler, independent of the web service."""
import argparse
import asyncio
import hashlib
import os
import smtplib
import ssl
from collections import Counter
from datetime import datetime, time, timedelta
from email.message import EmailMessage
from urllib.parse import urlsplit
from uuid import uuid4

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError
from pydantic import EmailStr, TypeAdapter
from fastapi import HTTPException

from agenda import events, ZONE
import studio_security

LABELS = {
    "assignment": "Nouvelle tâche", "mission": "Nouvelle mission", "assigned_due": "Tâche reçue",
    "urgent": "Tâche urgente", "task": "Tâche", "delivery": "Livraison", "issue": "Réserve",
    "invoice": "Facture non soldée", "meeting": "Réunion", "visit": "Visite de chantier",
    "reminder": "Rappel", "next": "Prochaine visite", "contact": "Relance",
}


def address(raw):
    return str(TypeAdapter(EmailStr).validate_python(raw)).lower()


def recipients():
    return {address(a.strip()) for a in os.getenv("SMK_MAIL_RECIPIENTS", "").split(",") if a.strip()}


def configured():
    return all(os.getenv(k) for k in ("SMK_MAIL_FROM", "SMK_SMTP_HOST", "SMK_SMTP_LOGIN",
                                      "SMK_SMTP_PASSWORD", "SMK_MAIL_RECIPIENTS", "FRONTEND_URL"))


def message(email, rows):
    """Keep client names, project details, amounts and task titles inside the portal."""
    url = os.environ["FRONTEND_URL"].split(",")[0].strip()
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.path or parts.query or parts.fragment:
        raise ValueError("Invalid SMK URL")
    msg = EmailMessage()
    msg["From"] = address(os.environ["SMK_MAIL_FROM"])
    msg["To"] = address(email)
    msg["Subject"] = "Studio SMK · Vos rappels"
    counts = Counter(LABELS[r["kind"]] for r in rows)
    msg.set_content("Des actions vous attendent dans SMK.\n\n" +
                    "\n".join(f"{n} × {label}" for label, n in sorted(counts.items())) +
                    "\n\nOuvrir le planning sécurisé\n" + url + "/org/planning\n")
    return msg


def send(msg):
    with smtplib.SMTP_SSL(os.environ["SMK_SMTP_HOST"], int(os.getenv("SMK_SMTP_PORT", "465")),
                         timeout=25, context=ssl.create_default_context()) as smtp:
        smtp.login(os.environ["SMK_SMTP_LOGIN"], os.environ["SMK_SMTP_PASSWORD"])
        smtp.send_message(msg)


async def recipient(db, email):
    """Secondary accounts must have an explicit role for opt-in mail."""
    account = await db.users.find_one({"email": email}, {"id": 1, "email": 1, "role": 1, "disabled": 1})
    if not account or not account.get("id"):
        return None
    stored_role = account.get("role")
    try:
        studio_security.role(account, "org", "GET")
    except HTTPException:
        return None
    if account["role"] != "direction" and not stored_role:
        return None
    return account


async def dispatch(db, finance, now, *, deliver=False, sender=send):
    """One notification per occurrence. Concurrent invocations share a per-account lease."""
    if deliver and not configured():
        raise ValueError("Missing SMTP configuration or recipient allowlist")
    allowed = recipients()
    start = time.fromisoformat(os.getenv("SMK_MAIL_TIME", "08:00"))
    summary = Counter()
    for email in sorted(allowed):
        account = await recipient(db, email)
        if not account:
            summary["skipped"] += 1
            continue
        uid = account["id"]
        lock = {"_id": uid, "nonce": uuid4().hex}
        if deliver:
            try:
                await db.mail_leases.update_one(
                    {"_id": uid, "until": {"$lte": now}},
                    {"$set": {"nonce": lock["nonce"], "until": now + timedelta(minutes=4)}}, upsert=True)
            except DuplicateKeyError:
                summary["busy"] += 1
                continue
        try:
            alerts = await events(db, uid, now, finance=finance, user=account)
            rows = [e for e in alerts if e["pending"] and (
                e["kind"] in {"assignment", "mission", "reminder"} or now.time() >= start)]
            sent = {s["_id"] async for s in db.mail_sent.find(
                {"_id": {"$in": [e["key"] for e in rows]}}, {"_id": 1})}
            todo = [row for row in rows if row["key"] not in sent]
            if not todo:
                continue
            summary["due"] += len(todo)
            if not deliver:
                continue
            # If membership changed during the query, let the next run recompute access.
            if await recipient(db, email) != account:
                summary["skipped"] += 1
                continue
            msg = message(email, todo)
            # Stable identifier for matching any retry after an ambiguous SMTP disconnect.
            digest = hashlib.sha256("".join(sorted(e["key"] for e in todo)).encode()).hexdigest()
            msg["Message-ID"] = f"<{digest}@{address(os.environ['SMK_MAIL_FROM']).rsplit('@',1)[1]}>"
            try:
                await asyncio.to_thread(sender, msg)
            except (OSError, smtplib.SMTPException):
                summary["failed"] += 1
                continue
            for row in todo:
                await db.mail_sent.update_one({"_id": row["key"]}, {"$setOnInsert": {"at": now}}, upsert=True)
            summary["sent"] += 1
        finally:
            if deliver:
                await db.mail_leases.delete_one(lock)
    return dict(summary)


async def run(deliver):
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    try:
        report = await dispatch(client[os.environ["DB_NAME_ORG"]], client[os.environ["DB_NAME"]],
                                datetime.now(ZONE), deliver=deliver)
        print(report)
        if report.get("failed"):
            raise SystemExit(1)
    finally:
        client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deliver", action="store_true", help="Send to explicitly authorized accounts only")
    try:
        asyncio.run(run(parser.parse_args().deliver))
    except Exception as exc:
        raise SystemExit("Rappels indisponibles · " + type(exc).__name__) from None
