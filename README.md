# BTC Ledger — Ledger Sentinel

Entry for the make.fun bounty **"BTC Ledger: Trade 14 Assets, Keep the
Most BTC"** ($50, deadline 11 Dec 2026 19:00 WIB).

The bot starts with 1 BTC of paper money and trades ETH, SOL and RAY
against BTC on 15-minute candles. (The bounty title says 14 assets,
but the kit only records three tradable assets against BTC — ETH, SOL
and RAY — so those are the three the bot trades.)

## How it works

`main.py` (Python 3.13, standard library only) reads one JSON candle
line per asset on stdin and answers each with one JSON decision on
stdout: `{"action":"hold"}`, `{"action":"buy","pct":33}` or
`{"action":"sell","pct":100}`. See `STRATEGY.md` for the full decision
rules: a 2-hour/6-hour moving-average crossover plus a +2% 3-hour
momentum filter to enter, a trend reversal or 2% trailing stop to exit,
and an 8-step cooldown after every sale.

## Local result (practice window, 1–4 Dec 2026)

- Score: **1.0354 BTC** (final 1.0547 BTC, worst drawdown 1.83%)
- Trades: 8, rejected: 0, deterministic across runs
- Holding scores 1.0000 by comparison

## Files

- `main.py` — the bot (entrypoint)
- `STRATEGY.md` — how the bot decides
- `LICENSE` — MIT
