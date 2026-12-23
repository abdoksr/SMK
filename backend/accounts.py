"""Provision a secondary account from an operator terminal. No public registration."""
import argparse
from datetime import datetime, timezone
from getpass import getpass
import os
from uuid import uuid4

import bcrypt
from pydantic import EmailStr, TypeAdapter
from pymongo import MongoClient


def apply(db, portal, email, action, name=None, password=None):
    reserved = os.environ["FOUNDER_EMAIL" if portal == "org" else "ADMIN_EMAIL"].strip().lower()
    email = str(TypeAdapter(EmailStr).validate_python(email)).lower()
    if email == reserved:
        raise ValueError("Use server configuration for the primary account")
    if action == "disable":
        user = db.users.find_one_and_update({"email": email}, {"$set": {"disabled": True}})
        if not user:
            raise ValueError("Unknown user")
        uid = user["id"] if portal == "org" else str(user["_id"])
        db.auth_sessions.delete_many({"uid": uid})
        return
    roles = ("collaborator", "viewer") if portal == "org" else ("viewer",)
    if action not in roles or not name or not name.strip() or not password or not 12 <= len(password.encode()) <= 72:
        raise ValueError("Check role, name and password length (12 to 72 bytes)")
    account = dict(email=email, name=name.strip(), role=action, created_at=datetime.now(timezone.utc).isoformat(),
                   password_hash=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode())
    if portal == "org":
        account["id"] = str(uuid4())
    db.users.create_index("email", unique=True)
    db.users.insert_one(account)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("portal", choices=["org", "finance"])
    parser.add_argument("action", choices=["collaborator", "viewer", "disable"])
    parser.add_argument("email")
    parser.add_argument("--name")
    args = parser.parse_args()
    password = None
    if args.action != "disable":
        password = getpass("Password: ")
        if password != getpass("Confirm: "):
            raise ValueError("Passwords differ")
    with MongoClient(os.environ["MONGO_URL"]) as client:
        db = client[os.environ["DB_NAME_ORG" if args.portal == "org" else "DB_NAME"]]
        apply(db, args.portal, args.email, args.action, args.name, password)
