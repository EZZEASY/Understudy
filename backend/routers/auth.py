"""Cognito JWT verification dependency."""

from __future__ import annotations

from typing import Optional

import httpx
from fastapi import Depends, HTTPException, Request
from jose import JWTError, jwt

from backend.config import settings

_jwks_cache: Optional[dict] = None

# ── Dev mode: skip auth ─────────────────────────────────────────────

_DEV_USER = {"sub": "dev-user-001", "username": "dev-user"}


async def get_current_user(request: Request) -> dict:
    """FastAPI dependency: extract and verify Cognito JWT from Authorization header."""
    if settings.dev_mode:
        return _DEV_USER

    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = auth[7:]
    return _decode_token(token)


async def get_user_id(user: dict = Depends(get_current_user)) -> str:
    """Extract user ID (sub) from verified token."""
    return user.get("sub", user.get("username", "anonymous"))


# ── Production: Cognito JWT ─────────────────────────────────────────

def _get_jwks() -> dict:
    global _jwks_cache
    if _jwks_cache is None:
        url = (
            f"https://cognito-idp.{settings.cognito_region}.amazonaws.com/"
            f"{settings.cognito_user_pool_id}/.well-known/jwks.json"
        )
        resp = httpx.get(url, timeout=10)
        resp.raise_for_status()
        _jwks_cache = resp.json()
    return _jwks_cache


def _decode_token(token: str) -> dict:
    jwks = _get_jwks()
    headers = jwt.get_unverified_headers(token)
    kid = headers.get("kid")

    key = None
    for k in jwks.get("keys", []):
        if k["kid"] == kid:
            key = k
            break

    if not key:
        raise HTTPException(status_code=401, detail="Invalid token key ID")

    try:
        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=None,
            options={"verify_aud": False},
        )
        return payload
    except JWTError as e:
        raise HTTPException(status_code=401, detail=f"Token validation failed: {e}")
