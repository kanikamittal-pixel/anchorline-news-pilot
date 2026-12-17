"""Alpaca PAPER client: account, configurations, orders (idempotent by client_order_id), prices."""
from __future__ import annotations
import httpx
from anchorline.config import Settings, DATA_URL, assert_paper_only, normalize_base_url


class Alpaca:
    def __init__(self, s: Settings, client: httpx.Client | None = None):
        assert_paper_only(s.alpaca_base_url, s.alpaca_key_id)
        self.base = normalize_base_url(s.alpaca_base_url)
        self.http = client or httpx.Client(timeout=20, headers={
            "APCA-API-KEY-ID": s.alpaca_key_id, "APCA-API-SECRET-KEY": s.alpaca_secret})

    def _r(self, method: str, url: str, **kw):
        r = self.http.request(method, url, **kw)
        if r.status_code >= 400 and not (r.status_code == 422 and "client_order_id" in r.text):
            r.raise_for_status()
        return r

    def account(self) -> dict:
        return self._r("GET", f"{self.base}/v2/account").json()

    def lock_down_account(self) -> dict:
        """Startup: long-only, no margin."""
        r = self._r("PATCH", f"{self.base}/v2/account/configurations",
                    json={"max_margin_multiplier": "1", "shorting_enabled": False})
        cfg = r.json()
        acc = self.account()   # the config response omits shorting; verify on the account itself
        if acc.get("shorting_enabled") is not False or str(acc.get("multiplier")) != "1":
            raise RuntimeError(f"account not locked down: multiplier={acc.get('multiplier')} shorting={acc.get('shorting_enabled')}")
        return cfg

    def positions(self) -> list[dict]:
        return self._r("GET", f"{self.base}/v2/positions").json()

    def calendar(self, start: str, end: str) -> list[str]:
        r = self._r("GET", f"{self.base}/v2/calendar", params={"start": start, "end": end})
        return [d["date"] for d in r.json()]

    def clock(self) -> dict:
        return self._r("GET", f"{self.base}/v2/clock").json()

    def last_price(self, symbol: str) -> float:
        r = self._r("GET", f"{DATA_URL}/v2/stocks/{symbol}/trades/latest", params={"feed": "iex"})
        return float(r.json()["trade"]["p"])

    def asset(self, symbol: str) -> dict | None:
        r = self.http.get(f"{self.base}/v2/assets/{symbol}")
        return r.json() if r.status_code == 200 else None

    def daily_bars(self, symbol: str, start: str, end: str) -> list[dict]:
        r = self._r("GET", f"{DATA_URL}/v2/stocks/{symbol}/bars",
                    params={"timeframe": "1Day", "limit": 30, "feed": "sip", "start": start, "end": end})
        return r.json().get("bars") or []

    def open_orders(self, symbol: str) -> list[dict]:
        return self._r("GET", f"{self.base}/v2/orders", params={"status": "open", "symbols": symbol}).json()

    def last_sell_fill(self, symbol: str) -> dict | None:
        rows = self._r("GET", f"{self.base}/v2/orders", params={"status": "closed", "symbols": symbol, "direction": "desc", "limit": 10}).json()
        return next((o for o in rows if o["side"] == "sell" and o["status"] == "filled"), None)

    def cancel_symbol_orders(self, symbol: str) -> int:
        n = 0
        for o in self.open_orders(symbol):
            self.http.delete(f"{self.base}/v2/orders/{o['id']}"); n += 1
        return n

    def order_by_client_id(self, coid: str) -> dict | None:
        r = self.http.get(f"{self.base}/v2/orders:by_client_order_id", params={"client_order_id": coid})
        return r.json() if r.status_code == 200 else None

    def submit(self, *, symbol: str, qty: int, side: str, trade_id: str, tif: str = "day",
               stop_price: float | None = None, order_type: str = "market") -> dict:
        """Idempotent: a repeat with the same trade_id returns the existing order."""
        if side not in ("buy", "sell"):
            raise ValueError(side)
        existing = self.order_by_client_id(trade_id)
        if existing:
            return existing
        body = {"symbol": symbol, "qty": str(qty), "side": side, "type": "market",
                "time_in_force": tif, "client_order_id": trade_id}
        if stop_price is not None and side == "buy":        # OTO: the stop leg lives at the broker, independent of our schedulers
            body.update(order_class="oto", time_in_force="gtc", stop_loss={"stop_price": f"{stop_price:.2f}"})
        if order_type == "stop":                              # standalone protective sell stop
            body.update(type="stop", stop_price=f"{stop_price:.2f}", time_in_force="gtc")
        return self._r("POST", f"{self.base}/v2/orders", json=body).json()
