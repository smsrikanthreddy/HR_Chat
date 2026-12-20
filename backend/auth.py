"""Supabase Auth integration and FastAPI route protection."""

import os
from functools import lru_cache
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, create_client

from backend.schemas import AuthResponse, AuthenticatedUser

bearer_scheme = HTTPBearer(auto_error=False)


def _get_supabase_key() -> str | None:
    """Return the configured Supabase publishable or anon key."""
    return (
        os.getenv("SUPABASE_KEY")
        or os.getenv("SUPABASE_PUBLISHABLE_KEY")
        or os.getenv("SUPABASE_ANON_KEY")
    )


def is_auth_configured() -> bool:
    """Return True when SUPABASE_URL and a Supabase publishable/anon key are set."""
    return bool(os.getenv("SUPABASE_URL") and _get_supabase_key())


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    """Create and cache a Supabase client using the publishable/anon key."""
    url = os.getenv("SUPABASE_URL")
    key = _get_supabase_key()
    if not url or not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Supabase Auth is not configured "
                "(set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY or SUPABASE_KEY in .env)."
            ),
        )
    return create_client(url, key)


def _extract_claims_dict(raw: Any) -> dict[str, Any]:
    """Normalize get_claims() output across supabase-py versions."""
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw.get("claims", raw)
    claims_attr = getattr(raw, "claims", None)
    if isinstance(claims_attr, dict):
        return claims_attr
    if hasattr(raw, "model_dump"):
        dumped = raw.model_dump()
        return dumped.get("claims", dumped)
    return {
        "sub": getattr(raw, "sub", None),
        "email": getattr(raw, "email", None),
        "role": getattr(raw, "role", "authenticated"),
        "is_anonymous": getattr(raw, "is_anonymous", False),
    }


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """FastAPI dependency that verifies a Supabase Bearer JWT via get_claims()."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    client = get_supabase_client()
    try:
        raw_claims = client.auth.get_claims(jwt=credentials.credentials)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    claims = _extract_claims_dict(raw_claims)
    user_id = claims.get("sub")
    if not user_id or claims.get("is_anonymous"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid authenticated user token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthenticatedUser(
        id=str(user_id),
        email=claims.get("email"),
        role=claims.get("role", "authenticated"),
    )


def sign_up_user(email: str, password: str) -> AuthResponse:
    """Register a new user with Supabase Auth."""
    client = get_supabase_client()
    try:
        res = client.auth.sign_up({"email": email, "password": password})
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    user = (
        AuthenticatedUser(id=res.user.id, email=res.user.email)
        if res.user
        else None
    )
    if res.session:
        return AuthResponse(
            access_token=res.session.access_token,
            refresh_token=res.session.refresh_token,
            user=user,
            message="Account created and signed in.",
        )
    return AuthResponse(
        user=user,
        message="Account created. Check your email to confirm before signing in.",
    )


def sign_in_user(email: str, password: str) -> AuthResponse:
    """Sign in an existing user with email and password."""
    client = get_supabase_client()
    try:
        res = client.auth.sign_in_with_password({"email": email, "password": password})
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Login failed: {exc}",
        ) from exc

    if not res.session or not res.user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login failed: no session returned.",
        )

    return AuthResponse(
        access_token=res.session.access_token,
        refresh_token=res.session.refresh_token,
        user=AuthenticatedUser(id=res.user.id, email=res.user.email),
        message="Signed in.",
    )


def refresh_user_session(refresh_token: str) -> AuthResponse:
    """Exchange a refresh token for a new access token."""
    client = get_supabase_client()
    try:
        res = client.auth.refresh_session(refresh_token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Session refresh failed: {exc}",
        ) from exc

    if not res.session or not res.user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session refresh failed.",
        )

    return AuthResponse(
        access_token=res.session.access_token,
        refresh_token=res.session.refresh_token,
        user=AuthenticatedUser(id=res.user.id, email=res.user.email),
        message="Session refreshed.",
    )
