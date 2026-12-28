"""Supabase JWT verification. Teachers may rehearse anonymously; school data needs a signed-in user."""

from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header, HTTPException, status

from classact.deps import Container, get_container


@dataclass(frozen=True)
class User:
    id: str
    email: str | None
    role: str  # teacher | principal (from app_metadata.role)


def _decode(token: str, secret: str) -> dict[str, Any]:
    claims: dict[str, Any] = jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")
    return claims


async def optional_user(
    container: Annotated[Container, Depends(get_container)],
    authorization: Annotated[str | None, Header()] = None,
) -> User | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    secret = container.settings.supabase_jwt_secret.get_secret_value()
    if not secret:
        return None
    try:
        claims = _decode(authorization.split(" ", 1)[1], secret)
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"invalid token: {e}") from e
    role = (claims.get("app_metadata") or {}).get("role", "teacher")
    return User(id=str(claims["sub"]), email=claims.get("email"), role=str(role))


async def require_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "sign in required")
    return user


async def require_principal(user: Annotated[User, Depends(require_user)]) -> User:
    if user.role != "principal":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "principal role required")
    return user
