# Threat model (draft, awaiting approval). STRIDE-style, design-time analysis, not an audit.
Labels: [Confirmed] evidence in repo/tests, [Suspected] needs verification, [Assumption].

| ID | Threat | Mitigation / status |
|---|---|---|
| T1 Spoofing: forged email from "squad_1" changes rules | DKIM must pass for the sender's own domain, SPF pass, single From, only our server's Authentication-Results trusted. [Confirmed] tests in `tests/test_email_verify.py` |
| T2 Elevation: email or prompt tries to enable live trading / margin / shorting | Not rule parameters; allowlist+bounds in `email/rules_diff.py`; paper-only guard in `config.py` and `broker/alpaca.py`. [Confirmed] tests |
| T3 Tampering: prompt injection in news text | News passed as delimited untrusted data; LLM output validated (ticker must be named in the item; clamped). LLM cannot place orders. [Confirmed] |
| T4 Info disclosure: secrets in git | `.env` gitignored; none committed. Keys were pasted in chat during development, so rotate after the pilot. [Confirmed risk, action open] |
| T5 Info disclosure: dashboard links | Long random tokens, noindex, no-store, constant-time compare, family view scoped to one family. Anyone with a link can view it; no login. [Confirmed] / residual risk accepted |
| T6 Info disclosure: database via public key | RLS on, grants only to service_role; anon key returns 401. [Confirmed] |
| T7 DoS/cost: runaway LLM calls | Pre-filter before LLM; per-run item cap planned; cost logged per call. [Suspected: cap not yet implemented] |
| T8 Repudiation: no record of why a trade happened | Trade row stores news URL, thesis, rule version; runs table. [Confirmed schema] |
| T9 Financial: oversized or duplicate orders | Gate caps, cash floor, idempotent client_order_id. [Confirmed unit tests]; post-fill check [not yet built] |
| T10 Supply chain / third-party data | News is untrusted; SEC feed fetched with required User-Agent; Gmail token in Testing mode expires in 7 days. [Assumption] |

R-5 Float USD in the gate: acceptable for sizing with market prices; reconsider with Decimal if rounding ever matters.
