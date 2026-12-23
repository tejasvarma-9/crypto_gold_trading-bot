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


# --- steady: few trades, equal risk in each asset ----------------------------
# Tax and TDS punish trading, and BTC moves about three times as much as gold.
# So these size each asset by its volatility and ignore small weight changes.


def risk_size(frame: pd.DataFrame, target_vol: float, cap: float, window: int = 60) -> pd.Series:
    """The weight that gives an asset ``target_vol`` of yearly movement."""
    vol = frame["close"].pct_change().rolling(window).std() * np.sqrt(365)
    return (target_vol / vol).clip(upper=cap).fillna(0.0)


def sticky(weights: pd.DataFrame, step: float) -> pd.DataFrame:
    """Keep each weight until the wanted one is ``step`` away, or drops to zero."""
    wanted = weights.to_numpy()
    held = np.zeros_like(wanted)
    for i in range(1, len(wanted)):
        move = (np.abs(wanted[i] - held[i - 1]) >= step) | (wanted[i] == 0)
        held[i] = np.where(move, wanted[i], held[i - 1])
    return pd.DataFrame(held, index=weights.index, columns=weights.columns)


def buffered_trend(frame: pd.DataFrame, line: int, buffer: float) -> pd.Series:
    """In once the close is ``buffer`` above its average, out once it is
    ``buffer`` below. In between nothing changes, which avoids whipsaws."""
    close = frame["close"].to_numpy()
    average = frame["close"].rolling(line).mean().to_numpy()
    held, state = np.zeros(len(close)), 0.0
    for i in range(len(close)):
        if close[i] > average[i] * (1 + buffer):
            state = 1.0
        elif close[i] < average[i] * (1 - buffer):
            state = 0.0
        held[i] = state
    return pd.Series(held, index=frame.index)


def _steady(candles: Candles, btc_on, gold_on, target_vol: float, step: float) -> pd.DataFrame:
    btc = btc_on * risk_size(candles[BTC], target_vol, 0.5)
    gold = gold_on * risk_size(candles[GOLD], target_vol, 0.7)
    weights = _weights(candles, btc=btc, gold=gold)
    return sticky(weights.div(weights.sum(axis=1).clip(lower=1.0), axis=0), step)


def risk_parity(candles: Candles, target_vol: float = 0.12, step: float = 0.15) -> pd.DataFrame:
    """Always hold both, sized so each moves the account about equally."""
    return _steady(candles, 1.0, 1.0, target_vol, step)


def steady_trend(candles: Candles, line: int = 200, buffer: float = 0.03, target_vol: float = 0.12, step: float = 0.15) -> pd.DataFrame:
    """``risk_parity``, but each asset only while it is clearly in an uptrend."""
    return _steady(candles, buffered_trend(candles[BTC], line, buffer), buffered_trend(candles[GOLD], line, buffer), target_vol, step)


def steady_vote(candles: Candles, scale: float = 1.0, target_vol: float = 0.12, step: float = 0.15) -> pd.DataFrame:
    """``steady_trend`` with three averages voting, so one line can't decide alone."""
    def vote(frame):
        return sum(buffered_trend(frame, int(line * scale), 0.03) for line in (100, 150, 200)) / 3

    return _steady(candles, vote(candles[BTC]), vote(candles[GOLD]), target_vol, step)


STEADY: dict[str, Callable[..., pd.DataFrame]] = {f.__name__: f for f in (risk_parity, steady_trend, steady_vote)}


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
