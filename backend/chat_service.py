"""Chat service layer with Supabase pgvector retrieval and OpenRouter LLM synthesis."""

import os
import httpx

from backend.schemas import ChatMessage, ChatResponse
from backend.vector_store import get_database_url, search_similar

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_OPENROUTER_MODEL = "openrouter/free"
SYSTEM_PROMPT = (
    "You are a helpful HR and company knowledge-base assistant. "
    "Answer the user's question clearly and concisely using only the provided context excerpts. "
    "If the context does not contain enough information to answer, say so."
)


def _synthesize_answer(
    message: str,
    excerpts: str,
    history: list[ChatMessage] | None = None,
) -> str | None:
    """Call OpenRouter chat completions to synthesize an answer from retrieved excerpts."""
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return None

    model = os.getenv("OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL)
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        for turn in history[-6:]:
            messages.append({"role": turn.role, "content": turn.content})
    messages.append(
        {
            "role": "user",
            "content": f"Context:\n{excerpts}\n\nQuestion: {message}",
        }
    )

    resp = httpx.post(
        OPENROUTER_CHAT_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={"model": model, "messages": messages},
        timeout=60.0,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def generate_reply(message: str, history: list[ChatMessage] | None = None) -> ChatResponse:
    """Retrieve relevant knowledge-base chunks and build a response."""
    if not get_database_url():
        return ChatResponse(
            reply=(
                "Supabase `DATABASE_URL` is not configured yet. "
                "Add it to `.env` and run `python -m backend.ingest` to index `data/knowledge-base`."
            ),
            sources=[],
        )

    sources = search_similar(query=message, top_k=5)
    if not sources:
        return ChatResponse(
            reply=(
                "No matching documents were found in the knowledge base. "
                "Make sure you have run `python -m backend.ingest`."
            ),
            sources=[],
        )

    excerpts = "\n\n".join(
        f"[{src.source}] (score: {src.score:.3f})\n{src.snippet}"
        for src in sources
    )

    try:
        answer = _synthesize_answer(message=message, excerpts=excerpts, history=history)
    except Exception as exc:
        answer = None
        fallback_note = f"LLM synthesis failed ({exc}); showing top excerpts instead:\n\n"
    else:
        fallback_note = (
            "OPENROUTER_API_KEY is not set; showing top excerpts instead:\n\n"
        )

    if answer:
        return ChatResponse(reply=answer, sources=sources)

    top_snippets = "\n\n".join(
        f"**[{src.source}]** (score: {src.score:.3f})\n{src.snippet}"
        for src in sources[:3]
    )
    return ChatResponse(reply=f"{fallback_note}{top_snippets}", sources=sources)
