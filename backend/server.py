from dotenv import load_dotenv
from pathlib import Path
import os

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import asyncio
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
import studio_jobs
from starlette.middleware.cors import CORSMiddleware
import logging
from studio_security import validate_config, check_primary_accounts
import shutil
from db import client
import numbering
import billing

# --- Finance module (routes stay at /api/..., unchanged from the original Finance-SMK app) ---
from auth import auth_router, seed_admin
from routes import router as finance_router
from analytics import analytics_router
from config import COMPANY_NAME, COMPANY_SUBTITLE

# --- Organisation module (routes at /api/org/..., separate login, separate database) ---
from org_routes import org_router, init_org
from studio_ops import router as studio_router
import space_program
import guide_routes
import archicad_bridge
import studio_readiness
import vault_copy

app = FastAPI(title=f"{COMPANY_NAME} - {COMPANY_SUBTITLE}")

# Finance (admin) endpoints
app.include_router(auth_router)      # /api/auth/*
app.include_router(finance_router)   # /api/clients, /api/projects, /api/devis, ...
app.include_router(analytics_router)  # /api/dashboard, /api/tresorerie, ...

# Organisation (architecte) endpoints — fully separate URL space, own login, own database
app.include_router(org_router)       # /api/org/*
app.include_router(studio_router)
app.include_router(space_program.router)
app.include_router(guide_routes.router)
app.include_router(archicad_bridge.router)
app.include_router(studio_readiness.router)
app.include_router(vault_copy.router)


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # Never echo passwords, time-based codes or recovery codes in validation errors.
    if request.url.path.startswith(("/api/auth/", "/api/org/auth/")):
        return JSONResponse({"detail": "Vérifiez les champs de connexion et de sécurité."}, status_code=422)
    if request.url.path.startswith("/api/org/studio/archives"):
        return JSONResponse({"detail": "Vérifiez votre confirmation."}, status_code=422)
    if "/design/" in request.url.path:
        return JSONResponse({"detail": "Vérifiez les surfaces, largeurs et quantités."}, status_code=422)
    return await request_validation_exception_handler(request, exc)


# One or several frontend origins can hit this backend (e.g. finance.smk.ma and org.smk.ma,
# or a single combined frontend serving both /finance and /org routes)
frontend_urls = os.environ.get("FRONTEND_URL", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[u.strip() for u in frontend_urls],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def startup():
    validate_config()
    await check_primary_accounts(client[os.environ["DB_NAME"]], client[os.environ["DB_NAME_ORG"]])
    await seed_admin()
    logger.info("Finance admin seeded")
    await numbering.prepare(client[os.environ["DB_NAME"]])
    await billing.prepare(client[os.environ["DB_NAME"]])
    await init_org()
    logger.info("Organisation module initialized (indexes + founder + templates seeded)")
    if os.getenv("SMK_PREVIEW_PROBE"):
        from preview_check import run
        await run(app)
    if studio_jobs.enabled():
        from preview_check import selected
        app.state.stop_jobs = asyncio.Event()
        app.state.jobs = asyncio.create_task(studio_jobs.watch(
            app.state.stop_jobs, client[os.environ["DB_NAME_ORG"]], client[os.environ["DB_NAME"]], selected()))


@app.on_event("shutdown")
async def stop_jobs():
    if hasattr(app.state, "jobs"):
        app.state.stop_jobs.set()
        await app.state.jobs


@app.get("/api/")
async def root():
    return {"message": f"{COMPANY_NAME} API — Finance (/api) + Organisation (/api/org)"}


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

@app.get("/api/health")
async def health():
    if not shutil.which("soffice"):
        raise HTTPException(503, "Document service unavailable")
    await client.admin.command("ping")
    return {"ok": True}
