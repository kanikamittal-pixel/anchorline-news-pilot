"""Rules diff: validate a proposed parameter change against an allowlist with hard bounds.

Bounds only let the operator TIGHTEN risk (or tune conviction). Anything outside the allowlist
(base URL, live mode, margin, shorting, paper check) is rejected: those are not rule parameters.
"""
from __future__ import annotations
from dataclasses import replace
from anchorline.risk.gate import RuleParams

BOUNDS = {
    "max_position_pct": (0.01, 0.10), "size_min_pct": (0.01, 0.08), "size_max_pct": (0.02, 0.08),
    "cash_floor_pct": (0.05, 0.50), "stop_loss_pct": (0.01, 0.04), "drawdown_halt_pct": (0.01, 0.05),
    "conviction_threshold": (0.05, 0.95), "max_hold_days": (1, 3),
    "min_price": (2.0, 100.0), "min_avg_dollar_volume": (5e6, 1e9), "max_move_pct": (1.0, 12.0), "min_move_pct": (-3.0, 0.0),
    "max_open_positions": (1, 8), "max_new_trades_per_day": (1, 4), "daily_loss_halt_pct": (0.005, 0.03),
}


INT_PARAMS = {"max_hold_days", "max_open_positions", "max_new_trades_per_day"}


import re
BOOL_PARAMS = {"paused", "flatten_now"}
LIST_PARAMS = {"blocked_tickers": (re.compile(r"^[A-Z][A-Z.]{0,5}$"), 20), "blocked_sectors": (re.compile(r"^[a-z][a-z &/-]{2,30}$"), 10)}


def _special(k, v):
    if k in BOOL_PARAMS:
        if isinstance(v, bool):
            return v
        if str(v).strip().lower() in ("true", "yes"): return True
        if str(v).strip().lower() in ("false", "no"): return False
        raise ValueError("not a boolean")
    pat, cap = LIST_PARAMS[k]
    items = [str(x).strip().upper() if k == "blocked_tickers" else str(x).strip().lower() for x in (v if isinstance(v, list) else [v])]
    if not items or len(items) > cap or not all(pat.match(i) for i in items):
        raise ValueError("invalid list")
    return sorted(set(items))


def validate_diff(proposed: dict, current: RuleParams) -> tuple[dict, dict[str, str]]:
    """Returns (accepted, rejected{param: reason}). Accepted set always yields a consistent RuleParams."""
    ok, bad = {}, {}
    for k, v in (proposed or {}).items():
        if k in BOOL_PARAMS or k in LIST_PARAMS:
            try:
                ok[k] = _special(k, v)
            except ValueError as ex:
                bad[k] = str(ex)
            continue
        if k not in BOUNDS:
            bad[k] = "not an adjustable parameter"; continue
        try:
            x = int(v) if k in INT_PARAMS else float(v)
        except (TypeError, ValueError):
            bad[k] = "not a number"; continue
        lo, hi = BOUNDS[k]
        if not lo <= x <= hi:
            bad[k] = f"outside allowed range {lo}..{hi}"; continue
        ok[k] = x
    if ok.get("flatten_now"):
        ok["paused"] = True                      # close-all also stops new buying until a resume instruction
    cand = replace(current, **{k: (tuple(v) if isinstance(v, list) else v) for k, v in ok.items()})
    if cand.size_min_pct > cand.size_max_pct:
        for k in ("size_min_pct", "size_max_pct"):
            if k in ok:
                bad[k] = "size_min_pct must be <= size_max_pct"; ok.pop(k)
    return ok, bad
