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
}


def validate_diff(proposed: dict, current: RuleParams) -> tuple[dict, dict[str, str]]:
    """Returns (accepted, rejected{param: reason}). Accepted set always yields a consistent RuleParams."""
    ok, bad = {}, {}
    for k, v in (proposed or {}).items():
        if k not in BOUNDS:
            bad[k] = "not an adjustable parameter"; continue
        try:
            x = int(v) if k == "max_hold_days" else float(v)
        except (TypeError, ValueError):
            bad[k] = "not a number"; continue
        lo, hi = BOUNDS[k]
        if not lo <= x <= hi:
            bad[k] = f"outside allowed range {lo}..{hi}"; continue
        ok[k] = x
    cand = replace(current, **ok)
    if cand.size_min_pct > cand.size_max_pct:
        for k in ("size_min_pct", "size_max_pct"):
            if k in ok:
                bad[k] = "size_min_pct must be <= size_max_pct"; ok.pop(k)
    return ok, bad
