"""Security helpers: HMAC device token hashing, dashboard auth, and rate limiting."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import HTTPException, status

from app.config import get_settings


def generate_device_token() -> str:
    """Generate a high-entropy device API token."""
    return f"ahr_dev_{secrets.token_urlsafe(32)}"


def hash_device_token(raw_token: str) -> str:
    """Compute keyed HMAC-SHA256 hash of a raw device API token."""
    settings = get_settings()
    key = settings.DEVICE_AUTH_SECRET.encode("utf-8")
    return hmac.new(key, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_device_token(raw_token: str, stored_hash: str) -> bool:
    """Constant-time verification of a device API token against stored hash."""
    if not raw_token or not stored_hash:
        return False
    expected = hash_device_token(raw_token)
    return hmac.compare_digest(expected, stored_hash)


def create_dashboard_token(username: str) -> str:
    """Create an HMAC-SHA256 signed session token for the dashboard UI."""
    settings = get_settings()
    exp = int(time.time()) + (settings.AUTH_TOKEN_EXPIRE_HOURS * 3600)
    payload = {"sub": username, "exp": exp}
    payload_b64 = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).decode("utf-8").rstrip("=")
    sig = hmac.new(
        settings.DEVICE_AUTH_SECRET.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload_b64}.{sig}"


def verify_dashboard_token(token: str) -> Optional[str]:
    """Verify dashboard bearer token signature and expiration. Returns username or None."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig = token.split(".", 1)
        settings = get_settings()
        expected_sig = hmac.new(
            settings.DEVICE_AUTH_SECRET.encode("utf-8"),
            payload_b64.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return str(payload.get("sub"))
    except Exception:
        return None


def verify_dashboard_credentials(bearer_token: Optional[str], api_key: Optional[str]) -> Optional[str]:
    """Validate either a signed dashboard bearer token or configured DASHBOARD_API_KEY."""
    settings = get_settings()
    if bearer_token:
        user = verify_dashboard_token(bearer_token)
        if user:
            return user
    if api_key and settings.DASHBOARD_API_KEY:
        if hmac.compare_digest(api_key, settings.DASHBOARD_API_KEY):
            return "api_key_client"
    return None


class SlidingWindowRateLimiter:
    """Simple in-memory sliding-window rate limiter per client key."""

    def __init__(self, max_requests_per_minute: int = 120) -> None:
        self.max_requests = max_requests_per_minute
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        bucket = self._buckets[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please slow down requests.",
            )
        bucket.append(now)
