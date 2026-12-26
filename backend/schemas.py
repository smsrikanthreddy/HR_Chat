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
    thread_id: str | None = Field(
        default=None,
        description="Persistent conversation thread ID for LangGraph checkpointing.",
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
    agent_steps: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Health check response."""

    status: str = "ok"
    knowledge_base_ready: bool = False
