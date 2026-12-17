from datetime import datetime, timedelta, timezone
from anchorline.jobs import loop

UTC = timezone.utc
def at(h, m=0, day=17): return datetime(2026, 12, day, h, m, tzinfo=UTC)       # Thu 17 Dec 2026 (EST = UTC-5)


def test_nothing_due_before_the_us_morning_and_nothing_on_weekends():
    assert loop.due_jobs(at(11, 0), set(), {}, {}) == []                       # 06:00 ET
    assert loop.due_jobs(at(13, 0, day=19), set(), {}, {}) == []               # Saturday


def test_preopen_due_from_7am_et_and_catches_up_if_the_loop_started_late():
    assert loop.due_jobs(at(12, 0), set(), {}, {}) == ["preopen"]
    assert loop.due_jobs(at(18, 0), set(), {}, {}) == ["preopen", "midsession"]


def test_done_jobs_are_not_repeated_and_failures_retry_with_a_cap():
    assert loop.due_jobs(at(12, 5), {"preopen:2026-12-17"}, {}, {}) == []
    t0 = at(12, 5)
    assert loop.due_jobs(at(12, 8), set(), {"preopen:2026-12-17": t0}, {"preopen:2026-12-17": 1}) == []          # too soon to retry
    assert loop.due_jobs(at(12, 12), set(), {"preopen:2026-12-17": t0}, {"preopen:2026-12-17": 1}) == ["preopen"]
    assert loop.due_jobs(at(13, 0), set(), {"preopen:2026-12-17": t0}, {"preopen:2026-12-17": 4}) == []         # gave up after 4


def test_preclose_window_ends_before_the_close_and_hourly_stops_run_at_minute_47():
    assert "preclose" in loop.due_jobs(at(19, 30), {"preopen:2026-12-17", "midsession:2026-12-17"}, {}, {})
    assert loop.due_jobs(at(21, 30), {"preopen:2026-12-17", "midsession:2026-12-17"}, {}, {}) == []              # 16:30 ET, market closed
    assert "stops" in loop.due_jobs(at(17, 48), {"preopen:2026-12-17", "midsession:2026-12-17"}, {}, {})
    assert "stops" not in loop.due_jobs(at(17, 20), {"preopen:2026-12-17", "midsession:2026-12-17"}, {}, {})


def test_run_loop_executes_due_jobs_once_and_survives_job_errors():
    clock = {"t": at(12, 0)}; calls = []
    def runner(job):
        calls.append(job)
        if job == "preopen" and calls.count("preopen") == 1: raise RuntimeError("boom")
        return {"job": job, "status": "ok"}
    def sleep(s): clock["t"] += timedelta(minutes=1)
    loop.run(minutes=12, tick=60, runner=runner, now=lambda: clock["t"], sleep=sleep)
    assert calls.count("preopen") == 2 and calls.count("midsession") == 0         # failed once, retried after 6 minutes, then done


def test_loop_hands_over_once_to_a_successor_before_it_ends():
    clock = {"t": at(2, 0)}; got = []
    loop.run(minutes=10, tick=60, runner=lambda j: {"status": "ok"}, now=lambda: clock["t"],
             sleep=lambda s: clock.__setitem__("t", clock["t"] + timedelta(minutes=1)), handover_after=6, handover=lambda: got.append(1) or True)
    assert got == [1]


def test_nothing_runs_after_the_pilot_window_and_the_loop_stops():
    assert loop.due_jobs(at(12, 0, day=21), set(), {}, {}) == []                 # Mon 21 Dec, after the 18 Dec end
    from anchorline.jobs import runner
    assert runner.window_over(at(15, 0, day=21)) and not runner.window_over(at(21, 0, day=18))
    calls = []; clock = {"t": at(12, 0, day=21)}
    loop.run(minutes=5, tick=60, runner=lambda j: calls.append(j), now=lambda: clock["t"], sleep=lambda s: None)
    assert calls == []
