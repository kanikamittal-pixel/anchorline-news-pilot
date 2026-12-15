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
