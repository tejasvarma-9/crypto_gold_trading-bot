# Backtest results, 23 December 2026

Binance daily candles, 0.1% fee and 0.05% slippage per order. Reproduce with `python -m tradebot research` (the locked window grows as days pass).

**The picked system failed its locked test.** `gold_trend` and `split_trend` look best there, but picking them for that reason would be hindsight; the paper league is their real test.

Gates (2022-2024 only)

- btc_gold_switch: PASS, return +300.2%, worst drop 21.9%, neighbours +149%, +279%, +179%
- btc_cash_switch: PASS, return +250.3%, worst drop 26.0%, neighbours +134%, +243%, +160%
- gold_trend: PASS, return +21.3%, worst drop 19.5%, neighbours +36%, +40%, +21%
- split_trend: PASS, return +116.8%, worst drop 12.4%, neighbours +90%, +134%, +86%
- calm_switch: PASS, return +203.3%, worst drop 21.1%, neighbours +136%, +197%, +139%
- btc_dip: PASS, return +33.2%, worst drop 17.6%, neighbours +21%, +15%, +15%, +21%
- gold_dip: fail, return -7.4%, worst drop 8.5%, neighbours -1%, -11%, -4%, -5%
- btc_breakout: PASS, return +188.1%, worst drop 17.1%, neighbours +179%, +117%
- gold_breakout: PASS, return +14.0%, worst drop 11.0%, neighbours +10%, +16%

Picked: btc_gold_switch + gold_breakout

Training years 2022-2024

| | Return | Per year | Worst drop | Orders |
|---|---|---|---|---|
| **picked system** | +266.5% | +54.1% | 19.7% | 56 |
| hold BTC | +102.2% | +26.4% | 66.9% | 1 |
| hold gold | +43.3% | +12.7% | 21.1% | 1 |
| hold half and half | +86.6% | +23.1% | 44.0% | 28 |
| btc_gold_switch | +300.2% | +58.7% | 21.9% | 31 |
| btc_cash_switch | +250.3% | +51.8% | 26.0% | 15 |
| gold_trend | +21.3% | +6.7% | 19.5% | 37 |
| split_trend | +116.8% | +29.4% | 12.4% | 67 |
| calm_switch | +203.3% | +44.7% | 21.1% | 180 |

Locked years 2025 onwards

| | Return | Per year | Worst drop | Orders |
|---|---|---|---|---|
| **picked system** | -2.2% | -1.1% | 30.4% | 52 |
| picked, double costs | -7.4% | -3.8% | 32.1% | 52 |
| hold BTC | -48.7% | -28.7% | 65.4% | 1 |
| hold gold | +36.2% | +16.9% | 36.1% | 1 |
| hold half and half | -11.8% | -6.2% | 41.8% | 20 |
| btc_gold_switch | -5.5% | -2.8% | 33.5% | 39 |
| btc_cash_switch | -15.6% | -8.2% | 32.0% | 20 |
| gold_trend | +53.6% | +24.3% | 26.9% | 10 |
| split_trend | +18.2% | +8.8% | 13.0% | 37 |
| calm_switch | +4.7% | +2.4% | 28.7% | 117 |

The original hourly 20/50 bot, December 2024 to 23 December 2026: BTC -13.9% (kill switch hit), gold -3.9%.
