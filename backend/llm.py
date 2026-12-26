"""OpenCode Console inference API client (OpenAI-compatible chat completions)."""

import os

import httpx

from backend.schemas import ChatMessage, SourceDoc

DEFAULT_MODEL = "deepseek-v4.1-flash-free"
DEFAULT_BASE_URL = "https://opencode.ai/inference/openai/v1"
REQUEST_TIMEOUT = 45.0
MAX_HISTORY_MESSAGES = 10

SYSTEM_PROMPT = (
    "You are an HR assistant. Answer the user's question using only the "
    "knowledge-base excerpts provided in the user message. Cite the source "
    "file paths you rely on in square brackets. If the excerpts do not contain "
    "the answer, say so clearly instead of guessing. Keep the answer concise "
    "and use markdown."
)


class LLMUnavailableError(RuntimeError):
    """Raised when the LLM API cannot produce an answer."""


def get_api_key() -> str | None:
    """Return the configured OpenCode Console API key, if any."""
    return os.getenv("OPENCODE_API_KEY")


def get_model() -> str:
    """Return the LLM model used for answer synthesis."""
    return os.getenv("LLM_MODEL", DEFAULT_MODEL)


def get_base_url() -> str:
    """Return the OpenAI-compatible inference base URL."""
    return os.getenv("OPENCODE_INFERENCE_URL", DEFAULT_BASE_URL).rstrip("/")


def build_messages(
    message: str,
    history: list[ChatMessage] | None,
    sources: list[SourceDoc],
) -> list[dict]:
    """Build the chat completion payload: system prompt, recent history, grounded question."""
    excerpts = "\n\n".join(
        f"[{idx}] source: {src.source}\n{src.snippet}"
        for idx, src in enumerate(sources, start=1)
    )
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in (history or [])[-MAX_HISTORY_MESSAGES:]:
        messages.append({"role": turn.role, "content": turn.content})
    messages.append(
        {
            "role": "user",
            "content": (
                "Knowledge-base excerpts:\n\n"
                f"{excerpts}\n\n"
                f"Question: {message}"
            ),
        }
    )
    return messages


def _error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return f"HTTP {response.status_code}"
    error = body.get("error")
    if isinstance(error, dict):
        return error.get("message") or error.get("type") or f"HTTP {response.status_code}"
    if isinstance(error, str) and error:
        return error
    return f"HTTP {response.status_code}"


def generate_answer(
    message: str,
    history: list[ChatMessage] | None,
    sources: list[SourceDoc],
) -> str:
    """Ask the LLM to synthesize an answer grounded in the retrieved excerpts."""
    api_key = get_api_key()
    if not api_key:
        raise LLMUnavailableError("OPENCODE_API_KEY is not configured")
    if not sources:
        raise LLMUnavailableError("no knowledge-base excerpts to ground the answer")

    payload = {
        "model": get_model(),
        "messages": build_messages(message, history, sources),
    }
    try:
        response = httpx.post(
            f"{get_base_url()}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise LLMUnavailableError(f"LLM request failed: {exc}") from exc

    if response.status_code >= 400:
        raise LLMUnavailableError(_error_message(response))

    try:
        data = response.json()
    except ValueError as exc:
        raise LLMUnavailableError("LLM returned a non-JSON response") from exc

    choices = data.get("choices") or []
    content = ""
    if choices:
        content = ((choices[0] or {}).get("message") or {}).get("content") or ""
    content = content.strip()
    if not content:
        raise LLMUnavailableError("LLM returned an empty response")
    return content
