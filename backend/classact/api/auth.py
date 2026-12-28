"""Supabase JWT verification. Teachers may rehearse anonymously; school data needs a signed-in user.

Supports both Supabase signing schemes: the legacy shared secret (HS256) and the newer asymmetric
signing keys (ES256/RS256), verified against the project's published JWKS."""

import asyncio
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header, HTTPException, status

from classact.config import Settings
from classact.deps import Container, get_container

ASYMMETRIC = ("ES256", "RS256")


@dataclass(frozen=True)
class User:
    id: str
    email: str | None
    role: str  # teacher | principal (from app_metadata.role)
    # The caller's verified access token, so reads can run as them under Row Level Security.
    token: str = field(default="", repr=False)


@lru_cache(maxsize=4)
def jwks_client(supabase_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json", lifespan=3600)


async def decode_token(token: str, settings: Settings) -> dict[str, Any] | None:
    """Claims for a valid token; None when this deployment has no way to verify tokens.
    Raises jwt.PyJWTError for a token that is present but invalid."""
    alg = jwt.get_unverified_header(token).get("alg")
    if alg == "HS256":
        secret = settings.supabase_jwt_secret.get_secret_value()
        if not secret:
            return None
        key: Any = secret
    elif alg in ASYMMETRIC:
        if not settings.supabase_url:
            return None
        signing = await asyncio.to_thread(jwks_client(settings.supabase_url).get_signing_key_from_jwt, token)
        key = signing.key
    else:
        raise jwt.InvalidAlgorithmError(f"unsupported alg {alg}")
    claims: dict[str, Any] = jwt.decode(token, key, algorithms=[alg], audience="authenticated")
    return claims


async def optional_user(
    container: Annotated[Container, Depends(get_container)],
    authorization: Annotated[str | None, Header()] = None,
) -> User | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        claims = await decode_token(authorization.split(" ", 1)[1], container.settings)
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"invalid token: {e}") from e
    if claims is None:
        return None
    role = (claims.get("app_metadata") or {}).get("role", "teacher")
    token = authorization.split(" ", 1)[1]
    return User(id=str(claims["sub"]), email=claims.get("email"), role=str(role), token=token)


async def require_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "sign in required")
    return user


async def require_principal(user: Annotated[User, Depends(require_user)]) -> User:
    if user.role != "principal":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "principal role required")
    return user
