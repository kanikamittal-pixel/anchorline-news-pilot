"""Job plumbing: idempotent run wrapper, news fetchers, scoring batch, drawdown halt + alert."""
from __future__ import annotations
import os
from datetime import timedelta
import httpx
from anchorline.email.verify import ALLOWED_SENDER
from anchorline.learning.trust import current_trust
from anchorline.llm.scorer import prefilter, score_item
from anchorline.news import alpaca_news, edgar, macro, rss
from anchorline.news.dedupe import SOURCE_PRIORITY
from anchorline.news.ingest import ingest
from anchorline.risk.gate import START_EQUITY, drawdown_halted

MAX_LLM_ITEMS = 40          # per-run cap on scoring calls (cost control); primary sources first


def select_for_scoring(items: list, cap: int) -> list:
    """Round-robin across sources (newest first within each) so one noisy feed cannot starve the others."""
    by: dict[str, list] = {}
    for i in sorted(items, key=lambda i: -i.published_at.timestamp()):
        by.setdefault(i.source, []).append(i)
    order = sorted(by, key=lambda s: SOURCE_PRIORITY.get(s, 9))
    out = []
    while len(out) < cap and any(by.values()):
        for s in order:
            if by[s] and len(out) < cap:
                out.append(by[s].pop(0))
    return out


def fetchers(ctx, http: httpx.Client) -> dict:
    s, ua = ctx.settings, ctx.settings.sec_user_agent
    cik = {}
    def _edgar(since, until):
        nonlocal cik
        if not cik: cik = edgar.load_cik_map(http, ua)
        return edgar.fetch(http, ua)
    return {"edgar": _edgar, "alpaca": lambda a, b: alpaca_news.fetch(http, s.alpaca_key_id, s.alpaca_secret, a),
            "rss": lambda a, b: rss.fetch(http), "macro": lambda a, b: macro.fetch(http, ua, a, b)}


def ingest_and_score(ctx, lookback_hours: int = 20) -> dict:
    since = ctx.now - timedelta(hours=lookback_hours)
    with httpx.Client(timeout=30, follow_redirects=True) as http:
        res = ingest(ctx.store, fetchers(ctx, http), since, ctx.now)
    items = [i for i in res["new_unique"] if prefilter(i) is None]
    capped = max(0, len(items) - MAX_LLM_ITEMS)
    items = select_for_scoring(items, MAX_LLM_ITEMS)
    scored, titles, summaries, unscored = [], {}, {}, 0
    for it in items:
        se = score_item(ctx.llm, it, current_trust(ctx.store, it.source))
        titles[it.id] = it.title; summaries[it.id] = it.summary
        if se:
            scored.append(se)
        else:
            unscored += 1
    return {"fetched": res["fetched"], "new": len(res["new_unique"]), "scored": scored, "titles": titles, "summaries": summaries,
            "unscored": unscored, "capped": capped, "errors": res["errors"]}


def update_equity_and_halt(ctx) -> bool:
    """Snapshot NAV vs SPY; on first breach of the drawdown limit, flag halt and email an alert once."""
    equity = float(ctx.alpaca.account()["equity"])
    spy_px = ctx.alpaca.last_price("SPY")
    base = ctx.store.kv_get("spy_baseline")
    if not base:
        ctx.store.kv_set("spy_baseline", {"px": spy_px}); base = {"px": spy_px}
    if ctx.store.kv_get(f"day_start:{ctx.today.isoformat()}") is None:
        ctx.store.kv_set(f"day_start:{ctx.today.isoformat()}", {"equity": equity})
    halted = drawdown_halted(equity, ctx.rules, START_EQUITY)
    ctx.store.upsert_equity(ctx.today.isoformat(), round(equity, 2), round(START_EQUITY * spy_px / base["px"], 2), halted)
    if halted and not ctx.dry_run and ctx.store.kv_get("halt_alerted") is None and ctx.gmail:
        ctx.gmail.send(ALLOWED_SENDER, "ALERT: Anchorline drawdown halt", f"NAV ${equity:,.0f} is >=5% below $100,000. New buys are halted; exits only.")
        ctx.store.kv_set("halt_alerted", {"at": ctx.now.isoformat()})
    return halted
