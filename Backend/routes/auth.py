import asyncio
import os
import time
import uuid

import asyncpg
import httpx
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import APIRouter, Depends, File, HTTPException, Path, UploadFile
from fastapi.responses import FileResponse, RedirectResponse

from config import settings
from utils.auth_schemas import LoginRequest, RegisterRequest, TokenResponse, UpdateProfileRequest, UserOut
from utils.database import get_pool
from utils.images import EXTENSIONS, MIME, sniff_image
from utils.jwt_utils import create_access_tok, get_user_id
from utils.ratelimit import profile_limit

router = APIRouter()

ph = PasswordHasher()


def user_row(row) -> UserOut:
    return UserOut(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        avatar_url=row["avatar_url"],
        created_at=row["created_at"],
    )


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(body: RegisterRequest):
    pool = await get_pool()
    # argon2 is deliberately slow (CPU-bound): keep it off the event loop
    password_hash = await asyncio.to_thread(ph.hash, body.password)
    user_id = str(uuid.uuid4())

    async with pool.acquire() as conn:
        exist = await conn.fetchrow("SELECT id FROM users WHERE email = $1", body.email)
        if exist:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        try:
            row = await conn.fetchrow(
                """INSERT INTO users (id, name, email, password_hash) VALUES ($1, $2, $3, $4)
                   RETURNING id, name, email, avatar_url, created_at""",
                user_id, body.name, body.email, password_hash,
            )
        except asyncpg.UniqueViolationError:  
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

    return TokenResponse(access_token=create_access_tok(user_id), user=user_row(row))


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, name, email, password_hash, avatar_url, created_at FROM users WHERE email = $1",
            body.email,
        )
        if not row:
            raise HTTPException(status_code=401, detail="Invalid email or password")
        if not row["password_hash"]:
            raise HTTPException(status_code=401, detail="This account uses Google Sign-In. Please continue with Google")

        try:
            await asyncio.to_thread(ph.verify, row["password_hash"], body.password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            raise HTTPException(status_code=401, detail="Invalid email or password")

        if ph.check_needs_rehash(row["password_hash"]):
            new_hash = await asyncio.to_thread(ph.hash, body.password)
            await conn.execute(
                "UPDATE users SET password_hash = $1 WHERE id = $2", new_hash, row["id"]
            )

    return TokenResponse(access_token=create_access_tok(row["id"]), user=user_row(row))


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


@router.get("/google")
async def google_login():
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=501, detail="Google OAuth is not configured.")
    params = (
        f"?client_id={settings.GOOGLE_CLIENT_ID}"
        f"&redirect_uri={settings.GOOGLE_REDIRECT_URL}"
        f"&response_type=code"
        f"&scope=openid%20email%20profile"
        f"&access_type=offline"
    )
    return RedirectResponse(url=GOOGLE_AUTH_URL + params)


@router.get("/google/callback")
async def google_callback(code: str):
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=501, detail="Google OAuth is not configured.")

    async with httpx.AsyncClient() as client:
        token_resp = await client.post(GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_REDIRECT_URL,
            "grant_type": "authorization_code",
        })
        if token_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to exchange Google auth code.")
        google_token = token_resp.json()["access_token"]

        user_resp = await client.get(
            GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {google_token}"}
        )
        if user_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to fetch Google user info.")
        g = user_resp.json()

    google_id = g.get("sub")
    email = g.get("email")
    if not email:
        raise HTTPException(status_code=400, detail="Google did not return an email address.")
    name = g.get("name", email.split("@")[0])
    avatar = g.get("picture")

    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id FROM users WHERE google_id = $1 OR email = $2", google_id, email
        )
        if row:
            user_id = row["id"]
            await conn.execute(
                """UPDATE users SET google_id = $1,
                   avatar_url = CASE WHEN avatar_url IS NULL OR avatar_url LIKE 'http%' THEN $2 ELSE avatar_url END,
                   updated_at = NOW() WHERE id = $3""",
                google_id, avatar, user_id,
            )
        else:
            user_id = str(uuid.uuid4())
            await conn.execute(
                """INSERT INTO users (id, name, email, google_id, avatar_url)
                   VALUES ($1, $2, $3, $4, $5)""",
                user_id, name, email, google_id, avatar,
            )

    jwt_token = create_access_tok(user_id)
    return RedirectResponse(url=f"{settings.FRONTEND_URL}/app?token={jwt_token}")


@router.get("/me", response_model=UserOut)
async def get_me(user_id: str = Depends(get_user_id)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, name, email, avatar_url, created_at FROM users WHERE id = $1", user_id
        )
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        return user_row(row)


# ── profile: name and picture ─────────────────────────────

USER_COLS = "id, name, email, avatar_url, created_at"
UUID_RE = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


def _avatar_path(user_id: str, ext: str) -> str:
    return os.path.join(settings.AVATAR_FOLDER, f"{user_id}.{ext}")


def _remove_avatars(user_id: str) -> None:
    for ext in EXTENSIONS:
        try:
            os.remove(_avatar_path(user_id, ext))
        except FileNotFoundError:
            pass


def _store_avatar(user_id: str, data: bytes, ext: str) -> None:
    """Write the new picture, then drop any older one (it may have a different extension)."""
    os.makedirs(settings.AVATAR_FOLDER, exist_ok=True)
    tmp = os.path.join(settings.AVATAR_FOLDER, f"{user_id}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
    _remove_avatars(user_id)
    os.replace(tmp, _avatar_path(user_id, ext))


@router.patch("/me", response_model=UserOut)
async def update_me(body: UpdateProfileRequest, user_id: str = Depends(profile_limit)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"UPDATE users SET name = $1, updated_at = NOW() WHERE id = $2 RETURNING {USER_COLS}",
            body.name, user_id,
        )
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    return user_row(row)


@router.post("/me/avatar", response_model=UserOut)
async def upload_avatar(file: UploadFile = File(...), user_id: str = Depends(profile_limit)):
    limit = settings.MAX_AVATAR_KB * 1024
    data = await file.read(limit + 1)             
    if not data:
        raise HTTPException(status_code=400, detail="The file is empty.")
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"Picture is too large. Maximum size is {settings.MAX_AVATAR_KB} KB.")
    kind = sniff_image(data)                     
    if not kind:
        raise HTTPException(status_code=400, detail="Please choose a PNG, JPEG or WebP image.")
    ext, _ = kind

    await asyncio.to_thread(_store_avatar, user_id, data, ext)
    url = f"/api/auth/avatar/{user_id}?v={int(time.time())}"    
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"UPDATE users SET avatar_url = $1, updated_at = NOW() WHERE id = $2 RETURNING {USER_COLS}",
            url, user_id,
        )
    if not row:
        await asyncio.to_thread(_remove_avatars, user_id)
        raise HTTPException(status_code=404, detail="User not found")
    return user_row(row)


@router.delete("/me/avatar", response_model=UserOut)
async def remove_avatar(user_id: str = Depends(profile_limit)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"UPDATE users SET avatar_url = $1, updated_at = NOW() WHERE id = $2 RETURNING {USER_COLS}",
            None, user_id,
        )
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    await asyncio.to_thread(_remove_avatars, user_id)
    return user_row(row)


@router.get("/avatar/{user_id}")
async def get_avatar(user_id: str = Path(..., pattern=UUID_RE)):
    for ext in EXTENSIONS:
        path = _avatar_path(user_id, ext)
        if os.path.isfile(path):
            return FileResponse(path, media_type=MIME[ext], headers={
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, max-age=3600",
            })
    raise HTTPException(status_code=404, detail="No picture")