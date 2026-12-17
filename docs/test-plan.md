# Golden test plan

Expected results live in `tests/golden/cases.json` (written down first, not derived from the code).

| Group | Marker | What it proves | Where |
|---|---|---|---|
| Functional | `functional` | Each rule does what the brief says: sizing from cash, 5-8% size, 10% cap, 5% cash floor, no-news-no-trade, conviction bar, 5% drawdown halt, day-3 exit, Friday flatten, sender verification, bounded rule changes, paper-only guard, score parsing, market checks, portfolio limits | `tests/golden/test_golden_cases.py` |
| Non-functional | `nonfunctional` | Performance (20k gate decisions < 1 s; 1,500 news items ingested < 5 s), idempotent re-runs, determinism and a 5,000-case randomised cap/floor property test, resilience (source outage, LLM outage, broker rejection, price-feed failure, dead link), security (no secrets in git, paper-only, constant-time tokens, prompt injection), LLM cost cap | `tests/golden/test_nonfunctional.py` |
| Edge | `edge` | Exact boundaries (+12% / -3% / $2 / $5M / 35% conviction / 95,000 equity), zero/negative inputs, lookalike domains and forged headers, holiday gaps, US time-zone date, headline dedupe, verbatim-quote matching, invented AI numbers | `tests/golden/test_golden_cases.py`, `test_edge_extra.py` |
| Live smoke | `live` | Deployed dashboard links and scoping, 404 on bad tokens, paper account locked down, anon DB key denied, live book obeys 10% cap and long-only (read-only) | `tests/golden/test_live_smoke.py` (`LIVE=1 pytest -m live`) |

Run: `pytest -q` (everything offline) · `pytest -m functional|edge|nonfunctional` · `LIVE=1 pytest -m live`.

`tests/golden/test_instructions.py` covers condition changes by email: pause/resume, close-all (one-shot, clears itself, buying stays paused), blocked tickers and sectors, cash-floor changes, malformed instructions rejected, unverified senders ignored, and the report showing the reason and instructions in force.
