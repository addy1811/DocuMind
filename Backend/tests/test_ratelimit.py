"""Offline rate-limit tests.  Run from Backend/:  python -m pytest tests -q"""
import asyncio
import os
import sys

import pytest
from fastapi import HTTPException

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings                                       # noqa: E402
from utils import ratelimit                                       # noqa: E402
from utils.ratelimit import RateLimiter, rate_limit               # noqa: E402


@pytest.fixture(autouse=True)
def fresh_limiter(monkeypatch):
    monkeypatch.setattr(ratelimit, "_limiter", RateLimiter())


def call(dep, user):
    return asyncio.run(dep(user_id=user))


def test_blocks_after_limit_with_429_and_retry_after():
    dep = rate_limit("t", lambda: [(3, 60, "questions")])
    for _ in range(3):
        assert call(dep, "u1") == "u1"
    with pytest.raises(HTTPException) as e:
        call(dep, "u1")
    assert e.value.status_code == 429
    assert int(e.value.headers["Retry-After"]) >= 1
    assert "questions" in e.value.detail


def test_each_user_has_their_own_budget():
    dep = rate_limit("t", lambda: [(1, 60, "questions")])
    call(dep, "u1")
    assert call(dep, "u2") == "u2"
    with pytest.raises(HTTPException):
        call(dep, "u1")


def test_window_expires(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    dep = rate_limit("t", lambda: [(2, 60, "questions")])
    call(dep, "u1"); call(dep, "u1")
    with pytest.raises(HTTPException):
        call(dep, "u1")
    now[0] += 61
    assert call(dep, "u1") == "u1"


def test_rejected_request_uses_up_no_other_window():
    # 5/min and 2/day: after the day limit trips, the minute window must not have been charged
    dep = rate_limit("t", lambda: [(5, 60, "questions"), (2, 86400, "questions today")])
    call(dep, "u1"); call(dep, "u1")
    for _ in range(3):
        with pytest.raises(HTTPException) as e:
            call(dep, "u1")
        assert "today" in e.value.detail
    assert len(ratelimit._limiter._hits[("t", 60, "u1")]) == 2


def test_zero_turns_a_rule_off():
    dep = rate_limit("t", lambda: [(0, 60, "questions")])
    for _ in range(50):
        assert call(dep, "u1") == "u1"


def test_default_settings_are_sane():
    assert settings.RATE_ASK_PER_MIN > 0 and settings.RATE_ASK_PER_DAY >= settings.RATE_ASK_PER_MIN
    assert settings.RATE_UPLOAD_PER_HOUR > 0