"""
Per-user rate limiting for the routes that cost money (/ask, /upload).

In-memory sliding window, so it needs the single-worker setup this app already requires
(Chroma + the answer cache live in the process too). If you ever run several workers,
move the counters to Redis.

Usage:  user_id: str = Depends(ask_limit)      # also checks the login token
"""
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import Depends, HTTPException

from config import settings
from utils.jwt_utils import get_user_id


class RateLimiter:
    def __init__(self):
        self._hits: dict[tuple, deque] = defaultdict(deque)
        self._calls = 0

    def wait_needed(self, key: tuple, limit: int, window: int) -> int:
        """Seconds until one more hit is allowed (0 = allowed now). Does not record."""
        q = self._hits[key]
        now = time.monotonic()
        while q and now - q[0] >= window:
            q.popleft()
        if len(q) >= limit:
            return int(window - (now - q[0])) + 1
        return 0

    def record(self, key: tuple) -> None:
        self._hits[key].append(time.monotonic())
        self._calls += 1
        if self._calls % 1000 == 0:                       # drop users with no recent hits
            for k in [k for k, q in self._hits.items() if not q]:
                del self._hits[k]


_limiter = RateLimiter()


def _human(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} seconds"
    if seconds < 5400:
        return f"{round(seconds / 60)} minutes"
    return f"{round(seconds / 3600)} hours"


def rate_limit(scope: str, rules: Callable[[], list[tuple[int, int, str]]]):
    """rules() -> [(max_hits, window_seconds, what)]. A max of 0 turns that rule off."""

    async def dependency(user_id: str = Depends(get_user_id)) -> str:
        active = [(n, w, what) for n, w, what in rules() if n > 0]
        # check every window first, so a rejected request uses up none of them
        for n, w, what in active:
            wait = _limiter.wait_needed((scope, w, user_id), n, w)
            if wait:
                raise HTTPException(
                    status_code=429,
                    detail=f"Too many {what}. Please try again in {_human(wait)}.",
                    headers={"Retry-After": str(wait)},
                )
        for _, w, _ in active:
            _limiter.record((scope, w, user_id))
        return user_id

    return dependency


ask_limit = rate_limit("ask", lambda: [
    (settings.RATE_ASK_PER_MIN, 60, "questions"),
    (settings.RATE_ASK_PER_DAY, 86400, "questions today"),
])

upload_limit = rate_limit("upload", lambda: [
    (settings.RATE_UPLOAD_PER_HOUR, 3600, "uploads"),
])

profile_limit = rate_limit("profile", lambda: [
    (settings.RATE_PROFILE_PER_HOUR, 3600, "profile changes"),
])