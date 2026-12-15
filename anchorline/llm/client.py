"""Claude client wrapper: one place that calls the API and logs tokens + cost for EVERY call.

The model name is configuration (CLAUDE_MODEL). Prices are per million tokens and come from env
(CLAUDE_PRICE_IN_PER_M / CLAUDE_PRICE_OUT_PER_M) so cost figures are never silently wrong:
if unset, tokens are still logged and cost is recorded as 0 with priced=False.
"""
from __future__ import annotations
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Protocol


@dataclass
class Usage:
    purpose: str
    model: str
    input_tokens: int
    output_tokens: int
    usd: float
    priced: bool
    at: datetime


class LLM(Protocol):
    def complete(self, *, purpose: str, system: str, user: str, max_tokens: int = 400) -> str: ...


def cost_usd(inp: int, out: int, price_in: float | None, price_out: float | None) -> tuple[float, bool]:
    if price_in is None or price_out is None:
        return 0.0, False
    return (inp * price_in + out * price_out) / 1_000_000, True


class ClaudeLLM:
    def __init__(self, model: str, on_usage: Callable[[Usage], None], api=None):
        if not model:
            raise ValueError("CLAUDE_MODEL is not set")
        self.model, self.on_usage = model, on_usage
        if api is None:
            import anthropic
            api = anthropic.Anthropic()          # reads ANTHROPIC_API_KEY
        self.api = api
        pi, po = os.environ.get("CLAUDE_PRICE_IN_PER_M"), os.environ.get("CLAUDE_PRICE_OUT_PER_M")
        self.price_in = float(pi) if pi else None
        self.price_out = float(po) if po else None

    def complete(self, *, purpose: str, system: str, user: str, max_tokens: int = 400) -> str:
        resp = self.api.messages.create(model=self.model, max_tokens=max_tokens, system=system,
                                        messages=[{"role": "user", "content": user}])
        u = resp.usage
        usd, priced = cost_usd(u.input_tokens, u.output_tokens, self.price_in, self.price_out)
        self.on_usage(Usage(purpose, self.model, u.input_tokens, u.output_tokens, usd, priced,
                            datetime.now(timezone.utc)))
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
