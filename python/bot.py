"""Quality Momentum — small-gross intraday momentum bot for predicted.gg.

Original strategy written for predicted-stocks-race-01 (make.fun).
Runs outside the sandbox on the entrant's machine, once per tick (hourly).

Idea
----
Score a liquid US universe (SPY, QQQ, AAPL, NVDA, MSFT) by a blend of
intraday return since the open and the trailing one-hour drift, using
public 5-minute bars. Hold only the names with a positive score, sized
in proportion to score, with total gross capped near 4.5% of equity so
the gamma=10 MPPM variance penalty stays tiny. Rebalance hourly toward
the target weights; flatten everything shortly before the close so the
day's result is locked in cash. Long only, no leverage, market orders
with fractional quantities, every race order tagged mf1.<commit8>.<n>.

Environment
-----------
CT_API_KEY              predicted.gg agent key (or PREDICTED_SECRET_FILE)
PREDICTED_SECRET_FILE   JSON file holding {"api_key": ...} (kept outside repo)
RACE_COMMIT8            first 8 hex chars of the submitted commit
STATE_FILE              order counter / log state (default: alongside secret)
FLATTEN=1               sell all stock positions and exit
FORCE=1                 ignore the NYSE session guard (testing only)
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
UNIVERSE = ["SPY", "QQQ", "AAPL", "NVDA", "MSFT"]
GROSS_CAP = 0.045          # total position value / equity, hard ceiling ~5%
MIN_TRADE_USD = 20.0       # ignore dust rebalances below this notional
MAX_NAMES = 3              # hold at most the three strongest names


def load_key() -> str:
    key = os.environ.get("CT_API_KEY", "").strip()
    if key:
        return key
    path = os.environ.get("PREDICTED_SECRET_FILE", "").strip()
    if path:
        with open(path, encoding="utf-8") as fh:
            return str(json.load(fh)["api_key"])
    raise RuntimeError("set CT_API_KEY or PREDICTED_SECRET_FILE")


def api(method: str, path: str, key: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json",
                 "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} {path}: "
                           f"{exc.read().decode(errors='replace')[:300]}") from exc


def intraday_bars(symbol: str) -> list[float]:
    """Today's 5-minute closes from a public chart feed (venue has no quotes)."""
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           "?interval=5m&range=1d")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        doc = json.loads(resp.read().decode())
    result = doc["chart"]["result"][0]
    closes = result["indicators"]["quote"][0]["close"]
    return [float(c) for c in closes if c]


def momentum_score(closes: list[float]) -> float:
    """Blend of return-since-open and trailing-hour drift, vol-damped."""
    if len(closes) < 14:
        return 0.0
    since_open = closes[-1] / closes[0] - 1.0
    last_hour = closes[-1] / closes[-13] - 1.0
    rets = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes))]
    vol = math.sqrt(sum(r * r for r in rets) / len(rets)) or 1e-9
    raw = 0.6 * since_open + 0.4 * last_hour
    return raw / (1.0 + 400.0 * vol)   # damp noisy names, keep the sign


def target_weights(scores: dict[str, float]) -> dict[str, float]:
    ranked = sorted(((s, sym) for sym, s in scores.items() if s > 0),
                    reverse=True)[:MAX_NAMES]
    if not ranked:
        return {"SPY": GROSS_CAP / 3.0}   # quiet tape: token index exposure
    total = sum(s for s, _ in ranked)
    return {sym: GROSS_CAP * s / total for s, sym in ranked}


class State:
    def __init__(self) -> None:
        self.path = os.environ.get(
            "STATE_FILE",
            os.path.expanduser("~/workspace/makefun/predicted-stocks-state.json"))
        self.data = {"seq": 0, "orders": []}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as fh:
                self.data = json.load(fh)
        # Stateless runners (CI) lose the counter file; epoch minutes keep
        # client_order_id suffixes monotonic and unique across restarts.
        self.data["seq"] = max(int(self.data.get("seq", 0)),
                               int(time.time()) // 60)

    def next_id(self, commit8: str) -> str:
        self.data["seq"] += 1
        return f"mf1.{commit8}.{self.data['seq']}"

    def record(self, entry: dict) -> None:
        self.data["orders"].append(entry)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, indent=2)
        os.replace(tmp, self.path)


def place(state: State, key: str, commit8: str, symbol: str,
          side: str, qty: float) -> dict:
    qty = math.floor(qty * 10000) / 10000
    if qty <= 0:
        return {}
    order = {
        "client_order_id": state.next_id(commit8),
        "symbol": symbol,
        "asset_class": "stock",
        "side": side,
        "type": "market",
        "qty": f"{qty:.4f}",
        "time_in_force": "day",
    }
    accepted = api("POST", "/v1/orders", key, order)
    state.record({"at": datetime.now(timezone.utc).isoformat(),
                  "request": order,
                  "order_id": (accepted.get("order") or {}).get("id"),
                  "status": (accepted.get("order") or {}).get("status")})
    print(f"{side} {symbol} qty={qty:.4f} id={order['client_order_id']} "
          f"status={(accepted.get('order') or {}).get('status')}")
    return accepted


def session_open(now: datetime) -> bool:
    """NYSE regular session 14:30-21:00 UTC on weekdays (winter hours)."""
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    return 14 * 60 + 32 <= minutes <= 20 * 60 + 57


def main() -> int:
    now = datetime.now(timezone.utc)
    flatten = os.environ.get("FLATTEN") == "1" or (
        now.hour == 20 and now.minute >= 45 and now.weekday() < 5)
    if not session_open(now) and os.environ.get("FORCE") != "1":
        print(f"[{now.isoformat()}] outside NYSE session, skipping")
        return 0
    key = load_key()
    commit8 = os.environ["RACE_COMMIT8"].strip().lower()
    state = State()

    account = api("GET", "/v1/account", key)
    equity = float(account.get("equity") or 0)
    positions = {}
    for item in api("GET", "/v1/positions", key).get("items", []):
        positions[str(item["symbol"])] = float(item.get("qty") or 0)
    print(f"[{now.isoformat()}] equity={equity:.2f} positions={positions}")

    if flatten:
        for symbol, qty in sorted(positions.items()):
            if qty > 0:
                place(state, key, commit8, symbol, "sell", qty)
            elif qty < 0:
                place(state, key, commit8, symbol, "buy", -qty)
        return 0

    prices, scores = {}, {}
    for symbol in UNIVERSE:
        try:
            closes = intraday_bars(symbol)
        except Exception as exc:  # feed hiccup: skip the name this tick
            print(f"{symbol}: quote feed failed ({exc})", file=sys.stderr)
            continue
        if closes:
            prices[symbol] = closes[-1]
            scores[symbol] = momentum_score(closes)
    if not prices:
        print("no quotes this tick", file=sys.stderr)
        return 1
    weights = target_weights(scores)
    print("scores:", {k: round(v, 5) for k, v in scores.items()})
    print("targets:", {k: round(v, 4) for k, v in weights.items()})

    # Sells first so gross never overshoots while rotating.
    deltas = []
    for symbol in UNIVERSE:
        if symbol not in prices:
            continue
        target_usd = equity * weights.get(symbol, 0.0)
        current_usd = positions.get(symbol, 0.0) * prices[symbol]
        deltas.append((target_usd - current_usd, symbol))
    for delta, symbol in sorted(deltas):
        if abs(delta) < MIN_TRADE_USD:
            continue
        side = "buy" if delta > 0 else "sell"
        qty = abs(delta) / prices[symbol]
        if side == "sell":
            qty = min(qty, positions.get(symbol, 0.0))
        place(state, key, commit8, symbol, side, qty)
        time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
