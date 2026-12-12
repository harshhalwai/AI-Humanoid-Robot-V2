"""Dashboard authentication routes."""

import hmac

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import get_settings
from app.core.security import create_dashboard_token
from app.dependencies import rate_limit_guard, require_dashboard_auth
from app.schemas.conversation import AuthLoginRequest, AuthLoginResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=AuthLoginResponse, dependencies=[Depends(rate_limit_guard)])
def login(payload: AuthLoginRequest) -> AuthLoginResponse:
    """Authenticate dashboard operator and issue a signed bearer token."""
    settings = get_settings()
    user_ok = hmac.compare_digest(payload.username, settings.ADMIN_USERNAME)
    pass_ok = hmac.compare_digest(payload.password, settings.ADMIN_PASSWORD)
    if not (user_ok and pass_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
        )
    token = create_dashboard_token(payload.username)
    return AuthLoginResponse(
        access_token=token,
        username=payload.username,
        expires_in_hours=settings.AUTH_TOKEN_EXPIRE_HOURS,
    )


@router.get("/me")
def get_current_user(user: str = Depends(require_dashboard_auth)) -> dict[str, str]:
    """Verify active dashboard token and return operator identity."""
    return {"username": user, "status": "authenticated"}
