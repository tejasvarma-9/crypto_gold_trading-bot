# crypto_gold_trading-bot

A **paper-trading** bot for crypto (BTC) and tokenised gold (PAXG). It reads real
market prices from an exchange's public API and trades **simulated money** with
fees, slippage, stop losses and loss limits applied.

There is no real-money mode. The config rejects anything other than
`mode: paper`, and no code in this repo takes API keys or places exchange
orders. Going live has to be a deliberate code change made after the paper
results earn it (see [Before real money](#before-real-money)).

## The daily league

The main system is a set of daily strategies for BTC and gold, each trading its
own simulated $10,000 next to accounts that only hold. Current standings:
[paper/REPORT.md](paper/REPORT.md). Past results:
[docs/RESULTS.md](docs/RESULTS.md).

```bash
python -m tradebot research   # rerun every selection and test
python -m tradebot league     # one paper-trading day; safe to repeat
```

`league` should run once a day, a few minutes after 00:00 UTC (05:30 in India).
It decides on the day that just closed and fills at the live price, the way the
backtest fills at the next open. The accounts live in `paper/`, which is
committed so a cloud run can pick up where the last one stopped.

Every account pays Indian crypto tax: 30% plus 4% cess on each winning sale, no
relief for losses, and 1% TDS on every sale, credited when the tax year ends.
Using average cost and settling on 1 April are simplifications; ask a CA.

| Strategy | Rule |
|---|---|
| **`steady_vote`** (main) | three averages (100, 150, 200 days) vote on each asset; size by volatility; ignore small changes; the rest is cash |
| `steady_trend` | the same with only the 200-day average |
| `risk_parity` | always hold both, sized so each moves the account equally |
| `btc_gold_switch` | BTC above its 200-day average, otherwise gold |
| `btc_cash_switch` | BTC above its 200-day average, otherwise cash |
| `gold_trend` | gold above its 200-day average, otherwise cash |
| `split_trend` | half BTC, half gold, each only above its own average |
| `calm_switch` | the switch, with less BTC when it is volatile |
| `course_pick` | what the 2022-2024 selection chose: 90% the switch, 10% gold breakouts. **It lost money from 2025 on.** |

A strategy 35% below its peak sells everything and stops. Don't edit a strategy
because of recent results: that restarts its track record from zero.

The rest of this file covers the original hourly bot, which lost money on real
data and is kept for comparison.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m tradebot backtest --synthetic   # zero-edge baseline: what costs alone do
python -m tradebot backtest --days 730    # replay the last two years of real candles
python -m tradebot backtest --days 730 --timeframe 4h   # same, on 4-hour candles
python -m tradebot paper                  # paper trade live prices (Ctrl-C stops)
python -m tradebot status                 # cash, positions, P&L
python -m pytest                          # tests
```

`paper` keeps running until you stop it. For it to trade around the clock,
run it on a machine that stays on (a small VPS, or `tmux`/`screen` on a home
server). Stopping and restarting is safe: the account lives in
`state/paper_account.json` and every fill is appended to `state/trades.csv`.

## Commands

| Command | What it does |
|---|---|
| `backtest [--days N] [--symbol S] [--timeframe T]` | Downloads history and replays it through the strategy |
| `backtest --csv file.csv` | Same, from a file saved by `fetch` (repeatable, no network) |
| `backtest --synthetic` | A year of patternless random prices: shows what fees and slippage alone cost |
| `fetch --symbol S --days N --out file.csv` | Saves candles for offline backtests |
| `paper [--once]` | Live prices, simulated fills. `--once` runs one step (handy for cron) |
| `status` | Shows the paper account |
| `reset --yes` | Deletes the paper account and trade log |

All commands take `--config path.yaml` (default `config.yaml`).

## How it trades

- **Strategy** (`tradebot/strategy.py`): moving-average crossover. Buy when the
  20-candle average crosses above the 50-candle average; exit when it falls back
  below. Long only, no leverage. This is a baseline to measure against, not
  a money-maker.
- **Decisions use closed candles only.** The still-forming candle is dropped,
  and the backtest fills each signal at the *next* candle's open, so the
  backtest never sees a price the live bot couldn't have seen. Tests cover this.
- **Risk** (`tradebot/risk.py`, all in `config.yaml`):
  - Position size: lose about 1% of equity if the 3% stop is hit, and at most
    25% of equity in any one symbol.
  - Daily loss limit: after -3% in a UTC day, no new entries.
  - Kill switch: at -15% from the equity peak, sell everything and halt until
    you run `reset --yes`.
- **Costs**: 0.1% fee and 0.05% slippage on every fill.

## Gold

PAXG (PAX Gold) is a token backed by one troy ounce of physical gold per token,
so `PAXG/USDT` follows the gold price and trades 24/7 on crypto exchanges. For
Indian tax purposes it is still a crypto asset (see below), not gold.

The other routes to gold for Indian residents are GOLDBEES (NSE) or MCX gold
futures, both through an Indian broker's API. Offshore forex apps offering
XAUUSD are not a legal option for Indian residents.

## Judging a backtest

The report prints two holding benchmarks. Only one is a fair comparison:

- **hold, same size**: buy the same 25% slice of the account the strategy may
  use, pay the same fees, hold to the end. This is the benchmark.
- **hold, all in**: 100% invested with no fees. It's shown for context only.
  Beating it in a falling market is easy for a strategy that is mostly in cash.

A result means something only if it is positive, beats **hold, same size**, and
clearly beats the `--synthetic` result, in both rising and falling periods.

Costs dominate on short candles. Each round trip costs about 0.3% of the
position (fee plus slippage, in and out), which is about 0.075% of the account
at 25% size. On random prices (average of 40 simulated years, default settings):

| Candles | Round trips / year | Zero-edge return / year |
|---|---|---|
| 1h | 80–97 | about -5% to -6.5% |
| 4h | about 23 | about -1% |
| 1d | about 3.5 | about -1% to -2% (mostly stop-outs) |

The fixed 3% stop doesn't fit every asset and candle size. On hourly PAXG it
almost never triggers; on daily BTC it stops out nearly every trade.

## Before real money

Don't add a live mode until **every** box is ticked:

- [ ] Backtested over at least two years, covering both up and down markets
- [ ] Beats **hold, same size** and the `--synthetic` baseline *on data you
      didn't tune the settings on* (see [Judging a backtest](#judging-a-backtest))
- [ ] At least 4 weeks of `paper` trading, with results close to the backtest
- [ ] You understand every trade in `state/trades.csv` and why it happened
- [ ] Exchange API key is **trade-only**, with **withdrawals disabled** and an
      **IP whitelist**
- [ ] Keys live in a `.env` file on your machine, never in git or a chat
- [ ] Starting capital is money you can afford to lose entirely

## India notes (check with a CA; rules change)

- Gains on crypto (including PAXG) are taxed at a flat 30%, and losses can't be
  set off against other income.
- 1% TDS is deducted on each sale. A bot that trades often locks up capital in
  TDS until you file your return.
- Use an exchange registered with FIU-IND.

## Layout

```
tradebot/
  config.py     load + validate config.yaml (rejects anything but paper mode)
  data.py       candle frames, CSV, synthetic prices, closed-candle filter
  market.py     public market data via ccxt (no keys, no orders)
  signals.py    daily strategies: history in, target weights out
  portfolio.py  rebalancing and the daily backtest
  research.py   candidates, gates, training and locked years
  league.py     the daily paper accounts
  report.py     results as text
  strategy.py   moving-average crossover signals
  risk.py       position sizing, daily loss limit, drawdown kill switch
  broker.py     simulated account: fills, fees, slippage, saved state
  backtest.py   historical replay + stats
  runner.py     live paper-trading loop
tests/          pytest suite (no network needed)
```
