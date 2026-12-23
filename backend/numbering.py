"""Monotonic FA/DEV numbering. Counters never move back, existing numbers are never rewritten."""
import asyncio
import logging
import os
import re
import sys
from datetime import datetime

from pymongo import ReturnDocument

logger = logging.getLogger(__name__)
SERIES = {"FA": "factures", "DEV": "devis"}
COUNTERS = "numbering_counters"
INDEX = "numero_unique"


def current_year():
    return datetime.now().year


async def highest(collection, prefix, year, **opts):
    pattern = re.compile(rf"^{prefix}-{year}-(\d+)$")
    top = 0
    async for row in collection.find({"numero": {"$regex": pattern.pattern}}, {"numero": 1}, **opts):
        top = max(top, int(pattern.match(row["numero"]).group(1)))
    return top


async def next_numero(db, prefix, **opts):
    year = current_year()
    counters = db[COUNTERS]
    key = {"_id": f"{prefix}-{year}"}
    # $max only raises the counter, so pieces created by an older version are always skipped.
    await counters.update_one(key, {"$max": {"seq": await highest(db[SERIES[prefix]], prefix, year, **opts)}}, upsert=True, **opts)
    row = await counters.find_one_and_update(key, {"$inc": {"seq": 1}}, return_document=ReturnDocument.AFTER, **opts)
    return f"{prefix}-{year}-{row['seq']:03d}"


async def duplicates(db):
    found = {}
    for name in SERIES.values():
        rows = db[name].aggregate([
            {"$match": {"numero": {"$type": "string"}}},
            {"$group": {"_id": "$numero", "n": {"$sum": 1}}},
            {"$match": {"n": {"$gt": 1}}},
            {"$sort": {"_id": 1}},
        ])
        found[name] = [(r["_id"], r["n"]) async for r in rows]
    return {k: v for k, v in found.items() if v}


async def seed(db):
    """Raise every counter to its highest historical number before any deletion can happen."""
    for prefix, name in SERIES.items():
        rows = db[name].aggregate([
            {"$match": {"numero": {"$regex": rf"^{prefix}-\d{{4}}-\d+$"}}},
            {"$project": {"parts": {"$split": ["$numero", "-"]}}},
            {"$group": {"_id": {"$arrayElemAt": ["$parts", 1]},
                        "top": {"$max": {"$toLong": {"$arrayElemAt": ["$parts", 2]}}}}},
        ])
        async for row in rows:
            await db[COUNTERS].update_one({"_id": f"{prefix}-{row['_id']}"}, {"$max": {"seq": row["top"]}}, upsert=True)


async def prepare(db):
    """Seed counters, then create unique indexes only on clean data. Never renumbers anything."""
    await seed(db)
    found = await duplicates(db)
    if found:
        detail = "; ".join(f"{name}: " + ", ".join(f"{n} x{c}" for n, c in rows) for name, rows in found.items())
        if os.getenv("SMK_REQUIRE_UNIQUE_NUMBERS") == "true":
            raise RuntimeError("Duplicate document numbers, startup stopped: " + detail)
        logger.error("Duplicate document numbers, unique index not created: %s", detail)
    for name in SERIES.values():
        if name not in found:
            await db[name].create_index("numero", name=INDEX, unique=True,
                                        partialFilterExpression={"numero": {"$type": "string"}})
    return found


async def _check():
    from motor.motor_asyncio import AsyncIOMotorClient
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    found = await duplicates(client[os.environ["DB_NAME"]])
    for name, rows in found.items():
        for numero, count in rows:
            print(f"{name}\t{numero}\t{count}")
    print("Doublons détectés" if found else "Aucun doublon")
    return 1 if found else 0


if __name__ == "__main__" and sys.argv[1:] == ["check"]:
    sys.exit(asyncio.run(_check()))
