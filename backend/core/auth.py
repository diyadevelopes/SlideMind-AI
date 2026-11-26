from datetime import datetime, timezone, timedelta
from typing import Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from core.db import db, new_id, now_iso
from core.config import ADMIN_EMAILS

router = APIRouter(prefix="/auth", tags=["auth"])
SESSION_DATA_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"


import secrets


class SessionIn(BaseModel):
    session_id: str


class LocalLoginIn(BaseModel):
    email: str = "admin@localhost.dev"
    name: Optional[str] = "Local Admin"


class ProfileIn(BaseModel):
    name: Optional[str] = None
    preferences: Optional[dict] = None


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("session_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(401, "Not authenticated")
    sess = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not sess:
        raise HTTPException(401, "Invalid session")
    exp = sess["expires_at"]
    if isinstance(exp, str):
        exp = datetime.fromisoformat(exp)
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(401, "Session expired")
    user = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})
    if not user or user.get("disabled"):
        raise HTTPException(401, "User not found or disabled")
    return user


async def optional_user(request: Request) -> Optional[dict]:
    try:
        return await get_current_user(request)
    except HTTPException:
        return None


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    return user


@router.post("/session")
async def create_session(body: SessionIn, response: Response):
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(SESSION_DATA_URL, headers={"X-Session-ID": body.session_id})
    if r.status_code != 200:
        raise HTTPException(401, "Invalid session id")
    data = r.json()
    email = data["email"].lower()
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    if existing:
        user_id = existing["user_id"]
        upd = {"name": data.get("name") or existing.get("name"), "picture": data.get("picture"), "last_login": now_iso()}
        if email in ADMIN_EMAILS:
            upd["role"] = "admin"
        await db.users.update_one({"user_id": user_id}, {"$set": upd})
    else:
        first = await db.users.count_documents({}) == 0
        user_id = new_id("user")
        await db.users.insert_one({
            "user_id": user_id, "email": email, "name": data.get("name") or email.split("@")[0],
            "picture": data.get("picture"), "role": "admin" if (first or email in ADMIN_EMAILS) else "user",
            "preferences": {"language": "en", "ui_theme": "light", "default_theme": "modern_minimal"},
            "created_at": now_iso(), "last_login": now_iso(),
        })
    token = data["session_token"]
    await db.user_sessions.insert_one({
        "user_id": user_id, "session_token": token,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(), "created_at": now_iso(),
    })
    response.set_cookie("session_token", token, httponly=True, secure=False, samesite="lax", path="/", max_age=7 * 86400)
    return await db.users.find_one({"user_id": user_id}, {"_id": 0})


@router.post("/local-login")
async def local_login(body: LocalLoginIn, response: Response):
    email = (body.email or "admin@localhost.dev").strip().lower()
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    if existing:
        user_id = existing["user_id"]
        upd = {"name": body.name or existing.get("name") or email.split("@")[0], "last_login": now_iso()}
        await db.users.update_one({"user_id": user_id}, {"$set": upd})
    else:
        first = await db.users.count_documents({}) == 0
        user_id = new_id("user")
        await db.users.insert_one({
            "user_id": user_id, "email": email, "name": (body.name or email.split("@")[0]).strip()[:80],
            "picture": None, "role": "admin" if (first or email in ADMIN_EMAILS or email.startswith("admin")) else "user",
            "preferences": {"language": "en", "ui_theme": "light", "default_theme": "modern_minimal"},
            "created_at": now_iso(), "last_login": now_iso(),
        })
    token = f"local_{secrets.token_urlsafe(24)}"
    await db.user_sessions.insert_one({
        "user_id": user_id, "session_token": token,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(), "created_at": now_iso(),
    })
    response.set_cookie("session_token", token, httponly=True, secure=False, samesite="lax", path="/", max_age=7 * 86400)
    return await db.users.find_one({"user_id": user_id}, {"_id": 0})


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@router.post("/logout")
async def logout(request: Request, response: Response):
    token = request.cookies.get("session_token")
    if token:
        await db.user_sessions.delete_one({"session_token": token})
    response.delete_cookie("session_token", path="/", secure=False, samesite="lax")
    return {"ok": True}


@router.patch("/profile")
async def update_profile(body: ProfileIn, user: dict = Depends(get_current_user)):
    upd = {}
    if body.name:
        upd["name"] = body.name.strip()[:80]
    if body.preferences is not None:
        allowed = {k: v for k, v in body.preferences.items() if k in ("language", "ui_theme", "default_theme", "default_audience")}
        upd["preferences"] = {**user.get("preferences", {}), **allowed}
    if upd:
        await db.users.update_one({"user_id": user["user_id"]}, {"$set": upd})
    return await db.users.find_one({"user_id": user["user_id"]}, {"_id": 0})


@router.post("/logout-all")
async def logout_all(response: Response, user: dict = Depends(get_current_user)):
    await db.user_sessions.delete_many({"user_id": user["user_id"]})
    response.delete_cookie("session_token", path="/", secure=True, samesite="none")
    return {"ok": True}


@router.get("/sessions")
async def sessions(user: dict = Depends(get_current_user)):
    items = await db.user_sessions.find({"user_id": user["user_id"]}, {"_id": 0, "session_token": 0}).to_list(50)
    return {"count": len(items), "sessions": items}
