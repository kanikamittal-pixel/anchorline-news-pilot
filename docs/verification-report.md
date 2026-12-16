# Verification report (draft, awaiting approval) - covers built parts only

Run: `pytest -q` -> 59 passed (risk gate 20, news 9, llm 15, email verify 13, plus helpers).
Live checks performed: Alpaca paper account read and lockdown verified; EDGAR (200 filings), wire RSS (60 items), macro calendar (no events 16-18 Dec); Supabase service-role reads/writes OK, anon key denied (401); one live Gemini scoring call OK; dashboard links 200 and wrong/cross tokens 404; Family 07 page shows only Family 07.
Not verified yet: any order placement, entries/exits end to end, email send/receive, idempotent re-run of full jobs, dry-run, scheduler timing. These are release blockers (gate: G-all green).
Known gaps: LLM cost shows $0.00 on the one live call (OpenRouter reported zero; check real spend); per-run LLM item cap (T7) and post-fill cap check (T9) not implemented.

## Update 2026-12-16
`pytest`: 71 passed (risk gate, news, LLM, email verification, jobs: idempotent entry, final-day no-buy, stop/day-3/Friday exits,
post-fill trim, impersonation ignored, bounded rules diff, quiet-day report). Live: dry-run on GitHub Actions OK; one live
mid-session run placed two paper orders. Not yet verified live: pre-close exit path, daily email send, inbound reply path.
Gates remain PENDING human approval.
