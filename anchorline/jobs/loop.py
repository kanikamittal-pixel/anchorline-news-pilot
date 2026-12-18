"""Always-on scheduler loop. GitHub's cron trigger can run hours late, so one long-running job wakes every minute,
works out which jobs are due (US/Eastern clock), and runs them in-process. It hands over to a successor run before
it ends (see .github/workflows/scheduler.yml). All jobs are idempotent, so overlaps and retries are harmless.

python -m anchorline.jobs.loop --minutes 330
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from anchorline.clock import ET
from anchorline.jobs.runner import window_over

# (job, earliest ET time, latest ET time). Windows are generous so a late start still catches up.
WINDOWS = {
    "preopen":    ((7, 0),  (15, 30)),     # report + entries; after 16:00 ET it is skipped by the job itself
    "midsession": ((11, 30), (15, 0)),
    "preclose":   ((14, 15), (15, 50)),     # must land before the 16:00 ET close
}
STOPS_MINUTE = 47                            # hourly stop sweep during the session
STOPS_HOURS = range(10, 16)
RETRY_AFTER = timedelta(minutes=6)
INBOX_EVERY = timedelta(minutes=10)           # mail is checked around the clock, weekends included
MAX_ATTEMPTS = 4


def due_jobs(now_utc: datetime, done: set[str], last_try: dict[str, datetime], attempts: dict[str, int]) -> list[str]:
    """Pure: which jobs should be attempted now. `done` holds keys like 'preopen:2026-12-17'."""
    et = now_utc.astimezone(ET)
    if et.weekday() > 4 or window_over(now_utc):
        return []
    day = et.date().isoformat(); hm = (et.hour, et.minute); out = []

    def ready(key: str) -> bool:
        if key in done or attempts.get(key, 0) >= MAX_ATTEMPTS:
            return False
        t = last_try.get(key)
        return t is None or now_utc - t >= RETRY_AFTER

    for job, (lo, hi) in WINDOWS.items():
        k = f"{job}:{day}"
        if lo <= hm <= hi and ready(k):
            out.append(job)
    if et.hour in STOPS_HOURS and et.minute >= STOPS_MINUTE and ready(f"stops:{day}T{et.hour:02d}"):
        out.append("stops")
    return out


def start_successor() -> bool:
    """Queue the next scheduler run (workflow_dispatch starts within seconds; the concurrency group holds it until we exit)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        return False
    r = subprocess.run(["gh", "workflow", "run", "scheduler.yml", "-R", repo, "--ref", "main"], capture_output=True, text=True)
    return r.returncode == 0


def run(minutes: int, tick: float = 60.0, runner=None, now=lambda: datetime.now(timezone.utc), sleep=time.sleep,
        handover_after: int | None = None, handover=start_successor) -> None:
    from anchorline.jobs import runner as rn
    runner = runner or rn.run_job
    begin = now(); end = begin + timedelta(minutes=minutes); handed = False
    last_inbox = None
    done: set[str] = set(); last_try: dict[str, datetime] = {}; attempts: dict[str, int] = {}
    print(json.dumps({"loop": "start", "until": end.isoformat()}), flush=True)
    while now() < end:
        t = now(); et = t.astimezone(ET); day = et.date().isoformat()
        if window_over(t):
            print(json.dumps({"loop": "pilot window ended, stopping"}), flush=True); return
        if handover_after is not None and not handed and t - begin >= timedelta(minutes=handover_after):
            handed = True
            print(json.dumps({"loop": "handover", "ok": handover()}), flush=True)
        if last_inbox is None or t - last_inbox >= INBOX_EVERY:
            last_inbox = t
            try:
                r = runner("inbox"); seen = (r.get("result") or {}).get("seen") if isinstance(r, dict) else None
                if seen:
                    print(json.dumps({"at": t.isoformat(), "job": "inbox", "result": r.get("result")}, default=str), flush=True)
            except Exception as ex:  # noqa: BLE001
                print(json.dumps({"at": t.isoformat(), "job": "inbox", "error": f"{type(ex).__name__}: {ex}"}), flush=True)
        for job in due_jobs(t, done, last_try, attempts):
            key = f"{job}:{day}" if job != "stops" else f"stops:{day}T{et.hour:02d}"
            last_try[key] = t; attempts[key] = attempts.get(key, 0) + 1
            try:
                res = runner(job)
            except Exception as ex:  # noqa: BLE001
                res = {"job": job, "status": "error", "errors": {"error": f"{type(ex).__name__}: {ex}"}}
            skipped = res.get("skipped", "")
            if res.get("status") == "ok" or skipped in ("already done", "not a trading day", "too late for pre-open"):
                done.add(key)
            print(json.dumps({"at": t.isoformat(), "job": job, "attempt": attempts[key], "status": res.get("status"), "skipped": skipped or None,
                              "errors": res.get("errors") or None}, default=str), flush=True)
        sleep(tick)
    print(json.dumps({"loop": "end"}), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--minutes", type=int, default=330); ap.add_argument("--handover-after", type=int, default=300)
    a = ap.parse_args(); run(a.minutes, handover_after=a.handover_after)
