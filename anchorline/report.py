"""Daily report: plain-text email built only from stored facts (no LLM numbers)."""
from __future__ import annotations
from datetime import date, datetime, timedelta
from anchorline.clock import trading_days_held

START = 100_000.0


def build_report(ctx, stats: dict | None = None) -> tuple[str, str]:
    st, day = ctx.store, ctx.today
    since = ctx.now - timedelta(hours=24)
    eq = st.latest_equity() or {"nav": START, "spy_nav": START, "halted": False}
    nav, spy = float(eq["nav"]), float(eq["spy_nav"])
    trades = st.all_trades()
    opened = [t for t in trades if t["status"] in ("queued", "submitted") or (t["status"] == "open" and t.get("entry_date") == day.isoformat())]
    closed = [t for t in trades if t["status"] == "closed" and (t.get("exit_time") or "") >= since.isoformat()]
    open_pos = [t for t in trades if t["status"] in ("open", "closing")]
    done = [t for t in trades if t["status"] == "closed"]
    blocked = [e for e in st.events_since(since) if e["decision"] == "blocked"]
    ign = [e for e in st.emails_since(since) if not e.get("acted_on")]
    rule_changes = [r for r in st.rules_since(since) if r.get("source") != "seed"]
    usd_today, tok = st.day_costs(day.isoformat())
    L = [f"Anchorline News Pilot - daily report {day.isoformat()} (PAPER trading)", ""]
    L.append(f"NAV ${nav:,.0f} ({(nav/START-1)*100:+.2f}%) vs SPY {(spy/START-1)*100:+.2f}%  |  rules v{ctx.rules.version}"
             + ("  |  DRAWDOWN HALT ACTIVE: exits only" if eq.get("halted") else ""))
    wins = sum(1 for t in done if (t.get("pnl") or 0) > 0)
    L.append(f"Completed round trips: {len(done)}" + (f" (win rate {wins/len(done)*100:.0f}%)" if done else ""))
    if not (opened or closed or blocked):
        why = ""
        if stats:
            why = (f" This run reviewed {stats.get('fetched', 0)} news items (SEC filings, press-release wires, Alpaca news), "
                   f"{stats.get('new', 0)} were new, {stats.get('scored', 0)} were scored by the AI and {stats.get('positive', 0)} were judged positive; "
                   f"none passed every check (conviction, price/liquidity, verification of company and quote, portfolio limits).")
        L += ["", "QUIET DAY: no trades opened or closed." + (why or " Nothing met the conviction bar and the checks.")]
    if ctx.rules.paused or ctx.rules.flatten_now:
        L.insert(2, "INSTRUCTION IN FORCE: new buying is paused" + (" and a close-all is in progress" if ctx.rules.flatten_now else "") + ". Exits keep running.")
    if ctx.rules.blocked_tickers or ctx.rules.blocked_sectors:
        L.insert(2, f"Instructions in force: blocked tickers {list(ctx.rules.blocked_tickers) or 'none'}, blocked sectors {list(ctx.rules.blocked_sectors) or 'none'}")
    L += ["", f"Trades opened/queued today ({len(opened)}):"]
    for t in opened:
        L += [f"  {t['ticker']} x{t['qty']} [{t['status']}] conviction {float(t.get('conviction') or 0):.2f}", f"    Why: {t.get('reason')}", f"    News: {t['news_url']} ({t.get('source')})"]
    L += ["", f"Trades closed in last 24h ({len(closed)}):"]
    for t in closed:
        L += [f"  {t['ticker']} pnl ${float(t.get('pnl') or 0):,.2f} ({t.get('exit_reason')})", f"    What happened: {t.get('postmortem')}"]
    L += ["", f"Open positions ({len(open_pos)}):"]
    for t in open_pos:
        n = trading_days_held(date.fromisoformat(t["entry_date"]), day, ctx.calendar) + 1
        L.append(f"  {t['ticker']} x{t['qty']} @ {t.get('entry_price')} - day {n} of 3 - bought on: {t['news_url']}" + (f" [selling: {t.get('exit_reason')}]" if t["status"] == "closing" else ""))
    L += ["", f"Blocked trades ({len(blocked)}):"] + [f"  {e['ticker']}: {e['block_reason']} (conv {float(e.get('conviction') or 0):.2f})" for e in blocked[:20]]
    L += ["", f"Rule changes ({len(rule_changes)}):"] + [f"  v{r['version']}: {r.get('note')}" for r in rule_changes]
    L += ["", f"Emails received but not acted on ({len(ign)}):"] + [f"  from {e.get('from_addr')}: {e.get('subject')} - {e.get('reason')}" for e in ign]
    L += ["", f"AI cost today ${usd_today:.4f} ({tok} tokens); total ${st.total_costs():.4f}"]
    return f"Anchorline daily report {day.isoformat()}", "\n".join(L)
