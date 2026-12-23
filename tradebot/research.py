"""Pick a system on 2022-2024, then test the pick once on 2025 onwards.

The candidates, gates and dates below were written before any result was seen.
Changing them after looking at the locked years turns those years into training
data, and the locked result stops meaning anything.
"""

from __future__ import annotations

import pandas as pd

from .portfolio import Result, closed_trades, run_portfolio
from .signals import BTC, CORES, GOLD, SLEEVES, STEADY, Candles, account_weights, sleeve_weights

TRAIN = ("2022-01-01", "2024-12-31")
LOCKED = ("2025-01-01", None)
NEIGHBOUR_LINES = (100, 150, 250)
SLEEVE_NEIGHBOURS = {
    "dip": ({"level": 5}, {"level": 15}, {"exit_line": 3}, {"exit_line": 10}),
    "breakout": ({"high": 20}, {"high": 100}),
}
MIN_TRADES = {"dip": 15, "breakout": 6}
MIN_PROFIT_FACTOR = 1.3
SLEEVE_SIZE = 0.10
COSTS = {"fee_rate": 0.001, "slippage_pct": 0.0005}
DOUBLE = {k: 2 * v for k, v in COSTS.items()}


def hold(candles: Candles, btc: float, gold: float) -> pd.DataFrame:
    return pd.DataFrame({BTC: btc, GOLD: gold}, index=candles[BTC].index)


def study(candles: Candles, costs: dict = COSTS) -> dict:
    """Everything decided here uses the training years only."""
    def train(weights, c=costs) -> Result:
        return run_portfolio(candles, weights, *TRAIN, **c)

    cores = {}
    for name, rule in CORES.items():
        stats = train(rule(candles)).stats
        neighbours = [train(rule(candles, line=n)).stats["total_return"] for n in NEIGHBOUR_LINES]
        double = train(rule(candles), DOUBLE).stats["total_return"]
        cores[name] = {**stats, "neighbours": neighbours, "double_cost": double,
                       "passed": stats["total_return"] > 0 and min(neighbours) > 0 and double > 0}

    sleeves = {}
    for name, (_, rule) in SLEEVES.items():
        kind = rule.__name__
        result = train(sleeve_weights(candles, name))
        trades = closed_trades(result.fills)
        lost = -sum(t for t in trades if t < 0)
        factor = sum(t for t in trades if t > 0) / lost if lost else float("inf")
        neighbours = [train(sleeve_weights(candles, name, **p)).stats["total_return"] for p in SLEEVE_NEIGHBOURS[kind]]
        sleeves[name] = {**result.stats, "trades": len(trades), "profit_factor": factor, "neighbours": neighbours,
                         "passed": result.stats["total_return"] > 0 and len(trades) >= MIN_TRADES[kind]
                         and factor >= MIN_PROFIT_FACTOR and min(neighbours) > 0}

    passed = [n for n, c in cores.items() if c["passed"]]
    if not passed:
        return {"cores": cores, "sleeves": sleeves, "core": None, "picked": []}
    core = max(passed, key=lambda n: cores[n]["return_per_drawdown"])

    # Add sleeves one at a time, only while return per drawdown improves.
    picked: list[str] = []
    best = train(account_weights(candles, core, picked, SLEEVE_SIZE)).stats["return_per_drawdown"]
    while True:
        options = {n: train(account_weights(candles, core, [*picked, n], SLEEVE_SIZE)).stats["return_per_drawdown"]
                   for n, s in sleeves.items() if s["passed"] and n not in picked}
        if not options or max(options.values()) <= best:
            break
        name = max(options, key=options.get)
        best = options[name]
        picked.append(name)
    return {"cores": cores, "sleeves": sleeves, "core": core, "picked": picked}


# --- second round, after Indian tax ------------------------------------------
# 2025 onwards had been seen by now, so it can't judge these. The judge is
# 2018-2021, which no earlier choice used, on BTC and on coins the rules were
# never written for. PAXG has no history then, so that half stays in cash.

OLDER = {"BTC": "2018-03-15", "ETH": "2018-03-15", "BNB": "2019-01-01", "LTC": "2019-01-01",
         "XRP": "2019-01-01", "ADA": "2019-01-01"}
OLDER_END = "2021-12-31"
STEADY_NEIGHBOURS = {
    "risk_parity": ({"target_vol": 0.09}, {"target_vol": 0.15}, {"step": 0.10}, {"step": 0.20}),
    "steady_trend": ({"line": 150}, {"line": 250}, {"buffer": 0.0}, {"buffer": 0.05}, {"target_vol": 0.09}, {"target_vol": 0.15}, {"step": 0.10}, {"step": 0.20}),
    "steady_vote": ({"scale": 0.75}, {"scale": 1.25}, {"target_vol": 0.09}, {"target_vol": 0.15}, {"step": 0.10}, {"step": 0.20}),
}


def study_steady(candles: Candles) -> dict:
    """Pick on 2022-2024 by after-tax return per drawdown. Every neighbour and
    the double-cost run must make money too."""
    def train(weights, **costs) -> dict:
        return run_portfolio(candles, weights, *TRAIN, **(costs or COSTS), taxed=True).stats

    rules = {}
    for name, rule in STEADY.items():
        stats = train(rule(candles))
        neighbours = [train(rule(candles, **p))["total_return"] for p in STEADY_NEIGHBOURS[name]]
        double = train(rule(candles), **DOUBLE)["total_return"]
        rules[name] = {**stats, "neighbours": neighbours, "double_cost": double,
                       "passed": min(stats["total_return"], double, *neighbours) > 0}
    passed = [n for n in rules if rules[n]["passed"]]
    return {"rules": rules, "picked": max(passed, key=lambda n: rules[n]["return_per_drawdown"], default=None)}


def older_candles(coin: pd.DataFrame) -> Candles:
    """The coin in BTC's place, with a flat price (cash) in gold's place."""
    flat = coin.copy()
    flat[["open", "high", "low", "close"]] = 1.0
    return {BTC: coin, GOLD: flat}
