"""OpenRouter client (OpenAI-compatible) used to run Gemini models. Same LLM interface and cost logging
as the Claude client; cost comes from OpenRouter's own usage.cost so it is never a guess."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Callable
import httpx
from anchorline.llm.client import Usage

URL = "https://openrouter.ai/api/v1/chat/completions"
MIN_OUT_TOKENS = 1024   # reasoning models can spend part of the budget thinking; leave room for the answer


class OpenRouterLLM:
    def __init__(self, model: str, api_key: str, on_usage: Callable[[Usage], None], http: httpx.Client | None = None):
        if not model or not api_key:
            raise ValueError("model and OPENROUTER_API_KEY are required")
        self.model, self.key, self.on_usage = model, api_key, on_usage
        self.http = http or httpx.Client(timeout=60)

    def complete(self, *, purpose: str, system: str, user: str, max_tokens: int = 400) -> str:
        r = self.http.post(URL, headers={"Authorization": f"Bearer {self.key}", "X-Title": "Anchorline News Pilot"},
                           json={"model": self.model, "max_tokens": max(max_tokens, MIN_OUT_TOKENS), "usage": {"include": True},
                                 "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        j = r.json()
        u = j.get("usage") or {}
        cost = u.get("cost")
        if u.get("is_byok") and not cost:      # BYOK keys report cost 0; the real spend is the upstream cost
            cost = (u.get("cost_details") or {}).get("upstream_inference_cost", cost)
        self.on_usage(Usage(purpose, self.model, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)),
                            float(cost or 0), cost is not None, datetime.now(timezone.utc)))
        return (j["choices"][0]["message"].get("content") or "")
