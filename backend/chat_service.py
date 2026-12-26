"""Chat service layer backed by the LangGraph ReAct agent (with hybrid-search fallback)."""

import uuid

from backend.agents.agent import run_agent
from backend.llm import is_llm_configured
from backend.schemas import ChatMessage, ChatResponse
from backend.vector_store import get_database_url, hybrid_search


def generate_reply(
    message: str,
    history: list[ChatMessage] | None = None,
    thread_id: str | None = None,
) -> ChatResponse:
    """Run the LangGraph knowledge-base agent, falling back to hybrid search excerpts if needed."""
    if not get_database_url():
        return ChatResponse(
            reply=(
                "Supabase `DATABASE_URL` is not configured yet. "
                "Add it to `.env` and run `python -m backend.ingest` to index `data/knowledge-base`."
            ),
            sources=[],
            agent_steps=[],
        )

    effective_thread_id = thread_id or str(uuid.uuid4())

    if is_llm_configured():
        try:
            reply, sources, steps = run_agent(
                message=message,
                thread_id=effective_thread_id,
                history=history,
            )
            if reply:
                return ChatResponse(reply=reply, sources=sources, agent_steps=steps)
            fallback_note = "Agent returned an empty response; showing top hybrid search excerpts:\n\n"
        except Exception as exc:
            fallback_note = f"Agent call failed ({exc}); showing top hybrid search excerpts instead:\n\n"
    else:
        fallback_note = "OPENROUTER_API_KEY is not set; showing top hybrid search excerpts instead:\n\n"

    sources = hybrid_search(query=message, top_k=5)
    if not sources:
        return ChatResponse(
            reply=(
                "No matching documents were found in the knowledge base. "
                "Make sure you have run `python -m backend.ingest`."
            ),
            sources=[],
            agent_steps=[],
        )

    top_snippets = "\n\n".join(
        f"**[{src.source}]** (score: {src.score:.3f})\n{src.snippet}"
        for src in sources[:3]
    )
    return ChatResponse(
        reply=f"{fallback_note}{top_snippets}",
        sources=sources,
        agent_steps=["Fallback: `hybrid_search(top_k=5)`"],
    )
