from dotenv import load_dotenv
from pathlib import Path
import os

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from fastapi import FastAPI, HTTPException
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

app = FastAPI(title=f"{COMPANY_NAME} - {COMPANY_SUBTITLE}")

# Finance (admin) endpoints
app.include_router(auth_router)      # /api/auth/*
app.include_router(finance_router)   # /api/clients, /api/projects, /api/devis, ...
app.include_router(analytics_router)  # /api/dashboard, /api/tresorerie, ...

# Organisation (architecte) endpoints — fully separate URL space, own login, own database
app.include_router(org_router)       # /api/org/*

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
