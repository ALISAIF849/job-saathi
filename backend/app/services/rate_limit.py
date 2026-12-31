"""Small in-memory rate limiter and daily spending budgets.

Counts are per server process, which is fine for one instance. Behind several
instances, move this to Redis or the reverse proxy.
"""

import hmac
import threading
import time
from collections import deque
from typing import Dict

from fastapi import Depends, HTTPException, Request

from app import config
from app.services.auth import verified_user

LONGEST_WINDOW = 86400
SWEEP_AT = 5000  # keys held before stale ones are dropped

_hits: Dict[str, deque] = {}
_lock = threading.Lock()


def _recent(key: str, window_seconds: int, current: float) -> deque:
    hits = _hits.get(key)
    if hits is None:
        if len(_hits) >= SWEEP_AT:
            for stale in [k for k, v in _hits.items() if not v or v[-1] <= current - LONGEST_WINDOW]:
                del _hits[stale]
        hits = _hits[key] = deque()
    while hits and hits[0] <= current - window_seconds:
        hits.popleft()
    return hits


def check(key: str, limit: int, window_seconds: int, record: bool = True):
    """Raise 429 if key already has `limit` hits inside the window; otherwise count this one (unless record=False)."""
    current = time.time()
    with _lock:
        hits = _recent(key, window_seconds, current)
        if len(hits) >= limit:
            wait = int(hits[0] + window_seconds - current) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests. Try again in {max(wait // 60, 1)} minute(s).",
                headers={"Retry-After": str(wait)},
            )
        if record:
            hits.append(current)
        elif not hits:
            del _hits[key]


def record(key: str):
    """Count one hit for key without checking a limit (used for failures only)."""
    with _lock:
        _recent(key, LONGEST_WINDOW, time.time()).append(time.time())


def spend(name: str, limit: int, amount: int = 1) -> bool:
    """A shared daily budget (for paid services). False when today's budget is used up. 0 or less means unlimited."""
    if limit <= 0:
        return True
    current = time.time()
    with _lock:
        hits = _recent(f"budget:{name}", LONGEST_WINDOW, current)
        if len(hits) + amount > limit:
            return False
        hits.extend([current] * amount)
        return True


def reset():
    with _lock:
        _hits.clear()


def client_address(request: Request) -> str:
    """The visitor's address. The frontend's X-Client-IP is believed only when it proves itself with the internal key."""
    forwarded = request.headers.get("x-client-ip", "").strip()[:64]
    key = request.headers.get("x-internal-key", "")
    if forwarded and config.INTERNAL_API_KEY and hmac.compare_digest(key, config.INTERNAL_API_KEY):
        return forwarded
    return request.client.host if request.client else "unknown"


def per_user(name: str, limit: int, window_seconds: int):
    """Dependency: limit a signed-in user's calls to one group of endpoints."""
    def dependency(user: Dict = Depends(verified_user)) -> Dict:
        check(f"{name}:{user['id']}", limit, window_seconds)
        return user
    return dependency


def per_ip(name: str, limit: int, window_seconds: int):
    """Dependency: limit calls from one address (used before sign-in)."""
    def dependency(request: Request):
        check(f"{name}:{client_address(request)}", limit, window_seconds)
    return dependency
