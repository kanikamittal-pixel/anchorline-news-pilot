# Anchorline News Pilot

Autonomous, news-driven, long-only **paper** trading pilot on Alpaca. Built following the SDLC Agent workflow: see `docs/SDLC-STATUS.md` for stage gates (all approvals are the human's).

Status: risk gate, Alpaca client, news ingestion, LLM scoring, Supabase, email groundwork and dashboard are built and tested. Scheduled jobs, workflows and reporting are in progress: see `docs/implementation-plan.md`.

## Setup
```bash
uv venv --python 3.12 && uv pip install -e ".[dev]"
cp .env.example .env     # fill in values; .env is gitignored
.venv/bin/python -m pytest -q
```
Env vars: see `.env.example`. Apply the database: `python scripts/seed_db.py`. Authorise the mailbox once: `python scripts/gmail_auth.py`.
Dashboard: `cd dashboard && npm install && npm run dev` (set `KARTHIK_TOKEN`, `ANAND_TOKEN`, Supabase vars).

## Running jobs locally
```
set -a; source .env; set +a
python -m anchorline.jobs.runner dryrun        # replays recent news, memory store, NO orders, NO emails
python -m anchorline.jobs.runner preopen|midsession|preclose [--force]
```
Scheduled by `.github/workflows/jobs.yml` (13:00, 17:30, 20:15 UTC Mon-Fri). Actions secrets: see `.env.example`.
