"""Source trust = mean of Beta(alpha, beta), clamped to [0.2, 1.0]. Updates arrive in the learning step."""
from __future__ import annotations

# (alpha, beta) priors: primary filings > wires > aggregator.
PRIORS = {"edgar": (8.0, 2.0), "globenewswire": (6.0, 4.0), "businesswire": (6.0, 4.0),
          "prnewswire": (6.0, 4.0), "alpaca": (5.0, 5.0), "macro": (7.0, 3.0)}
DEFAULT_PRIOR = (4.0, 6.0)
TRUST_MIN, TRUST_MAX = 0.2, 1.0


def trust_value(alpha: float, beta: float) -> float:
    return min(TRUST_MAX, max(TRUST_MIN, alpha / (alpha + beta)))


def prior_trust(source: str) -> float:
    return trust_value(*PRIORS.get(source, DEFAULT_PRIOR))


def current_trust(store, source: str) -> float:
    row = store.latest_trust(source)
    return trust_value(row[0], row[1]) if row else prior_trust(source)


def update_trust(store, source: str, beat_spy: bool, trade_id: str) -> float:
    """Beta update: win (trade beat SPY over the same holding period) -> alpha+1, else beta+1. Versioned rows."""
    row = store.latest_trust(source)
    a, b, v = row if row else (*PRIORS.get(source, DEFAULT_PRIOR), 0)
    a, b = (a + 1, b) if beat_spy else (a, b + 1)
    t = trust_value(a, b)
    store.add_trust(source, a, b, t, v + 1, trade_id)
    return t
