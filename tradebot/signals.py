"""Daily strategies for BTC and gold (PAXG).

Every strategy maps candle history to target weights: the share of the account
each asset should hold, decided at a day's close and traded after it. Weights
depend on price history only, so the backtest and the paper bot get the same
answer from the same function. Long only, and weights never sum above 1.
"""

from __future__ import annotations

from typing import Callable, Mapping

import numpy as np
import pandas as pd

BTC, GOLD = "BTC/USDT", "PAXG/USDT"
SYMBOLS = (BTC, GOLD)
Candles = Mapping[str, pd.DataFrame]


def align(candles: Candles) -> dict[str, pd.DataFrame]:
    """Keep only the days every symbol has a candle for."""
    index = None
    for frame in candles.values():
        index = frame.index if index is None else index.intersection(frame.index)
    return {s: frame.loc[index] for s, frame in candles.items()}


def _weights(candles: Candles, **by_name) -> pd.DataFrame:
    index = candles[BTC].index
    return pd.DataFrame({BTC: by_name.get("btc", 0.0), GOLD: by_name.get("gold", 0.0)}, index=index).astype(float)


def uptrend(frame: pd.DataFrame, line: int) -> pd.Series:
    """Close above its ``line``-day average. False until there is enough history."""
    return frame["close"] > frame["close"].rolling(line).mean()


# --- cores: what most of the account holds ---------------------------------


def btc_gold_switch(candles: Candles, line: int = 200) -> pd.DataFrame:
    """BTC while it is in an uptrend, otherwise gold."""
    up = uptrend(candles[BTC], line)
    return _weights(candles, btc=up, gold=~up)


def btc_cash_switch(candles: Candles, line: int = 200) -> pd.DataFrame:
    return _weights(candles, btc=uptrend(candles[BTC], line))


def gold_trend(candles: Candles, line: int = 200) -> pd.DataFrame:
    return _weights(candles, gold=uptrend(candles[GOLD], line))


def split_trend(candles: Candles, line: int = 200) -> pd.DataFrame:
    """Half the account for each asset, each held only in its own uptrend."""
    return _weights(candles, btc=0.5 * uptrend(candles[BTC], line), gold=0.5 * uptrend(candles[GOLD], line))


def calm_switch(candles: Candles, line: int = 200, target_vol: float = 0.30, window: int = 30) -> pd.DataFrame:
    """Like ``btc_gold_switch`` but holds less BTC when it is volatile; the
    rest of the account sits in gold."""
    vol = candles[BTC]["close"].pct_change().rolling(window).std() * np.sqrt(365)
    btc = (target_vol / vol).clip(upper=1.0).fillna(0.0) * uptrend(candles[BTC], line)
    return _weights(candles, btc=btc, gold=1.0 - btc)


CORES: dict[str, Callable[..., pd.DataFrame]] = {
    f.__name__: f for f in (btc_gold_switch, btc_cash_switch, gold_trend, split_trend, calm_switch)
}


# --- sleeves: small short-term trades on one asset --------------------------


def rsi(close: pd.Series, period: int = 2) -> pd.Series:
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    return 100 * gain / (gain + loss)


def _hold(entry: pd.Series, exit_: pd.Series, frame: pd.DataFrame, stop: float | None, max_days: int | None) -> pd.Series:
    """1 on days the sleeve wants to be in, decided at that day's close. The
    entry price is the next day's open. Stops are checked at the close."""
    enter, leave = entry.to_numpy(), exit_.to_numpy()
    opens, closes = frame["open"].to_numpy(), frame["close"].to_numpy()
    held = np.zeros(len(frame))
    start = None  # bar of the entry signal
    for i in range(len(frame)):
        if start is None:
            if enter[i]:
                start = i
        elif (
            leave[i]
            or (max_days is not None and i - start >= max_days)
            or (stop is not None and closes[i] <= opens[start + 1] * (1 - stop))
        ):
            start = None
        held[i] = start is not None
    return pd.Series(held, index=frame.index)


def dip(frame: pd.DataFrame, level: int = 10, exit_line: int = 5) -> pd.Series:
    """Buy a sharp drop inside an uptrend, sell the bounce."""
    close = frame["close"]
    return _hold((rsi(close) < level) & uptrend(frame, 200), close > close.rolling(exit_line).mean(), frame, 0.08, 10)


def breakout(frame: pd.DataFrame, high: int = 50, low: int = 20) -> pd.Series:
    """Buy a new high inside an uptrend, sell a new low or a lost uptrend."""
    close, up = frame["close"], uptrend(frame, 200)
    return _hold((close >= close.rolling(high).max()) & up, (close <= close.rolling(low).min()) | ~up, frame, None, None)


SLEEVES: dict[str, tuple[str, Callable[..., pd.Series]]] = {
    "btc_dip": (BTC, dip),
    "gold_dip": (GOLD, dip),
    "btc_breakout": (BTC, breakout),
    "gold_breakout": (GOLD, breakout),
}


def sleeve_weights(candles: Candles, name: str, **params) -> pd.DataFrame:
    symbol, rule = SLEEVES[name]
    held = rule(candles[symbol], **params)
    return _weights(candles, **{"btc" if symbol == BTC else "gold": held})


def account_weights(candles: Candles, core: str, sleeves: list[str], sleeve_size: float) -> pd.DataFrame:
    """The whole account: each sleeve gets a fixed slot, the core gets the rest."""
    total = CORES[core](candles) * (1 - sleeve_size * len(sleeves))
    for name in sleeves:
        total = total + sleeve_weights(candles, name) * sleeve_size
    return total
