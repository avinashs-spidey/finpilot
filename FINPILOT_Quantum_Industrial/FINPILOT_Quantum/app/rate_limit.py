import os
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request


class SlidingWindowLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client IP and bucket."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please retry shortly.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def enforce_rate_limit(request: Request, bucket: str, default_limit: int, env_var: str) -> None:
    """Apply sliding-window limit per client IP when rate limiting is enabled."""
    if os.getenv("DISABLE_RATE_LIMIT", "").lower() in {"1", "true", "yes"}:
        return
    try:
        limit = int(os.getenv(env_var, str(default_limit)))
    except ValueError:
        limit = default_limit
    client_host = request.client.host if request.client else "unknown"
    limiter.check(f"{bucket}:{client_host}", limit=limit, window_seconds=60)
