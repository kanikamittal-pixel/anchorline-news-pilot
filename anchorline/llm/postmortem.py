"""Post-mortem: one paragraph per closed trade. Numbers must come from our facts or we use a template."""
from __future__ import annotations
from anchorline.llm.checks import numbers_faithful, sentences

SYSTEM = """Write ONE paragraph (2-4 sentences) explaining why this closed paper trade won or lost,
relative to SPY. Use only the numbers provided, formatted exactly as given. No advice, no predictions."""


def template(f: dict) -> str:
    verdict = "beat" if f["beat_spy"] else "lagged"
    return (f"{f['ticker']} closed {f['pnl_pct']}% ({f['exit_reason']}) and {verdict} SPY's {f['spy_pct']}% over the same "
            f"holding period. Original thesis source: {f['source']}.")


def write_postmortem(llm, f: dict) -> str:
    """f: ticker, pnl_pct, spy_pct, exit_reason, beat_spy, source, thesis (strings for numbers)"""
    user = ("Facts: " + "; ".join(f"{k}={v}" for k, v in f.items()) )
    try:
        text = llm.complete(purpose="postmortem", system=SYSTEM, user=user, max_tokens=300).strip()
        if 1 <= len(sentences(text)) <= 5 and "\n\n" not in text and numbers_faithful(text, f):
            return text
    except Exception:  # noqa: BLE001
        pass
    return template(f)
