"""Streamlit chat UI for HR Chat with Supabase Auth."""

import os
import httpx
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")


def auth_request(base_url: str, endpoint: str, payload: dict) -> dict:
    """Call a backend auth endpoint (/api/auth/login, /signup, /refresh)."""
    response = httpx.post(f"{base_url}{endpoint}", json=payload, timeout=15.0)
    if response.status_code >= 400:
        detail = response.json().get("detail", response.text)
        raise RuntimeError(detail)
    return response.json()


def refresh_access_token(base_url: str) -> bool:
    """Attempt to refresh the access token using the stored refresh token."""
    refresh_token = st.session_state.get("refresh_token")
    if not refresh_token:
        return False
    try:
        data = auth_request(base_url, "/api/auth/refresh", {"refresh_token": refresh_token})
        if data.get("access_token"):
            st.session_state.access_token = data["access_token"]
            st.session_state.refresh_token = data.get("refresh_token", refresh_token)
            st.session_state.user = data.get("user")
            return True
    except Exception:
        pass
    return False


def send_chat_message(base_url: str, message: str, history: list[dict]) -> dict:
    """Send an authenticated chat turn to the FastAPI /api/chat endpoint."""
    payload = {"message": message, "history": history}
    token = st.session_state.get("access_token")
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    response = httpx.post(
        f"{base_url}/api/chat",
        json=payload,
        headers=headers,
        timeout=30.0,
    )
    if response.status_code == 401 and refresh_access_token(base_url):
        headers = {"Authorization": f"Bearer {st.session_state.access_token}"}
        response = httpx.post(
            f"{base_url}/api/chat",
            json=payload,
            headers=headers,
            timeout=30.0,
        )

    if response.status_code == 401:
        sign_out()
        raise RuntimeError("Session expired. Please sign in again.")

    response.raise_for_status()
    return response.json()


def sign_out() -> None:
    """Clear authentication and chat session state."""
    st.session_state.access_token = None
    st.session_state.refresh_token = None
    st.session_state.user = None
    st.session_state.messages = []
    st.session_state.latest_sources = []


def render_top_bar() -> None:
    """Render the top header with the signed-in user and session actions."""
    title_col, user_col = st.columns([3, 2], vertical_alignment="center")
    with title_col:
        st.title("HR Chat")
        st.caption("Ask questions about company policies, contracts, employees, and products.")

    with user_col:
        if st.session_state.user:
            email = st.session_state.user.get("email", "user")
            info_col, clear_col, out_col = st.columns([2, 1, 1], vertical_alignment="center")
            with info_col:
                st.markdown(f"<div style='text-align:right'>Signed in as<br><b>{email}</b></div>", unsafe_allow_html=True)
            with clear_col:
                if st.button("Clear", use_container_width=True):
                    st.session_state.messages = []
                    st.session_state.latest_sources = []
                    st.rerun()
            with out_col:
                if st.button("Sign out", use_container_width=True):
                    sign_out()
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


def render_auth_gate(backend_url: str) -> None:
    """Render Sign In / Sign Up tabs for unauthenticated users."""
    _, center_col, _ = st.columns([1, 2, 1])
    with center_col:
        st.info("Sign in with your account to access HR Chat.")
        login_tab, signup_tab = st.tabs(["Sign In", "Sign Up"])

        with login_tab:
            with st.form("login_form"):
                email = st.text_input("Email")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign In", use_container_width=True)
            if submitted:
                try:
                    data = auth_request(
                        backend_url,
                        "/api/auth/login",
                        {"email": email, "password": password},
                    )
                    st.session_state.access_token = data["access_token"]
                    st.session_state.refresh_token = data.get("refresh_token")
                    st.session_state.user = data.get("user")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        with signup_tab:
            with st.form("signup_form"):
                email = st.text_input("Email", key="signup_email")
                password = st.text_input("Password (min 6 chars)", type="password", key="signup_password")
                submitted = st.form_submit_button("Create Account", use_container_width=True)
            if submitted:
                try:
                    data = auth_request(
                        backend_url,
                        "/api/auth/signup",
                        {"email": email, "password": password},
                    )
                    if data.get("access_token"):
                        st.session_state.access_token = data["access_token"]
                        st.session_state.refresh_token = data.get("refresh_token")
                        st.session_state.user = data.get("user")
                        st.rerun()
                    else:
                        st.success(data.get("message", "Account created. Check your email to confirm."))
                except Exception as exc:
                    st.error(str(exc))


def main() -> None:
    """Render the Streamlit HR Chat application."""
    st.set_page_config(page_title="HR Chat", page_icon="💬", layout="wide")

    for key, default in (
        ("messages", []),
        ("latest_sources", []),
        ("access_token", None),
        ("refresh_token", None),
        ("user", None),
    ):
        if key not in st.session_state:
            st.session_state[key] = default

    render_top_bar()
    st.divider()

    if not st.session_state.access_token:
        render_auth_gate(BACKEND_URL)
        return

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
                with st.spinner("Searching knowledge base..."):
                    try:
                        data = send_chat_message(BACKEND_URL, prompt, history_payload)
                        reply = data.get("reply", "")
                        sources = data.get("sources", [])
                    except Exception as exc:
                        reply = f"Error: {exc}"
                        sources = []
                st.markdown(reply)

        st.session_state.messages.append({"role": "assistant", "content": reply})
        st.session_state.latest_sources = sources
        st.rerun()


if __name__ == "__main__":
    main()
