# Implementation plan (draft, awaiting approval) and build status

Order follows the brief. Status is factual as of the last commit.

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Risk gate + Alpaca paper client + paper-only guard | DONE | tests/test_risk_gate.py; account verified locked down (margin 1, shorting off) |
| 2 | News ingestion + dedupe | DONE | tests/test_news.py; live smoke test of EDGAR, wire RSS, macro |
| 3 | LLM scoring, thesis, post-mortem, email parser, cost logging | DONE (Gemini via OpenRouter live-tested once) | tests/test_llm.py |
| 4 | Supabase schema, seed, store | DONE | scripts/seed_db.py; store smoke-tested live |
| 5 | Email: Gmail OAuth transport + sender verification | DONE in code; mailbox authorisation PENDING human consent | tests/test_email_verify.py |
| 6 | Dashboard (3 views) on Vercel | DONE (empty live data) | https://anchorline-dashboard-ebon.vercel.app |
| 7 | Scheduler jobs (preopen, midsession, preclose) + entries/exits/reconcile | NOT STARTED | |
| 8 | GitHub Actions workflows + secrets + merge | NOT STARTED | |
| 9 | Dry-run mode, idempotency tests, day-3/Friday integration tests | NOT STARTED | |
| 10 | Daily report email, rules-diff apply + confirmation reply | NOT STARTED | |
| 11 | Source-trust learning job | NOT STARTED | |
| 12 | README, secret rotation checklist | NOT STARTED | |

Each item merges only with its tests green. Anything touching prompts, models or rules reruns the LLM-side tests.

## Status update 2026-12-16 (evening)
Built and tested: jobs (preopen, midsession, preclose, dryrun), entries/exits/reconcile (post-fill 10% trim, -4% stop,
day-3 exit, 18 Dec flatten, sell id `trade_id-x`), inbox processing + rules-diff apply + confirmation reply, daily report,
Beta trust learning, drawdown halt + alert, per-run LLM cap (40 items, round-robin across sources), Actions workflows + secrets.
Found and fixed while testing: EDGAR boilerplate starved wire/Alpaca news of the LLM budget; OpenRouter BYOK reported cost 0
(real cost is `cost_details.upstream_inference_cost`).
First live run: midsession 2026-12-16 bought GYRE and LIDR (paper), ~6.5% each.
