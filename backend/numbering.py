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


async def highest(collection, prefix, year):
    pattern = re.compile(rf"^{prefix}-{year}-(\d+)$")
    top = 0
    async for row in collection.find({"numero": {"$regex": pattern.pattern}}, {"numero": 1}):
        top = max(top, int(pattern.match(row["numero"]).group(1)))
    return top


async def next_numero(db, prefix):
    year = current_year()
    counters = db[COUNTERS]
    key = {"_id": f"{prefix}-{year}"}
    # $max only raises the counter, so pieces created by an older version are always skipped.
    await counters.update_one(key, {"$max": {"seq": await highest(db[SERIES[prefix]], prefix, year)}}, upsert=True)
    row = await counters.find_one_and_update(key, {"$inc": {"seq": 1}}, return_document=ReturnDocument.AFTER)
    return f"{prefix}-{year}-{row['seq']:03d}"


async def duplicates(db):
    found = {}
    for prefix, name in SERIES.items():
        rows = db[name].aggregate([
            {"$match": {"numero": {"$type": "string"}}},
            {"$group": {"_id": "$numero", "n": {"$sum": 1}}},
            {"$match": {"n": {"$gt": 1}}},
            {"$sort": {"_id": 1}},
        ])
        found[name] = [(r["_id"], r["n"]) async for r in rows]
    return {k: v for k, v in found.items() if v}


async def prepare(db):
    """Create unique indexes only on clean data. Never renumbers anything."""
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
