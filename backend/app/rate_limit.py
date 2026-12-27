"""Thread-safe in-memory sliding-window rate limiter with bounded bucket eviction.

For multi-replica deployments, swap this backend for Redis using the same interface.
Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self, max_buckets: int = 10_000) -> None:
        self._lock = threading.Lock()
        self._max_buckets = max_buckets
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._last_prune = time.monotonic()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._last_prune = time.monotonic()

    def _prune_stale(self, now: float, window_seconds: float) -> None:
        cutoff = now - window_seconds
        stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
        for k in stale_keys:
            del self._buckets[k]
        # Hard cap safeguard against high-cardinality IP/path floods.
        if len(self._buckets) > self._max_buckets:
            overflow = len(self._buckets) - self._max_buckets
            for k in list(self._buckets.keys())[:overflow]:
                del self._buckets[k]
        self._last_prune = now

    def check(self, key: str, *, limit: int, window_seconds: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if now - self._last_prune >= window_seconds or len(self._buckets) >= self._max_buckets:
                self._prune_stale(now, window_seconds)
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0


_limiter = SlidingWindowRateLimiter()


def get_rate_limiter() -> SlidingWindowRateLimiter:
    return _limiter


def _client_key(request: Request, scope: str) -> str:
    settings = get_settings()
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    else:
        # Do not trust spoofable X-Forwarded-For unless deployed behind a trusted proxy.
        ip = request.client.host if request.client else "unknown"
    return f"{scope}:{ip}"


def enforce_rate_limit(request: Request, scope: str) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    limits = {
        "auth": settings.rate_limit_auth_per_min,
        "upload": settings.rate_limit_upload_per_min,
        "heavy": settings.rate_limit_heavy_per_min,
        "default": settings.rate_limit_default_per_min,
    }
    limit = limits.get(scope, settings.rate_limit_default_per_min)
    allowed, retry_after = _limiter.check(_client_key(request, scope), limit=limit, window_seconds=60.0)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for {scope} operations. Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )
