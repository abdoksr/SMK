import os
import studio_security as security
from starlette.concurrency import run_in_threadpool
import bcrypt
from datetime import datetime, timezone
from bson import ObjectId
from fastapi import APIRouter, Request, Response, HTTPException, Depends
from pydantic import BaseModel, EmailStr

from db import db, serialize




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
    uid = await security.identity(db, request, "finance", get_jwt_secret())
    user = await db.users.find_one({"_id": ObjectId(uid)}, {"password_hash": 0})
    security.role(user, "finance", request.method)
    return serialize(user)


class LoginInput(BaseModel):
    email: EmailStr
    password: str


auth_router = APIRouter(prefix="/api/auth", tags=["auth"])


@auth_router.post("/login")
async def login(payload: LoginInput, request: Request):
    email = payload.email.lower().strip()
    await security.throttle(db, email, request)
    user = await db.users.find_one({"email": email})
    if not user or len(payload.password.encode()) > 72 or not await run_in_threadpool(verify_password, payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
    security.role(user, "finance", "GET")
    token = await security.issue(db, str(user["_id"]), "finance", get_jwt_secret())
    out = serialize(user)
    out.pop("password_hash", None)
    return {"user": out, "access_token": token}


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
    elif not verify_password(admin_password, existing["password_hash"]):
        await db.users.update_one(
            {"email": admin_email},
            {"$set": {"password_hash": hash_password(admin_password)}},
        )
        await db.auth_sessions.delete_many({"uid": str(existing["_id"])})
