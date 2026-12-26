"""Streamlit chat UI for HR Chat."""

import os
import uuid
import httpx
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
REQUEST_TIMEOUT = 60.0


@st.cache_resource
def get_http_client() -> httpx.Client:
    """Reuse a persistent HTTP client across Streamlit reruns."""
    return httpx.Client(timeout=REQUEST_TIMEOUT)


def send_chat_message(
    base_url: str,
    message: str,
    history: list[dict],
    thread_id: str | None = None,
) -> dict:
    """Send a chat turn to the FastAPI /api/chat endpoint."""
    payload = {"message": message, "history": history, "thread_id": thread_id}
    client = get_http_client()
    response = client.post(
        f"{base_url}/api/chat",
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def render_top_bar() -> None:
    """Render the top header with title and clear-chat action."""
    title_col, action_col = st.columns([4, 1], vertical_alignment="center")
    with title_col:
        st.title("HR Chat")
        st.caption("Ask questions about company policies, contracts, employees, and products.")
    with action_col:
        if st.button("Clear chat", use_container_width=True):
            st.session_state.messages = []
            st.session_state.latest_sources = []
            st.session_state.thread_id = str(uuid.uuid4())
            st.rerun()


def render_relevant_documents(sources: list[dict]) -> None:
    """Render retrieved documents in the right-hand reference panel."""
    st.subheader("Relevant Documents")
    if not sources:
        st.caption("Ask a question to see the documents referred to for the answer.")
        return

    st.caption(f"Showing {len(sources)} referred chunk(s) for the latest question.")
    with st.container(height=520, border=False):
        for idx, src in enumerate(sources, start=1):
            title = src.get("source", "Unknown source")
            score = src.get("score")
            score_text = f" · relevance `{score:.3f}`" if score is not None else ""
            with st.container(border=True):
                st.markdown(f"**{idx}. `{title}`**{score_text}")
                if snippet := src.get("snippet"):
                    st.markdown(snippet)


def main() -> None:
    """Render the Streamlit HR Chat application."""
    st.set_page_config(page_title="HR Chat", page_icon="💬", layout="wide")

    for key, default in (
        ("messages", []),
        ("latest_sources", []),
        ("thread_id", str(uuid.uuid4())),
    ):
        if key not in st.session_state:
            st.session_state[key] = default

    render_top_bar()
    st.divider()

    chat_col, docs_col = st.columns([3, 2], gap="large")

    with chat_col:
        st.subheader("Chat")
        chat_box = st.container(height=520, border=True)
        with chat_box:
            if not st.session_state.messages:
                st.caption("Ask an HR question below to get started.")
            for msg in st.session_state.messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
                    if msg["role"] == "assistant" and msg.get("steps"):
                        with st.expander("Agent steps", expanded=False):
                            for step in msg["steps"]:
                                st.markdown(f"- {step}")

        prompt = st.chat_input("Ask an HR question...")

    with docs_col:
        render_relevant_documents(st.session_state.latest_sources)

    if prompt:
        history_payload = [
            {"role": m["role"], "content": m["content"]}
            for m in st.session_state.messages
        ]
        st.session_state.messages.append({"role": "user", "content": prompt})

        with chat_box:
            with st.chat_message("user"):
                st.markdown(prompt)
            with st.chat_message("assistant"):
                with st.spinner("Thinking & searching knowledge base..."):
                    try:
                        data = send_chat_message(
                            BACKEND_URL,
                            prompt,
                            history_payload,
                            thread_id=st.session_state.thread_id,
                        )
                        reply = data.get("reply", "")
                        sources = data.get("sources", [])
                        steps = data.get("agent_steps", [])
                    except httpx.ReadTimeout:
                        reply = "The backend timed out after 60s (possibly cold-starting). Please try again."
                        sources = []
                        steps = []
                    except Exception as exc:
                        reply = f"Error: {exc}"
                        sources = []
                        steps = []
                st.markdown(reply)
                if steps:
                    with st.expander("Agent steps", expanded=False):
                        for step in steps:
                            st.markdown(f"- {step}")

        st.session_state.messages.append({"role": "assistant", "content": reply, "steps": steps})
        st.session_state.latest_sources = sources
        st.rerun()


if __name__ == "__main__":
    main()
