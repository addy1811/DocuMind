"""Offline auth tests: no database, no network.  Run from Backend/:  python -m pytest tests -q"""
import os
import sys
from datetime import datetime

import jwt
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings                                          # noqa: E402
from utils.auth_schemas import RegisterRequest, TokenResponse, UserOut  # noqa: E402
from utils.jwt_utils import create_access_tok, decode_access_tok     # noqa: E402

settings.SECRET_KEY = "test-secret-key-that-is-long-enough-for-hs256"


def test_token_roundtrip():
    assert decode_access_tok(create_access_tok("user-1")) == "user-1"


def test_tampered_token_rejected():
    tok = create_access_tok("user-1")
    with pytest.raises(HTTPException) as e:
        decode_access_tok(tok[:-2] + ("aa" if tok[-2:] != "aa" else "bb"))
    assert e.value.status_code == 401


def test_wrong_secret_rejected():
    forged = jwt.encode({"sub": "user-1"}, "another-secret-another-secret-123456", algorithm="HS256")
    with pytest.raises(HTTPException) as e:
        decode_access_tok(forged)
    assert e.value.status_code == 401


def test_expired_token_gives_401_not_500():
    old = settings.JWT_EXP_MIN
    settings.JWT_EXP_MIN = -1
    try:
        tok = create_access_tok("user-1")
    finally:
        settings.JWT_EXP_MIN = old
    with pytest.raises(HTTPException) as e:
        decode_access_tok(tok)
    assert e.value.status_code == 401 and "expired" in e.value.detail.lower()


def test_token_without_subject_rejected():
    tok = jwt.encode({"foo": "bar"}, settings.SECRET_KEY, algorithm=settings.JWT_ALGO)
    with pytest.raises(HTTPException) as e:
        decode_access_tok(tok)
    assert e.value.status_code == 401


def test_password_rules_enforced():
    with pytest.raises(ValidationError):
        RegisterRequest(name="Adi", email="a@b.com", password="short")
    with pytest.raises(ValidationError):
        RegisterRequest(name="A", email="a@b.com", password="longenough1")
    assert RegisterRequest(name="Adi", email="a@b.com", password="longenough1").name == "Adi"


def test_token_response_uses_access_token_field():
    u = UserOut(id="1", name="Adi", email="a@b.com", created_at=datetime.now())
    assert TokenResponse(access_token="x", user=u).access_token == "x"