import os
import studio_security as security
import account_security as accounts
import bcrypt
from datetime import datetime, timezone
from fastapi import APIRouter, Request, Response, Depends

from db import db




def get_jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (TypeError, ValueError):
        return False


async def get_current_user(request: Request) -> dict:
    user = await accounts.subject(db, "finance", get_jwt_secret(), request)
    return accounts.public(user, "finance")


auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
auth_router.include_router(accounts.routes("finance", lambda: db, get_jwt_secret))


@auth_router.post("/login")
async def login(payload: accounts.Login, request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return await accounts.login(db, "finance", get_jwt_secret(), payload, request)


@auth_router.post("/logout")
async def logout(request: Request, response: Response):
    await security.identity(db, request, "finance", get_jwt_secret())
    await db.auth_sessions.delete_one(request.state.session)
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


@auth_router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return user


async def seed_admin():
    await security.indexes(db)
    await db.users.create_index("email", unique=True)
    admin_email = os.environ["ADMIN_EMAIL"].strip().lower()
    admin_password = os.environ["ADMIN_PASSWORD"]
    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        await db.users.insert_one({
            "email": admin_email,
            "password_hash": hash_password(admin_password),
            "name": "Administrateur",
            "role": "admin",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    elif not existing.get("password_managed") and not verify_password(admin_password, existing["password_hash"]):
        await db.users.update_one(
            {"_id": existing["_id"], "password_hash": existing["password_hash"], "password_managed": {"$ne": True}},
            {"$set": {"password_hash": hash_password(admin_password)}},
        )
        await db.auth_sessions.delete_many({"uid": str(existing["_id"])})
