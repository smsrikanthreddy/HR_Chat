"""Pydantic schemas for the HR Chat API."""

from typing import Literal
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """Single message in a chat conversation."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    """Incoming chat request payload."""

    message: str = Field(..., min_length=1, description="Current user query.")
    history: list[ChatMessage] = Field(
        default_factory=list,
        description="Previous conversation turns for context.",
    )


class SourceDoc(BaseModel):
    """Reference to a retrieved knowledge-base document."""

    source: str
    snippet: str = ""
    score: float | None = None


class ChatResponse(BaseModel):
    """Chat response payload returned by the backend."""

    reply: str
    sources: list[SourceDoc] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "ok"
    knowledge_base_ready: bool = False
    auth_configured: bool = False


class AuthCredentials(BaseModel):
    """Email and password payload for signup/login."""

    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)


class RefreshRequest(BaseModel):
    """Refresh token payload."""

    refresh_token: str = Field(..., min_length=1)


class AuthenticatedUser(BaseModel):
    """Authenticated user extracted from a verified Supabase JWT."""

    id: str
    email: str | None = None
    role: str = "authenticated"


class AuthResponse(BaseModel):
    """Response returned by auth endpoints."""

    access_token: str | None = None
    refresh_token: str | None = None
    user: AuthenticatedUser | None = None
    message: str | None = None
