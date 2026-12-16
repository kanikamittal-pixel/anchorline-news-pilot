"""Pick the LLM from env: LLM_PROVIDER=openrouter (Gemini via OpenRouter) or anthropic (Claude)."""
from __future__ import annotations
import os
from anchorline.llm.client import ClaudeLLM
from anchorline.llm.openrouter import OpenRouterLLM

DEFAULT_OPENROUTER_MODEL = "google/gemini-4-hydrogen"


def make_llm(on_usage):
    provider = os.environ.get("LLM_PROVIDER", "openrouter")
    if provider == "openrouter":
        return OpenRouterLLM(os.environ.get("LLM_MODEL", DEFAULT_OPENROUTER_MODEL), os.environ.get("OPENROUTER_API_KEY", ""), on_usage)
    if provider == "anthropic":
        return ClaudeLLM(os.environ.get("CLAUDE_MODEL", ""), on_usage)
    raise ValueError(f"unknown LLM_PROVIDER {provider!r}")
