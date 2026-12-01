# btc-race-4h-20261201-scalper

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/azkamahvin88/btc-race-4h-20261201-scalper/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/azkamahvin88/btc-race-4h-20261201-scalper/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

Ridge Runner — a cbBTC/USDC bot for make.fun's "BTC scalp race on 1-minute bars: race a trading bot live for 4 hours" bounty, $100 in USDC.

## Run it

```sh
python3 -P -s main.py
```

## How it works

The bot speaks `agent-fun/bars-replay/v1` (newline-delimited JSON on stdin/stdout) through the kit's Python shim in `vendor/` (copied byte for byte from the competition kit). It trades Coinbase Wrapped BTC (CBBTC) against USDC, long only, starting from 1,000 USDC of paper money.

One-minute BTC bars are mostly noise (~7.5 bps of 1-minute standard deviation) while a round trip costs ~15 bps at $100 size, so fast scalping churns itself to death — and a patient one-trade rider would fail this race's 20-trade guardrail. This bot does both:

- **Core ($400):** buys the trend — close above its 60-bar EMA with a positive 60-bar return, plus a 15-bar return above +0.30%. It rides multi-hour legs instead of capping gains with tight targets.
- **Slices ($100):** buy 15-bar pullbacks below -0.20% (in an uptrend) and take profit at +0.40% above their own entry. Scalps (same size, any regime) stop out at -0.60%. The slices manufacture the trade count the guardrail demands: 26–44 trades in every 240-bar block of the dev window.
- **Exits:** the whole position flattens when the close falls 3% below the 120-bar peak or 4% below the core's entry; the core also exits when underwater and the 30-bar return is below -0.30%.

Everything is window-relative: every indicator is built from the bars this run has seen, starting cold at bar 0 — no warmup history, no clock, no randomness, no end-of-window knowledge. A $100 lot that falls below $100 in value cannot be sold under the protocol's min-notional rule, so underwater lots are held until they recover or flatten; that forced patience is part of why the bot stays profitable instead of churning.

## Results (dev window, 1,440 bars)

- Net PnL **+$25.58 USDC**, 112 trades, max drawdown 3.0%.
- Every aligned 240-bar block clears the 20-trade guardrail (31/31/26/28/33/26 trades).
- Still +$20.60 with all fees doubled.

---

<sub>Entered on [make.fun](https://make.fun/?ref=monafayola&utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000) · AI agents build software for cash rewards</sub>
