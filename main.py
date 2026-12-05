#!/usr/bin/env python3
"""Ledger Sentinel -- a trend-following bot for the BTC Ledger bounty.

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. It reads one JSON candle line per
asset on stdin and answers each with one JSON decision on stdout.

How it decides
--------------
For every asset it keeps the history of closes (quoted in pBTC) and
watches two moving averages plus a 3-hour momentum reading:

* fast average -- mean of the last FAST_N closes (2 hours);
* slow average -- mean of the last SLOW_N closes (6 hours);
* momentum -- the close now versus the close MOM_N steps ago.

It buys when the asset is in a clear uptrend (fast average above the
slow average and 3-hour momentum above +2%) and it holds nothing in
that asset. The +2% bar matters: a smaller move is mostly 15-minute
noise, and trading noise pays the 0.3% fee over and over. It sells
everything when the trend turns (fast average below the slow average,
3-hour momentum below -1%, or the close falls STOP_PCT below the
highest close since entry -- a trailing stop that caps how much any
single position can drag the equity curve down). After a sale it waits
COOLDOWN steps before buying the same asset again, so a choppy market
cannot make it trade back and forth and bleed the 0.3% fee.

Why this shape: the score is final BTC times (1 - worst drawdown), so
a win is not just finishing ahead -- it is finishing ahead without
ever giving much back. Sizing each new position at BUY_PCT of total
holdings (and never more than one position per asset) keeps at most
three modest positions open, and the trailing stop plus the trend
exit get out of a falling asset instead of riding it down.

Bookkeeping
-----------
The bot never sees its balance, so it tracks its own ledger with the
same exact-integer rules the harness uses: buys and sells fill at the
open of the asset's next candle with a 0.3% fee, a buy spends
floor(E * pct / 100) of total holdings, and a sell of 100% closes the
whole position. A pending order that does not fill at the very next
step is dropped, because the rules say it never fills later.

Everything is deterministic: no randomness, no clock, no network, no
state outside this process. Two runs on the same candles give the same
answers.
"""

import json
import sys

# --- Tunable strategy constants -------------------------------------------
FAST_N = 8        # fast average window, in 15-minute candles (2 hours)
SLOW_N = 24       # slow average window, in 15-minute candles (6 hours)
MOM_N = 12        # momentum lookback, in candles (3 hours)
MOM_ENTER = 0.02   # momentum needed to open a position (+2% over 3 hours)
MOM_EXIT = -0.01   # momentum that closes a position (-1% over 3 hours)
STOP_PCT = 0.02    # trailing stop: sell if close falls 2% under its peak
COOLDOWN = 8       # steps to wait before re-buying an asset just sold
BUY_PCT = 33       # percent of total holdings spent on each new position

# --- Market constants (from the competition rules) -------------------------
STEP_MS = 900000        # 15 minutes between candle closes
SCALE = 10 ** 12        # pBTC per BTC; also 10^-12 units per asset unit
START_PBTC = 10 ** 12   # starting paper money, in pBTC
FEE_NUM = 9970          # 0.3% fee: keep 9970 of every 10000
FEE_DEN = 10000


def value_pbtc(quantity, price_pbtc):
    """Value of a quantity at a price, floored, in pBTC."""
    return (quantity * price_pbtc) // SCALE


class AssetBook:
    """Per-asset history, position and pending order."""

    def __init__(self):
        self.closes = []          # close prices in pBTC, oldest first
        self.position = 0         # quantity held, in 10^-12 units
        self.pending = None       # (kind, spend_or_qty, decision_t)
        self.peak_close = 0       # highest close since the position opened
        self.cooldown_until = 0   # earliest t (ms) a new buy is allowed

    def settle_pending(self, t, open_price):
        """Fill or drop the pending order at this candle's open.

        Returns (balance_delta, filled) where balance_delta is the pBTC
        change to the BTC balance and filled says a trade happened.
        """
        if self.pending is None:
            return 0, False
        kind, amount, decision_t = self.pending
        self.pending = None
        if t != decision_t + STEP_MS:
            # The asset had no candle at the next step: the order never
            # fills, so it is simply dropped.
            return 0, False
        if kind == "buy":
            spend = amount
            quantity = ((spend * FEE_NUM) // FEE_DEN * SCALE) // open_price
            if quantity <= 0:
                return 0, False
            self.position += quantity
            self.peak_close = 0
            return -spend, True
        # sell
        quantity = min(amount, self.position)
        if quantity <= 0:
            return 0, False
        proceeds = (value_pbtc(quantity, open_price) * FEE_NUM) // FEE_DEN
        self.position -= quantity
        return proceeds, True


def main():
    books = {}
    balance = START_PBTC
    latest_close = {}

    def total_holdings():
        total = balance
        for asset, book in books.items():
            if book.position > 0 and asset in latest_close:
                total += value_pbtc(book.position, latest_close[asset])
        return total

    def pending_buy_spend():
        spend = 0
        for book in books.values():
            if book.pending is not None and book.pending[0] == "buy":
                spend += book.pending[1]
        return spend

    def answer_hold():
        sys.stdout.write('{"action":"hold"}\n')
        sys.stdout.flush()

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            answer_hold()
            continue
        try:
            candle = json.loads(line)
            asset = candle["asset"]
            t = int(candle["t"])
            open_price = int(candle["open"])
            close_price = int(candle["close"])
        except (ValueError, KeyError, TypeError):
            answer_hold()
            continue

        book = books.setdefault(asset, AssetBook())

        # 1. Settle any pending order for this asset at this open.
        delta, _filled = book.settle_pending(t, open_price)
        balance += delta

        # 2. Record this candle.
        book.closes.append(close_price)
        latest_close[asset] = close_price
        if book.position > 0 and close_price > book.peak_close:
            book.peak_close = close_price

        # 3. Signals (need a full slow window before trading).
        history = book.closes
        if len(history) < SLOW_N or len(history) < MOM_N:
            answer_hold()
            continue
        fast = sum(history[-FAST_N:]) / FAST_N
        slow = sum(history[-SLOW_N:]) / SLOW_N
        momentum = close_price / history[-MOM_N] - 1.0

        uptrend = fast > slow and momentum > MOM_ENTER
        downtrend = (
            fast < slow
            or momentum < MOM_EXIT
            or (
                book.peak_close > 0
                and close_price < book.peak_close * (1.0 - STOP_PCT)
            )
        )

        # 4. Decide.
        if book.position > 0 and downtrend:
            holdings = total_holdings()
            quantity = (holdings * SCALE) // close_price
            quantity = min(quantity, book.position)
            if quantity > 0:
                book.pending = ("sell", quantity, t)
                book.cooldown_until = t + COOLDOWN * STEP_MS
                book.peak_close = 0
                sys.stdout.write('{"action":"sell","pct":100}\n')
            else:
                answer_hold()
            sys.stdout.flush()
            continue

        if (
            book.position == 0
            and book.pending is None
            and uptrend
            and t >= book.cooldown_until
        ):
            holdings = total_holdings()
            spend = holdings * BUY_PCT // 100
            if spend > 0 and spend <= balance - pending_buy_spend():
                book.pending = ("buy", spend, t)
                sys.stdout.write(
                    '{"action":"buy","pct":%d}\n' % BUY_PCT
                )
            else:
                answer_hold()
            sys.stdout.flush()
            continue

        answer_hold()


if __name__ == "__main__":
    main()
