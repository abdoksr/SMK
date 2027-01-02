"""Derive the private agenda from live records. No duplicate jobs or outbound messages."""
from datetime import date, datetime, timezone
import hashlib
from decimal import Decimal
from collections import defaultdict
import task_assignments
import project_sync
from money import compute_tva, money
from zoneinfo import ZoneInfo
from fastapi import HTTPException

ZONE = ZoneInfo("Africa/Casablanca")


def local(value):
    dt = datetime.fromisoformat(value)
    if not dt.tzinfo:
        dt = dt.replace(tzinfo=ZONE)
        if dt.astimezone(timezone.utc).astimezone(ZONE) != dt:
            raise ValueError
    return dt.astimezone(ZONE)


def validate(value):
    if value:
        try:
            if "T" not in value:
                raise ValueError
            local(value)
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(422, "Date de rappel invalide")


async def events(db, uid, now=None, *, finance=None, user=None):
    now = now or datetime.now(ZONE)
    now = now.astimezone(ZONE) if now.tzinfo else now.replace(tzinfo=ZONE)
    today = now.date().isoformat()
    instant = now.astimezone(timezone.utc)
    owned = {"owner_id": uid}
    seen = {r["_id"] async for r in db.read_alerts.find(owned, {"_id": 1})}
    result = []

    def add(kind, row, day, title, time="", alert=None, suffix="", **extra):
        if not isinstance(day, str):
            return
        day = day[:10]
        try:
            date.fromisoformat(day)
        except ValueError:
            return
        key = hashlib.sha256(repr((uid, kind, row["id"], suffix, day, time, title)).encode()).hexdigest()
        due = day <= today if alert is None else alert
        result.append(dict(key=key, kind=kind, id=row["id"], day=day, time=time or "", title=title,
                           project_id=row.get("project_id"), pending=due and key not in seen, active=due, **extra))

    def reminder(row, delegated=False):
        if not row.get("reminder_at"):
            return
        try:
            dt = local(row["reminder_at"])
            # Comparing two datetimes with the same ZoneInfo ignores fold.
            # Compare absolute instants, keeping Casablanca for day and time.
            due = dt.astimezone(timezone.utc) <= instant
        except (ValueError, TypeError, OverflowError):
            return
        suffix = row["assigned_at"] if delegated else ""
        if dt.fold:
            # Preserve established keys outside the second occurrence.
            suffix = (suffix, dt.utcoffset().total_seconds())
        add("reminder", row, dt.date().isoformat(), row["title"], dt.strftime("%H:%M"),
            due, suffix=suffix, **({"delegated": True} if delegated else {}))

    async for row in db.tasks.find({**owned, "status": {"$nin": ["terminee", "annulee"]}}):
        urgent = row.get("priority") == "urgente"
        if urgent and not row.get("due_date"):
            add("urgent", row, today, row["title"], urgent=True)
        else:
            add("task", row, row.get("due_date"), row["title"], urgent=urgent)
        reminder(row)
    for row in await task_assignments.received(db, uid):
        if row.get("status") in {"annulee", "terminee"}:
            continue
        stamp = local(row["assigned_at"])
        add("assignment", row, stamp.date().isoformat(), row["title"], stamp.strftime("%H:%M"),
            suffix=row["assigned_at"], delegated=True)
        add("assigned_due", row, row.get("due_date"), row["title"], suffix=row["assigned_at"],
            delegated=True, urgent=row.get("priority") == "urgente")
        reminder(row, delegated=True)
    for row in await task_assignments.missions(db, uid):
        stamp = local(row["assigned_at"])
        add("mission", row, stamp.date().isoformat(), row["name"], stamp.strftime("%H:%M"),
            suffix=row["assigned_at"], delegated=True)
        add("delivery", row, row.get("target_date"), row["name"], suffix=row["assigned_at"], delegated=True)
    async for row in db.projects.find({**owned, "status": {"$nin": ["archive", "termine"]}}):
        add("delivery", row, row.get("target_date"), row["name"])
    async for row in db.contacts.find({**owned, "status": {"$ne": "archive"}}):
        add("contact", row, row.get("next_action_date"), row["name"])
    closed, issues = set(), []
    projection = {k: 1 for k in ("id", "title", "date", "time", "type", "project_id", "site.final",
                                "site.follow", "site.checks", "site.next_date")}
    async for row in db.meetings.find(owned, projection):
        visit = row.get("type") == "visite_chantier"
        site = row.get("site") or {}
        add("visit" if visit else "meeting", row, row.get("date"), row["title"], row.get("time"),
            row.get("date") == today and not site.get("final"))
        if not site.get("final"):
            continue
        add("next", row, site.get("next_date"), row["title"], alert=site.get("next_date") == today)
        closed.update(k for k, v in site.get("follow", {}).items() if v["closed"])
        for key, check in site.get("checks", {}).items():
            if check["result"] == "issue":
                issues.append((row, row["id"] + ":" + key, check))
    for row, key, check in issues:
        if key not in closed:
            add("issue", row, check.get("due"), check["note"], suffix=key)
    if finance is not None and user and user.get("id") == uid and project_sync.enabled(user):
        for invoice, balance in await unpaid(finance):
            add("invoice", {"id": str(invoice["_id"])}, invoice["date_echeance"],
                invoice.get("numero") or "—", balance=str(balance))
    return sorted(result, key=lambda x: (x["day"], x["time"], x["key"]))


async def unpaid(finance):
    """Only the linked studio direction sees the balance. Never join clients by name."""
    invoices = {str(r["_id"]): r async for r in finance.factures.find(
        {"date_echeance": {"$type": "string", "$ne": ""}},
        {"numero": 1, "montant_ht": 1, "tva_pct": 1, "date_echeance": 1})}
    if not invoices:
        return []
    totals = defaultdict(Decimal)
    async for row in finance.paiements.find({"facture_id": {"$in": list(invoices)}},
                                            {"facture_id": 1, "montant": 1}):
        totals[row["facture_id"]] += money(row["montant"])
    due = []
    for ref, row in invoices.items():
        balance = money(compute_tva(row["montant_ht"], row.get("tva_pct", 20))[1]) - totals[ref]
        if balance > 0:
            due.append((row, balance))
    return due
