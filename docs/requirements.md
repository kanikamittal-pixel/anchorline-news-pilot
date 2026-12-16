# Requirements (draft, awaiting approval)

**Goal.** An autonomous, news-driven, long-only PAPER trading pilot on Alpaca that runs unattended 14-18 Dec 2026 and reports to the operator.
**Outcome measure.** Every trade is traceable to a news URL; the account never breaches its risk limits; the operator can see and tune behaviour by email and dashboard.

## Functional
- FR1 Ingest news (SEC EDGAR 8-K/6-K, Alpaca News, wire RSS, macro calendar); store every raw item with URL; dedupe across sources.
- FR2 Score each item (LLM): ticker, event type, long|skip, materiality, novelty, horizon<=3d. conviction = materiality x novelty x source_trust. Trade only if conviction >= rule threshold.
- FR3 Thesis (3-5 sentences, cites news URL, expected move, exit plan) per trade; post-mortem per closed trade.
- FR4 Three scheduled jobs (IST): 18:30 pre-open, 23:00 mid-session, 01:45 pre-close; all idempotent.
- FR5 Learning: per-source Beta trust; win = beat SPY over the holding period; clamp [0.2,1.0]; versioned.
- FR6 Email: daily report to squad_1; inbound rule changes only from squad_1 with DKIM+SPF pass; reply to confirm; all other mail logged and listed as "received, not acted on".
- FR7 Dashboards (3 secret-link views: operator, one family, summary), reading Supabase.
- FR8 Dry-run mode replays yesterday's news without placing orders.

## Non-functional / hard constraints (enforced in plain code)
- NFR1 Paper endpoint only; refuse to start on a live URL or live-looking key.
- NFR2 On startup set max_margin_multiplier=1, shorting off; long-only.
- NFR3 <=10% equity per stock, checked before orders and after fills; size 5-8% of equity from CASH; keep 5% cash floor.
- NFR4 No news link, no trade. Exit within 3 trading days; all flat before close 18 Dec 2026.
- NFR5 Stop-loss -4% per position; portfolio drawdown >=5% from $100,000 halts buys.
- NFR6 Parameters in a versioned `rules` table; each trade stores its rule version.
- NFR7 Rule changes by email can only adjust an allowlisted set of parameters within hard bounds, and can never enable live trading or remove the paper check.
- NFR8 Log tokens and cost for every LLM call.

## Out of scope
Live trading, shorting, options, margin, any non-US-listed security, investment advice.

## Open questions (need the human)
Conviction threshold default (proposed 0.35); real family ownership percentages (seeded as placeholders); model choice (Gemini via OpenRouter is the default, Claude supported).
