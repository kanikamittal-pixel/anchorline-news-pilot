# Deployment plan (draft, awaiting approval)

- Repo: private GitHub `kanikamittal-pixel/anchorline-news-pilot`. Scheduled workflows only fire from the default branch (`main`).
- Secrets (GitHub Actions): ALPACA_KEY_ID, ALPACA_SECRET_KEY, SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENROUTER_API_KEY, LLM_MODEL, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GMAIL_REFRESH_TOKEN, SEC_USER_AGENT. Never in git.
- Cron (UTC): `0 13 * * 1-5`, `30 17 * * 1-5`, `15 20 * * 1-5`. Jobs self-check the Alpaca clock/calendar and exit cleanly on non-trading days.
- Dashboard: Vercel project `anchorline-dashboard`, env KARTHIK_TOKEN, ANAND_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_KEY.
- Release gate: all tests green; dry-run replay clean; operator reviews first pre-open report before the first live-paper session.
- Rollback / kill switch: disable the workflows in GitHub, or set `halted` via a rules change; positions can be closed from the Alpaca paper dashboard.
- After the pilot (19 Dec): rotate Alpaca, Supabase, OpenRouter, Google keys that were shared in chat.
