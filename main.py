#!/usr/bin/env python3
"""BTC Ledger entry - PLH-B "patient leader hold" (submission version).

Adopted 2026-12-08 by the user's explicit instruction to choose
the version that can generate returns, overriding experiment 3's
pre-registered synthetic floor (see TUNING.md, adoption note).
This file is patient_bot.py's PLH-B configuration with the
parameters fixed as constants, because the grader runs
`python3 -P -s /bot/main.py` with no arguments. No parameter
value or decision logic differs from the evaluated PLH-B.

Rules (PLH-B):
  - Slow momentum only: 16-candle (4 h) return, exact Fractions.
    Leader = highest slow return.
  - Entry (flat, on the leader's own line, outside cooldown):
    leader slow > +1.2% -> one buy of 60% of total holdings.
    No add-ons ever.
  - Exits (sell 100% on the held asset's own line) only:
    shock (equity drawdown from peak >= 6%, then 48-step buy
    cooldown) or rotation (a rival's slow return beats the
    held asset's by > 4%).
  - No trailing stop, no fast-momentum exit, no momentum exit.
  - One pending order at a time, exactly as v1.
Deterministic: no randomness, no network, no wall clock.
Python 3 standard library only.
"""

import json
import sys
from fractions import Fraction

ASSETS = ("ETH", "SOL", "RAY")
STEP_MS = 15 * 60_000
SCALE = 10 ** 12
START_CASH = 10 ** 12
FEE_NUM, FEE_DEN = 9970, 10000

LOOKBACK_SLOW = 16
ENTRY_SLOW_MIN = Fraction(12, 1000)   # leader slow > +1.2%
ROTATE_MARGIN = Fraction(4, 100)      # rival slow - held slow > 4%
DD_COOLDOWN = 48                      # steps with no buying after shock

ENTRY_PCT = 60                        # PLH-B entry sizing
SHOCK_DD = Fraction(6, 100)           # PLH-B shock exit: 6%


def _value(qty, price):
    return qty * price // SCALE


class Bot:
    def __init__(self):
        self.closes = {a: [] for a in ASSETS}
        self.latest_close = {}
        self.cash = START_CASH
        self.pos = {a: 0 for a in ASSETS}
        self.pending = {}
        self.peak_equity = START_CASH
        self.step_t = None
        self.step_index = -1
        self.cooldown_until = -1

    def _equity(self):
        e = self.cash
        for a in ASSETS:
            if self.pos[a] and a in self.latest_close:
                e += _value(self.pos[a], self.latest_close[a])
        return e

    def _apply_pending(self, asset, t, open_price):
        pend = self.pending.pop(asset, None)
        if pend is None:
            return
        side, decided_t, amount = pend
        if t != decided_t + STEP_MS:
            return  # rejected (no candle at the next step)
        if side == "buy":
            qty = (amount * FEE_NUM // FEE_DEN) * SCALE // open_price
            if qty <= 0:
                return
            self.cash -= amount
            self.pos[asset] += qty
        else:
            qty = min(amount, self.pos[asset])
            if qty <= 0:
                return
            proceeds = _value(qty, open_price) * FEE_NUM // FEE_DEN
            self.cash += proceeds
            self.pos[asset] -= qty

    @staticmethod
    def _ret(series, lookback):
        if len(series) <= lookback or series[-1 - lookback] <= 0:
            return None
        return Fraction(series[-1], series[-1 - lookback]) - 1

    def _slow(self):
        mom = {}
        for a in ASSETS:
            s = self._ret(self.closes[a], LOOKBACK_SLOW)
            if s is not None:
                mom[a] = s
        return mom

    def _decide_buy(self, asset, t, equity):
        spend = equity * ENTRY_PCT // 100
        reserved = sum(p[2] for p in self.pending.values() if p[0] == "buy")
        if spend <= 0 or spend > self.cash - reserved:
            return {"action": "hold"}
        self.pending[asset] = ("buy", t, spend)
        return {"action": "buy", "pct": ENTRY_PCT}

    def _decide_sell_all(self, asset, t, equity):
        qty = equity * SCALE // self.latest_close[asset]
        qty = min(qty, self.pos[asset])
        if qty <= 0:
            return {"action": "hold"}
        self.pending[asset] = ("sell", t, qty)
        return {"action": "sell", "pct": 100}

    def decide(self, candle):
        asset = candle["asset"]
        t = candle["t"]
        if t != self.step_t:
            self.step_t = t
            self.step_index += 1
        self._apply_pending(asset, t, candle["open"])
        self.closes[asset].append(candle["close"])
        self.latest_close[asset] = candle["close"]

        equity = self._equity()
        if equity > self.peak_equity:
            self.peak_equity = equity
        drawdown = Fraction(0)
        if self.peak_equity > 0 and equity < self.peak_equity:
            drawdown = Fraction(self.peak_equity - equity, self.peak_equity)

        if self.pending:
            return {"action": "hold"}

        mom = self._slow()

        if self.pos[asset] > 0:
            # 1) Hard shock exit (family's only protective exit).
            if drawdown >= SHOCK_DD:
                ans = self._decide_sell_all(asset, t, equity)
                if ans["action"] == "sell":
                    self.cooldown_until = self.step_index + DD_COOLDOWN
                return ans
            # 2) Rotation exit: a rival displaces the held asset
            #    by more than ROTATE_MARGIN of slow momentum.
            if asset in mom:
                for other in ASSETS:
                    if other != asset and other in mom:
                        if mom[other] - mom[asset] > ROTATE_MARGIN:
                            return self._decide_sell_all(asset, t, equity)
            return {"action": "hold"}

        if any(self.pos[a] > 0 for a in ASSETS):
            return {"action": "hold"}

        # Flat: enter the slow-momentum leader, on its own line.
        if self.step_index < self.cooldown_until:
            return {"action": "hold"}
        if asset not in mom or len(mom) < 2:
            return {"action": "hold"}
        leader = sorted(mom.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        if leader != asset:
            return {"action": "hold"}
        if mom[asset] > ENTRY_SLOW_MIN:
            return self._decide_buy(asset, t, equity)
        return {"action": "hold"}


def _parse(line):
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(c, dict):
        return None
    asset, t = c.get("asset"), c.get("t")
    if asset not in ASSETS or type(t) is not int:
        return None
    candle = {"asset": asset, "t": t}
    for key in ("open", "high", "low", "close"):
        v = c.get(key)
        if not (isinstance(v, str) and v.isascii() and v.isdigit()
                and len(v) <= 20):
            return None
        candle[key] = int(v)
    if candle["open"] <= 0 or candle["close"] <= 0:
        return None
    return candle


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        candle = _parse(line)
        ans = bot.decide(candle) if candle is not None else {"action": "hold"}
        out.write(json.dumps(ans, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
