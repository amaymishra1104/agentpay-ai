"""
Session & Persona Token Routes.

Customers in this application are demo personas defined in data/customers.json and
selected from the UI switcher (no passwords or external IdP). The issued HMAC session
token proves which persona was selected and is what the backend uses to authorise
every subsequent API and agent action.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.auth_service import (
    auth_token_rate_limiter,
    create_session_token,
    get_authenticated_customer_id,
    is_valid_demo_customer,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class SessionTokenRequest(BaseModel):
    customer_id: str = Field(min_length=1, description="Demo persona customer identifier")


class SessionTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    customer_id: str
    expires_in: int


class CustomerIdentityResponse(BaseModel):
    customer_id: str
    authenticated: bool = True


def _extract_client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@router.post("/session", response_model=SessionTokenResponse)
@router.post("/token", response_model=SessionTokenResponse)
def create_session_token_endpoint(
    req: SessionTokenRequest,
    request: Request,
) -> SessionTokenResponse:
    """
    Validate that the requested customer_id is a known demo persona in data/customers.json
    and issue an HMAC-signed session token for that persona.

    Protected by a single-instance in-memory per-IP rate limiter. The resulting token
    proves which demo persona was selected and is used by the backend to authorise
    every protected action.
    """
    client_ip = _extract_client_ip(request)
    allowed, retry_after = auth_token_rate_limiter.check_and_record(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many session token requests. Please retry shortly.",
            headers={"Retry-After": str(retry_after)},
        )

    customer_id = req.customer_id.strip()
    if not is_valid_demo_customer(customer_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Unknown demo persona '{customer_id}'.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    settings = get_settings()
    token = create_session_token(
        customer_id=customer_id,
        expires_in_seconds=settings.session_expiry_seconds,
    )
    return SessionTokenResponse(
        access_token=token,
        token_type="bearer",
        customer_id=customer_id,
        expires_in=settings.session_expiry_seconds,
    )


@router.get("/me", response_model=CustomerIdentityResponse)
def get_current_user_endpoint(
    customer_id: str = Depends(get_authenticated_customer_id),
) -> CustomerIdentityResponse:
    """
    Return the server-authoritative demo persona identity decoded from the session token.
    """
    return CustomerIdentityResponse(
        customer_id=customer_id,
        authenticated=True,
    )
