"""Single ReAct tool-calling agent built with LangGraph (Phase 2)."""

import json
import logging
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import create_react_agent

from backend.llm import get_chat_model
from backend.schemas import ChatMessage, SourceDoc
from backend.tools.kb_tools import KB_TOOLS
from backend.vector_store import get_database_url

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an expert HR and company knowledge-base assistant for Insurellm. "
    "Use the provided tools to look up facts strictly from the knowledge base before answering. "
    "Guidelines:\n"
    "- Prefer `hybrid_search_kb` with `doc_type` ('company', 'employees', 'products', 'contracts') when clear.\n"
    "- When a question involves multiple sections of one document (e.g. role, location, and salary), "
    "call `get_full_document` with that document's exact `source` path.\n"
    "- For counting or listing documents (e.g. contracts per product or matching names), "
    "use `list_kb_documents` or `get_kb_summary`.\n"
    "- Always cite the exact source path(s) you used.\n"
    "- If the knowledge base does not contain the answer, clearly say so—never invent facts."
)

_agent: Any = None
_checkpointer_cm: Any = None


def _build_checkpointer() -> Any:
    """Initialize PostgresSaver on Supabase Postgres (PgBouncer-safe), or fall back to MemorySaver."""
    global _checkpointer_cm
    db_url = get_database_url()
    if db_url:
        try:
            import psycopg
            from langgraph.checkpoint.postgres import PostgresSaver

            conn = psycopg.connect(
                db_url,
                autocommit=True,
                prepare_threshold=None,
                connect_timeout=10,
            )
            saver = PostgresSaver(conn)
            saver.setup()
            _checkpointer_cm = conn
            logger.info("Initialized LangGraph PostgresSaver checkpointer.")
            return saver
        except Exception as exc:
            logger.warning("PostgresSaver unavailable (%s); falling back to MemorySaver.", exc)
    return MemorySaver()


def get_agent() -> Any:
    """Return a lazily initialized LangGraph ReAct agent."""
    global _agent
    if _agent is None:
        _agent = create_react_agent(
            model=get_chat_model(),
            tools=KB_TOOLS,
            prompt=SYSTEM_PROMPT,
            checkpointer=_build_checkpointer(),
        )
    return _agent


def close_agent() -> None:
    """Close persistent checkpointer connection if open."""
    global _agent, _checkpointer_cm
    if _checkpointer_cm is not None:
        try:
            _checkpointer_cm.close()
        except Exception:
            pass
        _checkpointer_cm = None
    _agent = None


def _extract_sources_and_steps(messages: list[Any], start_index: int) -> tuple[list[SourceDoc], list[str]]:
    """Collect deduplicated SourceDoc items and readable tool-call steps for the latest turn."""
    sources_by_key: dict[tuple[str, str], SourceDoc] = {}
    steps: list[str] = []

    for msg in messages[start_index:]:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                args_str = ", ".join(f"{k}={v!r}" for k, v in (tc.get("args") or {}).items())
                steps.append(f"Tool call: `{tc.get('name')}({args_str})`")
        elif isinstance(msg, ToolMessage):
            name = msg.name or "tool"
            try:
                payload = json.loads(msg.content) if isinstance(msg.content, str) else msg.content
            except Exception:
                continue

            if name == "hybrid_search_kb" and isinstance(payload, list):
                for item in payload:
                    src = item.get("source", "")
                    snippet = item.get("snippet", "")
                    score = item.get("score")
                    key = (src, snippet[:80])
                    if src and key not in sources_by_key:
                        sources_by_key[key] = SourceDoc(
                            source=src,
                            snippet=snippet,
                            score=float(score) if score is not None else None,
                        )
            elif name == "get_full_document" and isinstance(payload, dict) and payload.get("found"):
                src = payload.get("source", "")
                content = payload.get("content", "")
                key = (src, "FULL_DOC")
                if src and key not in sources_by_key:
                    preview = content[:800] + ("..." if len(content) > 800 else "")
                    sources_by_key[key] = SourceDoc(
                        source=src,
                        snippet=preview,
                        score=None,
                    )

    return list(sources_by_key.values()), steps


def run_agent(
    message: str,
    thread_id: str,
    history: list[ChatMessage] | None = None,
) -> tuple[str, list[SourceDoc], list[str]]:
    """Invoke the LangGraph ReAct agent and return (reply, sources, agent_steps)."""
    agent = get_agent()
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 8}

    existing_state = agent.get_state(config)
    existing_messages = (existing_state.values or {}).get("messages", []) if existing_state else []
    start_index = len(existing_messages)

    input_messages: list[Any] = []
    # Seed history once if this thread has no checkpointed messages yet.
    if not existing_messages and history:
        for turn in history[-6:]:
            if turn.role == "user":
                input_messages.append(HumanMessage(content=turn.content))
            else:
                input_messages.append(AIMessage(content=turn.content))
    input_messages.append(HumanMessage(content=message))

    result = agent.invoke({"messages": input_messages}, config=config)
    all_messages = result.get("messages", [])

    # Extract final assistant text
    reply = ""
    for msg in reversed(all_messages):
        if isinstance(msg, AIMessage) and msg.content:
            reply = msg.content if isinstance(msg.content, str) else str(msg.content)
            break

    sources, steps = _extract_sources_and_steps(all_messages, start_index)
    return reply, sources, steps
