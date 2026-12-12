"""FastAPI dependencies for authentication, authorization, and rate limiting."""

from typing import Optional

from fastapi import Depends, Header, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import (
    SlidingWindowRateLimiter,
    verify_dashboard_credentials,
    verify_device_token,
)
from app.database import get_db
from app.models.device import Device

_rate_limiter = SlidingWindowRateLimiter(
    max_requests_per_minute=get_settings().RATE_LIMIT_REQUESTS_PER_MINUTE
)


def rate_limit_guard(request: Request) -> None:
    """Enforce per-IP sliding-window rate limit."""
    client_ip = request.client.host if request.client else "unknown"
    _rate_limiter.check(client_ip)


def extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def require_dashboard_auth(
    authorization: Optional[str] = Header(default=None),
    x_dashboard_key: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> str:
    """Authenticate dashboard users via Bearer token or X-Dashboard-Key."""
    bearer = extract_bearer(authorization) or token
    user = verify_dashboard_credentials(bearer, x_dashboard_key)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing dashboard authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def authenticate_device(
    device_id: str,
    db: Session,
    raw_token: Optional[str],
) -> Device:
    """Validate device existence and HMAC-hashed API token."""
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing device API token.",
        )
    device = db.query(Device).filter(Device.device_id == device_id).first()
    if not device or not verify_device_token(raw_token, device.api_token_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid device credentials.",
        )
    return device


def require_device_auth(
    device_id: str,
    authorization: Optional[str] = Header(default=None),
    x_device_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Device:
    """FastAPI dependency authenticating an ESP32/simulator HTTP call."""
    raw_token = x_device_token or extract_bearer(authorization)
    return authenticate_device(device_id=device_id, db=db, raw_token=raw_token)
