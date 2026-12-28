"""Opt-in acceptance in the isolated preview. No accounts or business data.

Only the 30 fingerprinted public PDFs can be submitted, once per build and
process. No content or credentials are persisted or returned. The input and
results expire with the diagnostic window, irrespective of the operator.
"""
import asyncio
import os
from hashlib import sha256
import hmac
import re
from time import monotonic

from fastapi import BackgroundTasks, HTTPException, Request
from starlette.concurrency import run_in_threadpool


def arm(app, pin):
    from preview_check import selected
    if not selected() or not re.fullmatch(r"regulations:[0-9a-f]{64}", pin):
        return
    import regulation_catalog as catalogue
    import regulation_bench
    import regulation_reader
    import verify_p16 as suite
    import verify_p15
    digest = pin.split(":")[1]
    until = monotonic()+2700
    report = regulation_bench.built(os.environ["RENDER_GIT_COMMIT"])
    records, housing = {}, report.get("housing", [])
    builder = report.get("records", {})
    building = not housing
    busy = False

    def auth(req):
        header = req.headers.get("authorization", "")
        if (not selected() or monotonic() >= until or not header.startswith("Bearer ")
                or not hmac.compare_digest(digest, sha256(header[7:].encode()).hexdigest())):
            raise HTTPException(404)

    def run_housing():
        nonlocal building
        try:
            for result in suite.housing():
                housing.append(regulation_bench.summary(result))
        except Exception as exc:
            housing.append({"error":type(exc).__name__})
        finally:
            building = False

    async def compare(key, raw):
        nonlocal busy
        try:
            row = records[key] = {}
            for b in (False, True):
                try:
                    row["balanced" if b else "standard"] = await run_in_threadpool(suite.document,key,raw,b)
                except Exception as exc:
                    row["balanced" if b else "standard"] = {"error":type(exc).__name__}
        finally:
            busy = False

    @app.get("/api/_preview/regulations", include_in_schema=False)
    async def state(request: Request):
        auth(request)
        return dict(busy=busy or building, records=records, housing=list(housing),
                    builder=builder, edits=report.get("edits", []), built=bool(report),
                    zoning19=report.get("zoning19", {}), zone_drawings=report.get("zone_drawings", []),
                    linked_rules=report.get("linked_rules", []))

    @app.post("/api/_preview/regulations", include_in_schema=False, status_code=202)
    async def accept(request: Request, tasks: BackgroundTasks):
        nonlocal busy
        auth(request)
        if busy or building:
            raise HTTPException(409)
        busy = True
        try:
            buf = bytearray()
            async for chunk in request.stream():
                if len(buf)+len(chunk) > regulation_reader.PDF_LIMIT:
                    raise HTTPException(413)
                buf.extend(chunk)
            auth(request)
            key = catalogue.identified(buf)
            if not key or key not in verify_p15.PAGES or key in records:
                raise HTTPException(404)
            tasks.add_task(compare,key,bytes(buf))
            return {"doc":key}
        except BaseException:
            busy = False
            raise

    if building:
        app.state.regulation_bench = asyncio.create_task(asyncio.to_thread(run_housing))
