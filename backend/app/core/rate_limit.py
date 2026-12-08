"""Lightweight sliding-window in-memory rate limiter for auth and upload endpoints."""

import time
from collections import defaultdict, deque

from fastapi import Depends, Request

from app.config.settings import Settings, get_settings
from app.core.exceptions import RateLimitExceededError


class SlidingWindowRateLimiter:
    """Per-key sliding-window request counter."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, *, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            raise RateLimitExceededError(
                f"Rate limit exceeded: max {max_requests} requests per {window_seconds}s"
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit(bucket_name: str, *, max_requests: int, window_seconds: int):
    """Return a FastAPI dependency enforcing a per-IP sliding-window rate limit."""

    def _enforce(request: Request, settings: Settings = Depends(get_settings)) -> None:
        if not settings.rate_limit_enabled:
            return
        client_ip = request.client.host if request.client else "unknown"
        rate_limiter.check(
            f"{bucket_name}:{client_ip}",
            max_requests=max_requests,
            window_seconds=window_seconds,
        )

    return _enforce
