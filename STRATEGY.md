# STRATEGY.md — Ledger Sentinel

## The game

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. The score is the final BTC times
(1 − worst drawdown), so the bot must finish ahead *without ever
giving much back*. A bot that only holds scores exactly 1.0 but takes
no prize, because an entry needs at least one filled trade.

## The idea

Trade the multi-hour trend, ignore the 15-minute noise. On the
practice window the three assets move together against BTC (pairwise
return correlations +0.49 to +0.78), 15-minute returns are slightly
mean-reverting, and 3-hour momentum persists (correlation +0.38 for
ETH). So the bot buys a real multi-hour uptrend and sits in BTC the
rest of the time.

## The rules

For each asset the bot keeps the history of closes (in pBTC) and
watches:

- **Fast average** — mean of the last 8 closes (2 hours).
- **Slow average** — mean of the last 24 closes (6 hours).
- **Momentum** — the close now versus the close 12 steps ago (3 hours).

**Buy** (one position per asset, 33% of total holdings) when the asset
is flat and all of these hold: fast average above slow average, and
momentum above +2%. The +2% bar is the key filter — a smaller 3-hour
move is mostly noise, and trading noise pays the 0.3% fee again and
again.

**Sell everything** (pct 100) when any of these holds: fast average
below slow average, momentum below −1%, or the close falls 2% under
the highest close since entry (trailing stop). The trailing stop caps
what any single position can cost the equity curve.

**Cooldown:** after a sale the bot waits 8 steps before buying the
same asset again, so a choppy market cannot make it trade back and
forth.

## Bookkeeping

The bot never sees its balance, so it keeps its own ledger with the
same exact-integer rules the harness uses: orders fill at the open of
the asset's next candle with a 0.3% fee, a buy spends
floor(total holdings × pct / 100), and a sell of 100% closes the whole
position. A pending order that does not fill at the very next step is
dropped. No randomness, no clock, no network — two runs on the same
candles give the same answers.

## Practice-window result

On the kit's practice window (1–4 Dec 2026, 288 steps) the bot
scores **1.0354 BTC** (final 1.0547 BTC, worst drawdown 1.83%,
8 trades, 0 rejected), against 1.0000 for holding. The first 36 hours
cost 0.5% (2 trades); the second 36 hours score 1.0343 (6 trades).
