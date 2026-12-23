"""The daily paper-trading league: every strategy trades its own simulated
$10,000 on live prices, next to accounts that just hold BTC or gold.

One run handles one closed UTC day. Running it again the same day changes
nothing, and a missed day is caught up by the next run.
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Mapping

import pandas as pd

from .portfolio import Account, rebalance
from .research import COSTS, SLEEVE_SIZE, hold
from .signals import CORES, Candles, account_weights

STARTING_CASH = 10_000.0
KILL_DRAWDOWN = 0.35  # a strategy this far below its peak sells everything and stops

# Frozen on 2026-12-23. "course_pick" is what research.study() chose on
# 2022-2024; it then lost money on 2025 onwards.
STRATEGIES = {
    "course_pick": lambda c: account_weights(c, "btc_gold_switch", ["gold_breakout"], SLEEVE_SIZE),
    **CORES,
}
BENCHMARKS = {
    "hold_btc": lambda c: hold(c, 1.0, 0.0),
    "hold_gold": lambda c: hold(c, 0.0, 1.0),
    "hold_half_half": lambda c: hold(c, 0.5, 0.5),
}


def load(folder: str | Path) -> dict:
    path = Path(folder) / "accounts.json"
    return json.loads(path.read_text()) if path.exists() else {"last_day": None, "started": None, "accounts": {}}


def run_day(candles: Candles, prices: Mapping[str, float], now: datetime, folder: str | Path) -> dict:
    state = load(folder)
    day = next(iter(candles.values())).index[-1].date()
    if day != (now - timedelta(days=1)).date():
        raise RuntimeError(f"latest closed candle is {day}; refusing to trade on old prices")
    if state["last_day"] == str(day):
        return state

    stamp = now.isoformat(timespec="seconds")
    trades, curve = [], []
    for name, rule in {**STRATEGIES, **BENCHMARKS}.items():
        saved = state["accounts"].get(name, {"cash": STARTING_CASH, "qty": {}, "peak": STARTING_CASH, "halted": False})
        account = Account(saved["cash"], dict(saved["qty"]))
        equity = account.equity(prices)
        peak = max(saved["peak"], equity)
        halted = saved["halted"] or bool(name in STRATEGIES and equity <= peak * (1 - KILL_DRAWDOWN))
        targets = dict.fromkeys(prices, 0.0) if halted else rule(candles).iloc[-1].to_dict()
        for fill in rebalance(account, prices, targets, **COSTS):
            trades.append({"time": stamp, "account": name, **fill})
        equity = account.equity(prices)
        state["accounts"][name] = {"cash": account.cash, "qty": account.qty, "peak": peak, "halted": halted,
                                   "equity": equity, "targets": targets}
        curve.append({"time": stamp, "account": name, "equity": round(equity, 2)})

    state["started"] = state["started"] or stamp
    state.update(last_day=str(day), updated=stamp, prices=dict(prices))
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    # The state goes last: a crash before it means the day is simply redone.
    _append(folder / "trades.csv", trades, ["time", "account", "symbol", "side", "qty", "price", "fee"], stamp)
    _append(folder / "equity.csv", curve, ["time", "account", "equity"], stamp)
    tmp = folder / "accounts.json.tmp"
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    os.replace(tmp, folder / "accounts.json")
    return state


def _append(path: Path, rows: list[dict], columns: list[str], stamp: str) -> None:
    """Add this run's rows, dropping any left by a run that crashed the same day."""
    kept = []
    if path.exists():
        with path.open(newline="") as fh:
            kept = [r for r in csv.DictReader(fh) if r["time"][:10] != stamp[:10]]
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows([*kept, *rows])


def equity_table(folder: str | Path) -> pd.DataFrame:
    rows = pd.read_csv(Path(folder) / "equity.csv")
    return rows.pivot(index="time", columns="account", values="equity")
