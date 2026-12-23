from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tradebot.portfolio import TAX_RATE, Account, closed_trades, rebalance, run_portfolio, settle_tax
from tradebot.signals import BTC, CORES, GOLD, SLEEVES, STEADY, account_weights, sleeve_weights


def frame(closes, opens=None):
    closes = np.asarray(closes, dtype=float)
    opens = np.concatenate([[closes[0]], closes[:-1]]) if opens is None else np.asarray(opens, dtype=float)
    index = pd.date_range("2020-01-01", periods=len(closes), freq="D", tz="UTC", name="time")
    return pd.DataFrame({"open": opens, "high": np.maximum(opens, closes), "low": np.minimum(opens, closes),
                         "close": closes, "volume": 1.0}, index=index)


def walk(days, seed, vol=0.03, bumps=None):
    rng = np.random.default_rng(seed)
    returns = rng.normal(0, vol, days)
    if bumps is not None:
        returns = returns + bumps
    return frame(100 * np.exp(np.cumsum(returns)))


def flagged(days=3000, every=10):
    flags = np.zeros(days)
    flags[5::every] = 1
    return flags


def trade_on_flags(btc, flags):
    candles = {BTC: btc, GOLD: walk(len(btc), 99)}
    weights = pd.DataFrame({BTC: flags, GOLD: 0.0}, index=btc.index)
    result = run_portfolio(candles, weights, "2020-01-02")
    buys = [f for f in result.fills if f["side"] == "buy"]
    spent = np.array([f["qty"] * f["price"] for f in buys])
    profits = np.array(closed_trades(result.fills))
    return (profits / spent[: len(profits)]).mean()


def test_finds_a_planted_edge():
    flags = flagged()
    # A 1% bump the day after each flag, minus 0.3% round-trip cost.
    average = trade_on_flags(walk(3000, 1, vol=0.002, bumps=np.roll(flags, 1) * 0.01), flags)
    assert 0.006 < average < 0.008


def test_finds_only_costs_in_noise():
    average = trade_on_flags(walk(3000, 2, vol=0.002), flagged())
    assert -0.004 < average < -0.002


@pytest.mark.parametrize("name", [*CORES, *STEADY, *SLEEVES])
def test_no_strategy_looks_ahead(name):
    """Cutting off the future must not change any past decision."""
    full = {BTC: walk(900, 3), GOLD: walk(900, 4, vol=0.01)}
    rule = {**CORES, **STEADY}[name] if name not in SLEEVES else lambda c: sleeve_weights(c, name)
    expected = rule(full)
    assert expected.to_numpy().any()
    for cut in np.random.default_rng(5).integers(300, 900, 30):
        partial = rule({s: f.iloc[:cut] for s, f in full.items()})
        pd.testing.assert_series_equal(partial.iloc[-1], expected.iloc[cut - 1])


def test_weights_never_use_leverage():
    candles = {BTC: walk(900, 3), GOLD: walk(900, 4, vol=0.01)}
    for core in CORES:
        weights = account_weights(candles, core, ["btc_breakout", "gold_breakout"], 0.1)
        assert weights.to_numpy().min() >= 0
        assert weights.sum(axis=1).max() <= 1 + 1e-9


def test_rebalance_pays_costs_and_never_overspends():
    account = Account(1000.0)
    prices = {BTC: 100.0, GOLD: 50.0}
    rebalance(account, prices, {BTC: 1.0, GOLD: 0.0}, 0.001, 0.0005)
    assert account.cash == pytest.approx(0, abs=1e-6)
    assert account.equity(prices) == pytest.approx(1000 / (1.0005 * 1.001))
    fills = rebalance(account, prices, {BTC: 0.0, GOLD: 1.0}, 0.001, 0.0005)
    assert [f["side"] for f in fills] == ["sell", "buy"]
    assert BTC not in account.qty and account.cash >= 0


def test_small_drift_is_not_traded():
    account = Account(500.0, {BTC: 5.0}, basis={BTC: 500.0})
    assert rebalance(account, {BTC: 104.0, GOLD: 1.0}, {BTC: 0.5, GOLD: 0.0}, 0.001, 0.0005) == []


def test_signal_fills_at_next_open():
    btc = frame([100, 100, 100, 100], opens=[100, 100, 120, 100])
    weights = pd.DataFrame({BTC: [0, 1, 1, 1], GOLD: 0.0}, index=btc.index)
    result = run_portfolio({BTC: btc, GOLD: btc}, weights, "2020-01-02", slippage_pct=0.0)
    assert result.fills[0]["price"] == 120
    assert result.fills[0]["time"] == btc.index[2]


def test_steady_rules_stay_unleveraged():
    candles = {BTC: walk(900, 3), GOLD: walk(900, 4, vol=0.01)}
    for rule in STEADY.values():
        assert rule(candles).sum(axis=1).max() <= 1.2  # sticky weights may lag; buys are still capped by cash


def test_tax_is_owed_on_wins_with_no_relief_for_losses():
    account = Account(3000.0, taxed=True)
    day = pd.Timestamp("2025-06-01")
    settle_tax(account, day, {}, 0.0, 0.0)
    for buy, sell in ((100.0, 150.0), (100.0, 50.0)):
        account.buy(BTC, 10, buy, 0.0)
        account.sell(BTC, 10, sell, 0.0)
    assert account.gains == 500  # the 500 loss is ignored
    assert account.tds == pytest.approx(20)  # 1% of 1500 and of 500
    assert account.cash == pytest.approx(3000 - 20)
    assert account.value({}) == pytest.approx(3000 - TAX_RATE * 500)
    settle_tax(account, pd.Timestamp("2026-03-31"), {}, 0.0, 0.0)
    assert account.tds > 0  # same tax year
    settle_tax(account, pd.Timestamp("2026-04-01"), {}, 0.0, 0.0)
    assert account.cash == pytest.approx(3000 - TAX_RATE * 500)
    assert account.gains == account.tds == 0


def test_holdings_are_sold_when_cash_cannot_pay_the_tax():
    account = Account(0.0, {BTC: 10.0}, taxed=True, basis={BTC: 1000.0}, gains=1000.0, year=2024)
    fills = settle_tax(account, pd.Timestamp("2025-04-01"), {BTC: 100.0}, 0.001, 0.0005)
    assert fills[0]["qty"] * fills[0]["price"] == pytest.approx(312 / (1 - 0.001 - 0.01), rel=1e-3)
    assert account.cash == pytest.approx(0, abs=0.5)


def test_untaxed_results_ignore_tax():
    account = Account(1000.0)
    account.buy(BTC, 5, 100.0, 0.0)
    account.sell(BTC, 5, 200.0, 0.0)
    assert account.cash == account.value({}) == 1500
