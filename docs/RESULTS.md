# Backtest results, 23 December 2026

Binance daily candles, 0.1% fee and 0.05% slippage per order. Reproduce with
`python -m tradebot research` (windows ending today grow as days pass).

- `steady_vote` was chosen on 2022-2024 and passed its test on 2018-2021 data
  that no earlier choice had used. That test covers its BTC half only: PAXG has
  no price history that old.
- Its 2025 onwards figures are **not** a clean test. Those years had been seen
  before its rules were written.
- The first system failed its own locked test on 2025 onwards.

## Current system

All figures are after fees, slippage and Indian tax, as if everything were sold at the end.

- risk_parity: PASS on 2022-2024, neighbours +36%, +76%, +69%, +45%, double costs +44%
- steady_trend: PASS on 2022-2024, neighbours +62%, +49%, +49%, +55%, +45%, +54%, +47%, +53%, double costs +53%
- steady_vote: PASS on 2022-2024, neighbours +49%, +55%, +48%, +64%, +57%, +57%, double costs +55%

Picked: steady_vote

2018-2021, never used for any choice: steady_vote against holding

| | Return | Per year | Worst drop | Orders |
|---|---|---|---|---|
| **BTC, steady_vote** | +43.3% | +9.9% | 9.8% | 19 |
| BTC, hold | +319.1% | +45.8% | 65.6% | 1 |
| **ETH, steady_vote** | +34.1% | +8.0% | 10.7% | 19 |
| ETH, hold | +345.1% | +48.1% | 88.9% | 1 |
| **BNB, steady_vote** | +47.3% | +13.8% | 10.2% | 19 |
| BNB, hold | +5677.4% | +286.1% | 71.0% | 1 |
| **LTC, steady_vote** | +11.5% | +3.7% | 9.7% | 13 |
| LTC, hold | +267.1% | +54.2% | 72.2% | 1 |
| **XRP, steady_vote** | +3.2% | +1.1% | 9.2% | 8 |
| XRP, hold | +94.7% | +24.8% | 69.0% | 1 |
| **ADA, steady_vote** | -3.3% | -1.1% | 7.9% | 6 |
| ADA, hold | +2146.0% | +181.9% | 71.0% | 1 |

2022-2024 (used to choose)

| | Return | Per year | Worst drop | Orders |
|---|---|---|---|---|
| risk_parity | +44.8% | +13.1% | 27.2% | 26 |
| steady_trend | +54.5% | +15.6% | 7.6% | 29 |
| steady_vote | +56.0% | +16.0% | 6.8% | 35 |
| btc_gold_switch | +181.2% | +41.1% | 19.8% | 32 |
| btc_cash_switch | +159.2% | +37.3% | 24.4% | 16 |
| gold_trend | +6.7% | +2.2% | 17.5% | 38 |
| split_trend | +68.4% | +19.0% | 9.9% | 69 |
| calm_switch | +115.1% | +29.1% | 18.4% | 180 |
| hold BTC | +70.3% | +19.4% | 66.6% | 1 |
| hold gold | +29.7% | +9.1% | 18.4% | 1 |
| hold half and half | +57.5% | +16.3% | 43.3% | 30 |

2025 onwards (seen before these rules were written)

| | Return | Per year | Worst drop | Orders |
|---|---|---|---|---|
| risk_parity | +0.2% | +0.1% | 31.1% | 23 |
| steady_trend | +27.0% | +12.8% | 8.8% | 17 |
| steady_vote | +25.1% | +12.0% | 13.7% | 26 |
| btc_gold_switch | -15.7% | -8.3% | 31.2% | 40 |
| btc_cash_switch | -19.4% | -10.3% | 29.2% | 20 |
| gold_trend | +34.5% | +16.2% | 23.5% | 11 |
| split_trend | +5.6% | +2.8% | 12.8% | 38 |
| calm_switch | -8.0% | -4.1% | 25.7% | 119 |
| hold BTC | -48.7% | -28.7% | 62.5% | 1 |
| hold gold | +24.9% | +11.9% | 29.7% | 1 |
| hold half and half | -18.2% | -9.7% | 39.9% | 24 |

## First system (before tax)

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

The original hourly 20/50 bot, December 2024 to 23 December 2026, before tax: BTC -13.9% (kill switch hit), gold -3.9%.
