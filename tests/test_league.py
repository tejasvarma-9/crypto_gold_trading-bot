from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.test_portfolio import walk
from tradebot.league import BENCHMARKS, STRATEGIES, equity_table, run_day
from tradebot.report import research_text, steady_text, write_report
from tradebot.research import OLDER
from tradebot.signals import BTC, GOLD


@pytest.fixture
def candles():
    return {BTC: walk(900, 3), GOLD: walk(900, 4, vol=0.01)}


def cut(candles, days):
    return {s: f.iloc[:days] for s, f in candles.items()}


def run(candles, folder, scale=1.0):
    now = candles[BTC].index[-1].to_pydatetime() + timedelta(days=1, minutes=7)
    return run_day(candles, {s: f["close"].iloc[-1] * scale for s, f in candles.items()}, now, folder)


def test_runs_every_account_and_repeats_safely(candles, tmp_path):
    state = run(candles, tmp_path)
    assert set(state["accounts"]) == {*STRATEGIES, *BENCHMARKS}
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    run(candles, tmp_path, scale=2.0)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_next_day_adds_one_row_per_account(candles, tmp_path):
    run(cut(candles, 899), tmp_path)
    state = run(candles, tmp_path)
    assert equity_table(tmp_path).shape == (2, len(STRATEGIES) + len(BENCHMARKS))
    assert "hold_btc (benchmark)" in write_report(state, tmp_path)


def test_refuses_old_prices(candles, tmp_path):
    with pytest.raises(RuntimeError, match="old prices"):
        run_day(candles, {BTC: 1.0, GOLD: 1.0}, datetime(2030, 1, 1, tzinfo=timezone.utc), tmp_path)
    assert not list(tmp_path.iterdir())


def test_kill_switch_stops_strategies_but_not_benchmarks(candles, tmp_path):
    first = run(cut(candles, 899), tmp_path)
    state = run(candles, tmp_path, scale=0.4)
    invested = [n for n in STRATEGIES if first["accounts"][n]["cash"] < 1000]
    assert invested
    for name in invested:
        assert state["accounts"][name]["halted"] and not state["accounts"][name]["qty"]
    assert state["accounts"]["hold_btc"]["qty"]


def test_research_report_runs(candles):
    shifted = {s: f.set_axis(f.index + timedelta(days=700)) for s, f in
               {BTC: walk(1900, 3), GOLD: walk(1900, 4, vol=0.01)}.items()}
    assert "Gates (2022-2024 only)" in research_text(shifted)


def test_accounts_survive_saving_across_a_tax_year(candles, tmp_path):
    start = next(i for i, d in enumerate(candles[BTC].index) if (d.month, d.day) == (3, 30) and i > 700)
    run(cut(candles, start), tmp_path)
    for days in (start + 1, start + 2, start + 3):
        state = run(cut(candles, days), tmp_path)
    for account in state["accounts"].values():
        assert account["taxed"] and account["year"] == candles[BTC].index[start + 2].year
        assert account["cash"] >= 0 and set(account["basis"]) == set(account["qty"])


def test_steady_report_runs():
    data = {s: f.set_axis(f.index + timedelta(days=700)) for s, f in
            {BTC: walk(1900, 3), GOLD: walk(1900, 4, vol=0.01)}.items()}
    old = walk(1600, 6)
    old = old.set_axis(old.index - timedelta(days=850))
    assert "2022-2024" in steady_text(data, dict.fromkeys(OLDER, old))
