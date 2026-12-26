"""LangChain ChatOpenAI factory configured for OpenRouter."""

import os
from functools import lru_cache
from langchain_openai import ChatOpenAI

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_MODEL = "openrouter/free"


def is_llm_configured() -> bool:
    """Return True when OPENROUTER_API_KEY is present in the environment."""
    return bool(os.getenv("OPENROUTER_API_KEY"))


@lru_cache(maxsize=1)
def get_chat_model() -> ChatOpenAI:
    """Return a cached LangChain ChatOpenAI client pointing at OpenRouter."""
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set.")

    model = os.getenv("OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL)
    return ChatOpenAI(
        base_url=OPENROUTER_BASE_URL,
        api_key=api_key,
        model=model,
        temperature=0.0,
        timeout=60.0,
        max_retries=1,
    )
