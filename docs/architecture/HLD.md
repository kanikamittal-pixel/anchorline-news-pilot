# High-level design (draft, awaiting approval)

```
GitHub Actions cron (UTC) -> Python jobs (anchorline/) -> Alpaca PAPER API
                                   |        |-> LLM via OpenRouter (Gemini) / Anthropic
                                   |        |-> Gmail API (OAuth) send/read
                                   v
                              Supabase (Postgres)  <-  Next.js dashboard on Vercel (token-gated)
```

Principle (from the SDLC Agent): **code owns state, limits and approvals; the LLM only proposes.** The LLM proposes a score or text; plain code decides whether any order is allowed.

Components and boundaries
- `risk/` pure functions: the only path to an order. `broker/alpaca.py` re-checks paper-only and refuses live hosts.
- `news/` adapters isolated per source; one failing source never stops the others.
- `llm/` validates every model reply in code (ticker must be named by the item, values clamped, horizon capped, text checked for URL/numbers) with deterministic template fallbacks.
- `email/verify.py` trusts only the receiving server's Authentication-Results and requires DKIM for the sender's own domain.
- `store/` Memory (tests, dry run) and Supabase backends behind one interface.
- Dashboard: server-rendered, secret-token routes, no client access to the database.

Timing: jobs run on US/Eastern trading dates (Alpaca calendar). GitHub cron can start late, so jobs are idempotent by `runs(job,run_key)` and `client_order_id = trade_id` (sells use `trade_id-x`).
See ADRs for the choices that were made and why.
