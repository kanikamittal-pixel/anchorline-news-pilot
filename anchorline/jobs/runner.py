"""CLI: python -m anchorline.jobs.runner {preopen|midsession|preclose|stops|dryrun} [--force]

Every job is idempotent: a run keyed by (job, ET date) that already succeeded is skipped unless --force; the
underlying writes are also idempotent (trade_id / client_order_id), so a crash-and-rerun never double-trades.
"""
from __future__ import annotations
import json, os, sys, time, traceback
from datetime import date, datetime, timezone
from anchorline import ctx as ctxmod
from anchorline.clock import ET, FINAL_DAY
from anchorline.email.inbox import process_inbox
from anchorline.email.verify import ALLOWED_SENDER
from anchorline.jobs.common import ingest_and_score, update_equity_and_halt
from anchorline.report import build_report
from anchorline.trading.entries import run_entries
from anchorline.trading.exits import clear_flatten_when_done, run_exits
from anchorline.trading.reconcile import reconcile


def _entries(c):
    r = ingest_and_score(c)
    c.rules = ctxmod.rules_from_store(c.store)
    return r, run_entries(c, r["scored"], r["titles"], r["summaries"])


def preopen(c) -> dict:
    out = {"inbox": process_inbox(c)}
    c.rules = ctxmod.rules_from_store(c.store)           # apply rule changes before scoring/gating
    reconcile(c); update_equity_and_halt(c)
    r, entries = _entries(c)
    out.update(news={**{k: r[k] for k in ("fetched", "new", "unscored", "capped", "errors")}, "scored": len(r["scored"]),
                     "positive": sum(1 for s in r["scored"] if s.score.direction == "long")}, entries=entries)
    if not c.dry_run and c.gmail:
        subj, body = build_report(c, out["news"])
        c.gmail.send(ALLOWED_SENDER, subj, body)
        out["report_sent"] = True
    return out


def midsession(c) -> dict:
    reconcile(c); update_equity_and_halt(c)
    exits = run_exits(c, check_time_exits=False)         # stops only mid-session
    r, entries = _entries(c)
    return {"stops": exits, "entries": entries, "news_errors": r["errors"]}


def preclose(c) -> dict:
    reconcile(c)
    exits = run_exits(c, check_time_exits=True)
    clear_flatten_when_done(c)
    if exits and not c.dry_run:
        for _ in range(6):                               # market sells fill in seconds; poll briefly
            time.sleep(10)
            if reconcile(c)["closed"] >= len(exits) or not c.store.trades_by_status("closing"):
                break
    update_equity_and_halt(c)
    return {"exits": exits, "still_open": [t["ticker"] for t in c.store.trades_by_status("open", "closing")]}


def stops(c) -> dict:
    """Hourly stop-loss sweep during the session (no LLM, no new entries)."""
    res = reconcile(c)
    clear_flatten_when_done(c)
    update_equity_and_halt(c)                                 # refresh NAV on the dashboard and re-check the drawdown halt every hour
    # Redundancy for the hard deadline: on the final day, late-session sweeps also flatten everything.
    final_sweep = c.today == FINAL_DAY and c.now.hour >= 19
    return {"reconcile": res, "exits": run_exits(c, check_time_exits=final_sweep)}


def dryrun(c) -> dict:
    r, entries = _entries(c)
    return {"note": "dry-run: no orders, no emails, memory store", "fetched": r["fetched"], "scored": len(r["scored"]), "entries": entries}


JOBS = {"preopen": preopen, "midsession": midsession, "preclose": preclose, "stops": stops, "dryrun": dryrun}
NEEDS_OPEN_MARKET = {"midsession", "preclose", "stops"}   # GitHub cron can run hours late; never act on a closed market


PILOT_END = os.environ.get("PILOT_END_DATE")             # optional kill date (YYYY-MM-DD); unset = keep running after the window


def window_over(now: datetime | None = None) -> bool:
    return bool(PILOT_END) and (now or datetime.now(timezone.utc)).astimezone(ET).date() > date.fromisoformat(PILOT_END)


def run_job(job: str, force: bool = False) -> dict:
    """Run one job once and return its result payload (also used by the always-on scheduler loop)."""
    if job == "inbox":                                     # any day, any hour: read and act on mail from the approved sender
        c = ctxmod.build(dry_run=False)
        return {"job": job, "status": "ok", "result": process_inbox(c), "errors": {}}
    if window_over() and job != "dryrun":                  # after the window the book stays flat; the dashboard keeps showing the final state
        return {"job": job, "skipped": "pilot window ended"}
    c = ctxmod.build(dry_run=(job == "dryrun"))
    c.alpaca.lock_down_account()                          # long-only, no margin, verified, every run
    if c.today not in c.calendar:
        return {"job": job, "skipped": "not a trading day", "date": c.today.isoformat()}
    key = c.today.isoformat() if job != "stops" else f"{c.today.isoformat()}T{c.now.hour:02d}"
    if job in NEEDS_OPEN_MARKET and not c.alpaca.clock().get("is_open"):
        return {"job": job, "skipped": "market closed (late or early trigger)", "run_key": key}
    if job == "preopen" and c.now.astimezone(ET).hour >= 16:
        return {"job": job, "skipped": "too late for pre-open", "run_key": key}
    if job != "dryrun" and not force and c.store.run_done(job, key):
        return {"job": job, "skipped": "already done", "run_key": key}
    start = datetime.now(timezone.utc)
    try:
        out = JOBS[job](c); status, errs = "ok", {}
    except Exception as ex:  # noqa: BLE001
        out, status, errs = {}, "error", {"error": f"{type(ex).__name__}: {ex}", "tb": traceback.format_exc()[-1500:]}
    if job != "dryrun":
        c.store.record_run(job, key, start, datetime.now(timezone.utc), status, errs)
    return {"job": job, "status": status, "result": out, "errors": errs}


def main(argv: list[str]) -> int:
    job = argv[0] if argv else ""
    if job not in JOBS:
        print(f"usage: runner.py {{{'|'.join(JOBS)}}} [--force]"); return 2
    res = run_job(job, force="--force" in argv)
    print(json.dumps(res, default=str, indent=2))
    return 1 if res.get("status") == "error" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
