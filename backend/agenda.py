"""Derive the private agenda from live records. No duplicate jobs or outbound messages."""
from datetime import date, datetime, timezone
import hashlib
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


async def events(db, uid, now=None):
    now = now or datetime.now(ZONE)
    today = now.date().isoformat()
    owned = {"owner_id": uid}
    seen = {r["_id"] async for r in db.read_alerts.find(owned, {"_id": 1})}
    result = []

    def add(kind, row, day, title, time="", alert=None, suffix=""):
        day = (day or "")[:10]
        try:
            date.fromisoformat(day)
        except ValueError:
            return
        key = hashlib.sha256(repr((uid, kind, row["id"], suffix, day, time, title)).encode()).hexdigest()
        due = day <= today if alert is None else alert
        result.append(dict(key=key, kind=kind, id=row["id"], day=day, time=time or "", title=title,
                           project_id=row.get("project_id"), pending=due and key not in seen))

    async for row in db.tasks.find({**owned, "status": {"$nin": ["terminee", "annulee"]}}):
        add("task", row, row.get("due_date"), row["title"])
        if row.get("reminder_at"):
            try:
                dt = local(row["reminder_at"])
            except (ValueError, TypeError, OverflowError):
                continue
            add("reminder", row, dt.date().isoformat(), row["title"], dt.strftime("%H:%M"), dt <= now)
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
    return sorted(result, key=lambda x: (x["day"], x["time"], x["key"]))
