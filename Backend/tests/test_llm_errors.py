"""Offline tests: Claude failures become the right HTTP answer, and the log never contains user text."""
import os
import sys
import time
import types

import anthropic
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.llm_errors import to_http_error          # noqa: E402
from utils.observability import build_record        # noqa: E402


def _resp(status, headers=None):
    return httpx.Response(status, request=httpx.Request("POST", "https://api.example"), headers=headers or {})


def test_rate_limit_is_429_with_retry_after():
    e = to_http_error(anthropic.RateLimitError("slow down", response=_resp(429, {"retry-after": "7"}), body=None), "abc")
    assert e.status_code == 429 and e.headers["Retry-After"] == "7" and "abc" in e.detail


def test_timeout_and_connection_are_different_codes():
    req = httpx.Request("POST", "https://api.example")
    assert to_http_error(anthropic.APITimeoutError(request=req)).status_code == 504
    assert to_http_error(anthropic.APIConnectionError(request=req)).status_code == 503


def test_bad_credentials_never_reach_the_user():
    e = to_http_error(anthropic.AuthenticationError("invalid x-api-key sk-secret", response=_resp(401), body=None))
    assert e.status_code == 502 and "sk-" not in e.detail and "key" not in e.detail.lower()


def test_overloaded_is_503_other_4xx_is_502():
    assert to_http_error(anthropic.APIStatusError("overloaded", response=_resp(529), body=None)).status_code == 503
    assert to_http_error(anthropic.BadRequestError("bad", response=_resp(400), body=None)).status_code == 502


def test_our_own_bugs_are_500_and_do_not_leak_text():
    e = to_http_error(KeyError("password_hash"), "r1")
    assert e.status_code == 500 and "password_hash" not in e.detail


def test_log_record_has_numbers_but_no_user_text():
    r = types.SimpleNamespace(route="simple", model="m", cached=False, blocked=False, escalated=True, steps=2,
                              tools_used=["submit_answer"], guard_retries=0, confidence="high", answer="SECRET ANSWER",
                              usage={"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 8, "cache_write_tokens": 0, "cost_usd": 0.001})
    rec = build_record(request_id="r1", doc_id="d" * 36, user_id="u" * 36, started=time.perf_counter() - 0.25, result=r)
    assert rec["latency_ms"] >= 250 and rec["tokens_in"] == 10 and rec["escalated"] is True
    assert "SECRET" not in str(rec) and rec["user"] == "uuuuuuuu"