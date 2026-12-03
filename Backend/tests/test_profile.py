"""Offline tests for the profile endpoints (name, picture). A tiny in-memory stand-in replaces the database."""
import os
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings                      # noqa: E402
from routes import auth as auth_mod              # noqa: E402
from utils import ratelimit                      # noqa: E402
from utils.jwt_utils import create_access_tok    # noqa: E402

settings.SECRET_KEY = "test-secret-key-that-is-long-enough-for-hs256"
ALICE = "11111111-1111-4111-8111-111111111111"
BOB = "22222222-2222-4222-8222-222222222222"

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32


class FakeConn:
    def __init__(self, users):
        self.users = users

    async def fetchrow(self, sql, *args):
        sql = " ".join(sql.split())
        if sql.startswith("UPDATE users SET name"):
            name, uid = args
            if uid not in self.users:
                return None
            self.users[uid]["name"] = name
            return dict(self.users[uid])
        if sql.startswith("UPDATE users SET avatar_url"):
            url, uid = args
            if uid not in self.users:
                return None
            self.users[uid]["avatar_url"] = url
            return dict(self.users[uid])
        raise AssertionError("unexpected SQL: " + sql)


class FakePool:
    def __init__(self, users):
        self.users = users

    def acquire(self):
        users = self.users

        class Ctx:
            async def __aenter__(self):
                return FakeConn(users)

            async def __aexit__(self, *a):
                return False
        return Ctx()


@pytest.fixture
def api(tmp_path, monkeypatch):
    users = {uid: {"id": uid, "name": n, "email": f"{n.lower()}@x.com", "avatar_url": None, "created_at": "2026-01-01T00:00:00Z"}
             for uid, n in ((ALICE, "Alice"), (BOB, "Bob"))}
    pool = FakePool(users)

    async def fake_get_pool():
        return pool
    monkeypatch.setattr(auth_mod, "get_pool", fake_get_pool)
    monkeypatch.setattr(settings, "AVATAR_FOLDER", str(tmp_path / "avatars"))
    monkeypatch.setattr(settings, "RATE_PROFILE_PER_HOUR", 50)
    monkeypatch.setattr(ratelimit, "_limiter", ratelimit.RateLimiter())
    app = FastAPI()
    app.include_router(auth_mod.router, prefix="/api/auth")
    client = TestClient(app)
    client.users, client.dir = users, tmp_path / "avatars"
    return client


def auth(uid=ALICE):
    return {"Authorization": f"Bearer {create_access_tok(uid)}"}


def upload(api, data, name="me.png", ctype="image/png", uid=ALICE):
    return api.post("/api/auth/me/avatar", headers=auth(uid), files={"file": (name, data, ctype)})


# ── name ──
def test_update_name_trims_and_collapses_spaces(api):
    r = api.patch("/api/auth/me", headers=auth(), json={"name": "  Ada   Lovelace  "})
    assert r.status_code == 200 and r.json()["name"] == "Ada Lovelace"
    assert api.users[ALICE]["name"] == "Ada Lovelace" and api.users[BOB]["name"] == "Bob"


def test_update_name_validation_and_login(api):
    assert api.patch("/api/auth/me", headers=auth(), json={"name": " a "}).status_code == 422
    assert api.patch("/api/auth/me", headers=auth(), json={"name": "x" * 101}).status_code == 422
    assert api.patch("/api/auth/me", json={"name": "Ada"}).status_code == 401


# ── picture ──
@pytest.mark.parametrize("data,ctype,ext", [(PNG, "image/png", "png"), (JPG, "image/jpeg", "jpg"), (WEBP, "image/webp", "webp")])
def test_upload_and_serve_each_format(api, data, ctype, ext):
    r = upload(api, data, name=f"me.{ext}", ctype=ctype)
    assert r.status_code == 200
    assert r.json()["avatar_url"].startswith(f"/api/auth/avatar/{ALICE}?v=")
    got = api.get(f"/api/auth/avatar/{ALICE}")
    assert got.status_code == 200 and got.content == data and got.headers["content-type"] == ctype
    assert got.headers["x-content-type-options"] == "nosniff"


def test_a_new_picture_replaces_the_old_one(api):
    upload(api, PNG)
    upload(api, JPG, name="me.jpg", ctype="image/jpeg")
    assert sorted(p.name for p in api.dir.iterdir()) == [f"{ALICE}.jpg"]
    assert api.get(f"/api/auth/avatar/{ALICE}").content == JPG


def test_the_file_is_judged_by_its_bytes_not_its_name_or_claimed_type(api):
    r = upload(api, b"<script>alert(1)</script>", name="evil.png", ctype="image/png")
    assert r.status_code == 400 and "PNG, JPEG or WebP" in r.json()["detail"]
    assert upload(api, b"", name="empty.png").status_code == 400
    assert upload(api, b"GIF89a" + b"\x00" * 20, name="a.gif", ctype="image/gif").status_code == 400
    assert not api.dir.exists() or not list(api.dir.iterdir())          # nothing was stored


def test_too_large_is_refused(api, monkeypatch):
    monkeypatch.setattr(settings, "MAX_AVATAR_KB", 1)
    assert upload(api, PNG + b"\x00" * 2000).status_code == 413
    assert upload(api, PNG).status_code == 200                           # small enough


def test_remove_picture(api):
    upload(api, PNG)
    r = api.delete("/api/auth/me/avatar", headers=auth())
    assert r.status_code == 200 and r.json()["avatar_url"] is None
    assert api.get(f"/api/auth/avatar/{ALICE}").status_code == 404
    assert api.delete("/api/auth/me/avatar").status_code == 401


def test_users_only_ever_touch_their_own_picture(api):
    upload(api, PNG, uid=ALICE)
    upload(api, JPG, name="b.jpg", ctype="image/jpeg", uid=BOB)
    api.delete("/api/auth/me/avatar", headers=auth(BOB))
    assert api.get(f"/api/auth/avatar/{ALICE}").content == PNG
    assert api.get(f"/api/auth/avatar/{BOB}").status_code == 404


def test_avatar_path_cannot_escape_the_folder(api):
    for bad in ("not-a-uuid", "..%2F..%2Fetc%2Fpasswd", "11111111-1111-4111-8111-11111111111", "%2e%2e"):
        assert api.get(f"/api/auth/avatar/{bad}").status_code in (404, 422), bad
    assert api.get(f"/api/auth/avatar/{BOB}").status_code == 404           # valid id, no picture


def test_changes_are_rate_limited(api, monkeypatch):
    monkeypatch.setattr(settings, "RATE_PROFILE_PER_HOUR", 2)
    assert api.patch("/api/auth/me", headers=auth(), json={"name": "Ada"}).status_code == 200
    assert api.patch("/api/auth/me", headers=auth(), json={"name": "Bea"}).status_code == 200
    r = api.patch("/api/auth/me", headers=auth(), json={"name": "Cyd"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert api.patch("/api/auth/me", headers=auth(BOB), json={"name": "Dan"}).status_code == 200   # per user