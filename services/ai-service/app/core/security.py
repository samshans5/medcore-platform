from dataclasses import dataclass
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from app.core.config import settings

bearer_scheme = HTTPBearer(auto_error=True)


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: str
    email: str
    role: str
    tenant_id: str | None
    branch_ids: list[str]
    raw_token: str


def get_current_principal(
    creds: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> AuthenticatedPrincipal:
    token = creds.credentials
    try:
        payload = jwt.decode(
            token,
            settings.jwt_public_key,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid RS256 token signature or claims.",
        ) from exc

    return AuthenticatedPrincipal(
        user_id=str(payload["sub"]),
        email=payload.get("email", ""),
        role=payload.get("role", ""),
        tenant_id=payload.get("tenant_id"),
        branch_ids=payload.get("branch_ids", []),
        raw_token=token,
    )