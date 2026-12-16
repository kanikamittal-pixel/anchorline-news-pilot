# Data model (draft, awaiting approval)

Authoritative DDL: `supabase/migrations/001_schema.sql`, grants in `002_grants.sql`. Postgres on Supabase; server-side access only.

| Table | Purpose | Key |
|---|---|---|
| news_items | every raw item with URL, source, tickers, `dup_of` | id (hash of canonical URL) |
| events | scored items and the trade/skip decision with reason | id |
| rules | versioned parameter sets (JSON) | version |
| trades | trade_id, client_order_id, ticker, news_url/ts/source, reason, rule_version, entry/exit, qty, pnl, spy_return, status | trade_id; CHECK news_url <> '' |
| source_trust | versioned Beta(alpha,beta) per source | id |
| emails | in/out, verified, acted_on, reason | id |
| costs | per-call tokens and USD, `priced` flag | (day,purpose) rows |
| families | 14 families, ownership %, dashboard token | id |
| runs | job, run_key, status, errors; UNIQUE(job,run_key) gives idempotency | id |
| equity_snapshots | daily NAV and SPY NAV, halted flag | day |

Integrity rules: a trade cannot exist without a news URL and a rule version; a run key is unique; re-inserting a news item or trade is a no-op. RLS is on for every table and only `service_role` has grants, so the public key cannot read data (verified: 401).
Money is stored as numeric; the risk gate currently uses floats for USD comparison (see Threat/risk register R-5).
