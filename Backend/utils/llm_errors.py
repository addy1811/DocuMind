"""
Turn Claude API failures into the right HTTP answer for YOUR users.

Why this exists: the SDK already retries 429 / 5xx a few times (see utils/llm.py: max_retries=4).
When it still fails, the route must not
  - answer "500 + the raw exception text" (leaks internals, tells the user nothing useful), or
  - treat "the AI is busy" and "our code has a bug" as the same thing.
Each class of failure gets a status code the frontend can act on, a calm message, and a log line for us.
"""
import logging

import anthropic
from fastapi import HTTPException

log = logging.getLogger("documind.llm")


def to_http_error(exc: Exception, request_id: str = "") -> HTTPException:
    """Map any exception raised while answering a question to an HTTPException."""
    ref = f" (ref {request_id})" if request_id else ""

    # order matters: APITimeoutError is a kind of APIConnectionError
    if isinstance(exc, anthropic.RateLimitError):
        wait = _retry_after(exc)
        headers = {"Retry-After": str(wait)} if wait else None
        log.warning("claude rate limited request=%s retry_after=%s", request_id, wait)
        return HTTPException(429, f"The AI service is busy right now. Please try again in a moment.{ref}", headers=headers)

    if isinstance(exc, anthropic.APITimeoutError):
        log.warning("claude timeout request=%s", request_id)
        return HTTPException(504, f"The AI service took too long to answer. Please try again.{ref}")

    if isinstance(exc, anthropic.APIConnectionError):
        log.warning("claude unreachable request=%s", request_id)
        return HTTPException(503, f"We could not reach the AI service. Please try again shortly.{ref}")

    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        # our configuration is wrong, not the user's request: say nothing about keys, fix it from the logs
        log.error("claude rejected our credentials request=%s status=%s", request_id, exc.status_code)
        return HTTPException(502, f"The AI service is not available right now.{ref}")

    if isinstance(exc, anthropic.APIStatusError):
        log.error("claude error request=%s status=%s", request_id, exc.status_code)
        if exc.status_code in (429, 500, 502, 503, 504, 529):      # 529 = overloaded
            return HTTPException(503, f"The AI service is temporarily unavailable. Please try again shortly.{ref}")
        return HTTPException(502, f"The AI service could not process this request.{ref}")

    log.exception("unexpected error while answering request=%s", request_id)
    return HTTPException(500, f"Something went wrong while generating the answer.{ref}")


def _retry_after(exc: anthropic.RateLimitError) -> int | None:
    try:
        return max(1, int(float(exc.response.headers.get("retry-after", ""))))
    except (ValueError, TypeError, AttributeError):
        return None