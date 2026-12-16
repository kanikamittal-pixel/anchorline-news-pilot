# Low-level design (draft, awaiting approval)

## Job flows (all idempotent; run_key = job + ET date [+ slot])
1. `preopen` (18:30 IST = 13:00 UTC): lock down account -> read inbox (verify sender) -> apply rules diff as new `rules` version -> ingest news since last success -> prefilter -> score -> conviction -> risk gate -> queue orders for the open -> daily email.
2. `midsession` (23:00 IST = 17:30 UTC): ingest -> score -> gate -> enter -> enforce -4% stops.
3. `preclose` (01:45 IST = 20:15 UTC): exits due today (day-3, stop, 18 Dec flatten) -> reconcile fills -> compute pnl and SPY return -> trust update -> post-mortem -> cost log -> equity snapshot.

## Entry algorithm
for each scored long event with conviction >= rules.conviction_threshold, highest first: skip if ticker already held today or halted; `check_buy` (news link, drawdown, conviction, price, caps, cash floor); create trade row (status queued, rule_version) BEFORE sending the order; submit market order with `client_order_id = trade_id`; reconcile fill; post-fill cap check.

## Exit
Day count = trading sessions after entry (calendar from Alpaca). Exit when held >= 2 sessions after entry (entry counts as day 1), or stop hit, or ET date >= 2026-12-18. Sell id = `trade_id-x`.

## Learning
win = trade return > SPY return over the same holding period -> alpha+1 else beta+1; trust = alpha/(alpha+beta) clamped [0.2,1.0]; each update inserts a new `source_trust` version.

## Interfaces
`Store` protocol (`store/base.py`); `LLM.complete(purpose, system, user, max_tokens)`; `Alpaca.submit/positions/account/calendar`; `Gmail.unread/send/mark_read`.

## Failure handling
Source failure -> recorded in `runs.errors`, others continue. LLM invalid output -> one retry then skip. LLM text invalid -> template. Alpaca/Supabase errors -> run marked failed, safe to re-run.
