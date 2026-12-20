"""Chat service layer with Supabase pgvector retrieval."""

from backend.schemas import ChatMessage, ChatResponse
from backend.vector_store import get_database_url, search_similar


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

    top_snippets = "\n\n".join(
        f"**[{src.source}]** (score: {src.score:.3f})\n{src.snippet}"
        for src in sources[:3]
    )
    reply = (
        "Here are the most relevant excerpts from the knowledge base "
        "(plug in an LLM next to synthesize a conversational answer):\n\n"
        f"{top_snippets}"
    )
    return ChatResponse(reply=reply, sources=sources)
