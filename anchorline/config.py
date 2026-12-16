"""Settings from env, plus the paper-only startup guard (plain code, not configurable via rules)."""
from __future__ import annotations
import os
from dataclasses import dataclass

PAPER_URL = "https://paper-api.alpaca.markets"
DATA_URL = "https://data.alpaca.markets"
START_EQUITY_CENTS = 100_000_00


class LiveTradingRefused(RuntimeError):
    pass


def normalize_base_url(base_url: str) -> str:
    """Accept 'https://paper-api.alpaca.markets' or '.../v2'; the client appends /v2 itself."""
    url = (base_url or "").strip().rstrip("/")
    return url[:-3] if url.endswith("/v2") else url


def assert_paper_only(base_url: str, key_id: str) -> None:
    """Refuse to start unless the endpoint is exactly the paper host and the key is a paper key."""
    url = normalize_base_url(base_url)
    if url != PAPER_URL:
        raise LiveTradingRefused(f"ALPACA_BASE_URL must be {PAPER_URL}, got {base_url!r}")
    if not key_id:
        raise LiveTradingRefused("ALPACA_KEY_ID missing")
    # Alpaca paper key ids start with 'PK'; live keys start with 'AK'.
    if key_id.startswith("AK"):
        raise LiveTradingRefused("ALPACA_KEY_ID looks like a LIVE key (AK...)")
    if not key_id.startswith("PK"):
        raise LiveTradingRefused("ALPACA_KEY_ID does not look like a paper key (PK...)")


@dataclass(frozen=True)
class Settings:
    alpaca_base_url: str
    alpaca_key_id: str
    alpaca_secret: str
    dry_run: bool
    sec_user_agent: str
    claude_model: str

    @classmethod
    def from_env(cls) -> "Settings":
        s = cls(
            alpaca_base_url=os.environ.get("ALPACA_BASE_URL", PAPER_URL),
            alpaca_key_id=os.environ.get("ALPACA_KEY_ID", ""),
            alpaca_secret=os.environ.get("ALPACA_SECRET_KEY", ""),
            dry_run=os.environ.get("DRY_RUN", "0") == "1",
            sec_user_agent=os.environ.get("SEC_USER_AGENT", ""),
            claude_model=os.environ.get("CLAUDE_MODEL", ""),
        )
        assert_paper_only(s.alpaca_base_url, s.alpaca_key_id)
        return s
