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


TDS_RATE = 0.01  # withheld from every sale, credited against the year's tax
TAX_RATE = 0.312  # 30% plus 4% cess on each profitable sale; losses give no relief


def tax_year(day) -> int:
    """Indian tax years start on 1 April; the year they start in names them."""
    return day.year if day.month >= 4 else day.year - 1


@dataclass
class Account:
    """Cash and holdings. A ``taxed`` account also follows the Indian rules for
    crypto (Sections 115BBH and 194S), using average cost."""

    cash: float
    qty: dict[str, float] = field(default_factory=dict)
    taxed: bool = False
    basis: dict[str, float] = field(default_factory=dict)  # what the holdings cost, before fees
    gains: float = 0.0  # this tax year's profitable sales; losing sales are ignored
    tds: float = 0.0  # withheld this tax year
    year: int | None = None

    def equity(self, prices: Mapping[str, float]) -> float:
        """What can be traded today: withheld TDS is not included."""
        return self.cash + sum(q * prices[s] for s, q in self.qty.items())

    def value(self, prices: Mapping[str, float]) -> float:
        """Equity plus TDS credit, minus tax owed if everything were sold now."""
        if not self.taxed:
            return self.equity(prices)
        unsold = sum(max(0.0, q * prices[s] - self.basis[s]) for s, q in self.qty.items())
        return self.equity(prices) + self.tds - TAX_RATE * (self.gains + unsold)

    def buy(self, symbol: str, qty: float, price: float, fee_rate: float) -> float:
        fee = qty * price * fee_rate
        self.cash = max(0.0, self.cash - qty * price - fee)
        self.qty[symbol] = self.qty.get(symbol, 0.0) + qty
        self.basis[symbol] = self.basis.get(symbol, 0.0) + qty * price
        return fee

    def sell(self, symbol: str, qty: float, price: float, fee_rate: float) -> float:
        proceeds, fee, held = qty * price, qty * price * fee_rate, self.qty[symbol]
        cost = self.basis[symbol] * qty / held
        self.cash += proceeds - fee
        self.qty[symbol] = held - qty
        self.basis[symbol] -= cost
        if self.taxed:
            self.cash -= proceeds * TDS_RATE
            self.tds += proceeds * TDS_RATE
            self.gains += max(0.0, proceeds - cost)
        if self.qty[symbol] <= 1e-12:
            del self.qty[symbol], self.basis[symbol]
        return fee


def settle_tax(account: Account, day, prices: Mapping[str, float], fee_rate: float, slippage_pct: float) -> list[dict]:
    """On the first run of a new tax year, pay last year's tax or get the spare
    TDS back. Sells an equal share of every holding if cash is short."""
    if not account.taxed or account.year == tax_year(day):
        return []
    first, account.year = account.year is None, tax_year(day)
    if first:
        return []
    due = TAX_RATE * account.gains - account.tds
    account.gains = account.tds = 0.0
    fills = []
    if due > account.cash and account.qty:
        kept = (1 - slippage_pct) * (1 - fee_rate - TDS_RATE)
        share = min(1.0, (due - account.cash) / (kept * (account.equity(prices) - account.cash)))
        for symbol in list(account.qty):
            qty, price = account.qty[symbol] * share, prices[symbol] * (1 - slippage_pct)
            fee = account.sell(symbol, qty, price, fee_rate)
            fills.append({"symbol": symbol, "side": "sell", "qty": qty, "price": price, "fee": fee})
    account.cash = max(0.0, account.cash - due)
    return fills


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
        if change < 0:
            held = account.qty[symbol]
            price = prices[symbol] * (1 - slippage_pct)
            qty = held if closing else min(held, -change / prices[symbol])
            fee = account.sell(symbol, qty, price, fee_rate)
        else:
            price = prices[symbol] * (1 + slippage_pct)
            qty = min(change / prices[symbol], account.cash / (price * (1 + fee_rate)))
            if qty * price < min_order_value:
                continue
            fee = account.buy(symbol, qty, price, fee_rate)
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
    taxed: bool = False,
) -> Result:
    """Trade each day's weights at the next day's open, from ``start`` to ``end``.
    With ``taxed``, equity is what would be left after Indian tax."""
    index = weights.index
    days = np.flatnonzero((index >= pd.Timestamp(start, tz="UTC")) & (index <= pd.Timestamp(end or index[-1].date(), tz="UTC")))
    if not len(days) or days[0] == 0:
        raise ValueError(f"no candles before {start} to decide the first trade from")
    symbols = list(weights.columns)
    opens = np.column_stack([candles[s]["open"] for s in symbols])
    closes = np.column_stack([candles[s]["close"] for s in symbols])
    wanted = weights.to_numpy()

    account, fills, equity = Account(cash, taxed=taxed), [], []
    for i in days:
        at_open = dict(zip(symbols, opens[i]))
        orders = settle_tax(account, index[i], at_open, fee_rate, slippage_pct)
        orders += rebalance(account, at_open, dict(zip(symbols, wanted[i - 1])), fee_rate, slippage_pct)
        for fill in orders:
            fills.append({"time": index[i], **fill})
        equity.append(account.value(dict(zip(symbols, closes[i]))))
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
