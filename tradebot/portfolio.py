"""A simulated account that moves to target weights, and its daily backtest.

``rebalance`` is the only place portfolio orders are made. The backtest and the
paper bot both call it, so they trade and pay costs the same way.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping

import numpy as np
import pandas as pd

from .signals import Candles

BAND = 0.05  # ignore weight drift smaller than this; stops tiny, costly trades


@dataclass
class Account:
    cash: float
    qty: dict[str, float] = field(default_factory=dict)

    def equity(self, prices: Mapping[str, float]) -> float:
        return self.cash + sum(q * prices[s] for s, q in self.qty.items())


def rebalance(
    account: Account,
    prices: Mapping[str, float],
    targets: Mapping[str, float],
    fee_rate: float,
    slippage_pct: float,
    min_order_value: float = 10.0,
) -> list[dict]:
    """Trade ``account`` to ``targets`` and return the fills. Sells go first so
    their cash can pay for the buys."""
    equity = account.equity(prices)
    changes = []
    for symbol, target in targets.items():
        value = account.qty.get(symbol, 0.0) * prices[symbol]
        change = target * equity - value
        closing = target == 0 and value > 0
        if closing or (abs(change) > BAND * equity and abs(change) >= min_order_value):
            changes.append((change, symbol, closing))

    fills = []
    for change, symbol, closing in sorted(changes):
        held = account.qty.get(symbol, 0.0)
        if change < 0:
            price = prices[symbol] * (1 - slippage_pct)
            qty = held if closing else min(held, -change / prices[symbol])
            fee = qty * price * fee_rate
            account.cash += qty * price - fee
            account.qty[symbol] = held - qty
        else:
            price = prices[symbol] * (1 + slippage_pct)
            qty = min(change / prices[symbol], account.cash / (price * (1 + fee_rate)))
            fee = qty * price * fee_rate
            account.cash = max(0.0, account.cash - qty * price - fee)
            account.qty[symbol] = held + qty
        if account.qty[symbol] <= 0:
            del account.qty[symbol]
        fills.append({"symbol": symbol, "side": "sell" if change < 0 else "buy", "qty": qty, "price": price, "fee": fee})
    return fills


@dataclass
class Result:
    equity: pd.Series
    fills: list[dict]
    stats: dict


def run_portfolio(
    candles: Candles,
    weights: pd.DataFrame,
    start: str,
    end: str | None = None,
    cash: float = 10_000.0,
    fee_rate: float = 0.001,
    slippage_pct: float = 0.0005,
) -> Result:
    """Trade each day's weights at the next day's open, from ``start`` to ``end``."""
    index = weights.index
    days = np.flatnonzero((index >= pd.Timestamp(start, tz="UTC")) & (index <= pd.Timestamp(end or index[-1].date(), tz="UTC")))
    if not len(days) or days[0] == 0:
        raise ValueError(f"no candles before {start} to decide the first trade from")
    symbols = list(weights.columns)
    opens = np.column_stack([candles[s]["open"] for s in symbols])
    closes = np.column_stack([candles[s]["close"] for s in symbols])
    wanted = weights.to_numpy()

    account, fills, equity = Account(cash), [], []
    for i in days:
        at_open = dict(zip(symbols, opens[i]))
        for fill in rebalance(account, at_open, dict(zip(symbols, wanted[i - 1])), fee_rate, slippage_pct):
            fills.append({"time": index[i], **fill})
        equity.append(account.equity(dict(zip(symbols, closes[i]))))
    series = pd.Series(equity, index=index[days], name="equity")
    return Result(series, fills, summary(series, cash, fills))


def summary(equity: pd.Series, cash: float, fills: list[dict]) -> dict:
    curve = np.concatenate([[cash], equity.to_numpy()])
    returns = np.diff(curve) / curve[:-1]
    years = len(equity) / 365
    yearly = (curve[-1] / cash) ** (1 / years) - 1
    drawdown = float((1 - curve / np.maximum.accumulate(curve)).max())
    std = returns.std()
    return {
        "total_return": float(curve[-1] / cash - 1),
        "yearly_return": float(yearly),
        "max_drawdown": drawdown,
        "return_per_drawdown": float(yearly / drawdown) if drawdown > 0 else 0.0,
        "sharpe": float(returns.mean() / std * math.sqrt(365)) if std > 0 else 0.0,
        "orders": len(fills),
        "costs": float(sum(f["fee"] for f in fills)),
    }


def closed_trades(fills: list[dict]) -> list[float]:
    """Profit of each buy-then-sell, after fees, for a strategy on one asset
    that is fully in or fully out."""
    profits, cost, proceeds, held = [], 0.0, 0.0, 0.0
    for f in fills:
        value = f["qty"] * f["price"]
        if f["side"] == "buy":
            cost, held = cost + value + f["fee"], held + f["qty"]
        else:
            proceeds, held = proceeds + value - f["fee"], held - f["qty"]
            if held <= 1e-12:
                profits.append(proceeds - cost)
                cost = proceeds = held = 0.0
    return profits
