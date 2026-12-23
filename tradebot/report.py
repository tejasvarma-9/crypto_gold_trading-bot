"""Plain-text results for the research study and the paper league."""

from __future__ import annotations

from pathlib import Path

from .league import BENCHMARKS, MAIN, STARTING_CASH, STRATEGIES, equity_table
from .portfolio import run_portfolio
from .research import DOUBLE, LOCKED, OLDER, OLDER_END, SLEEVE_SIZE, TRAIN, hold, older_candles, study, study_steady
from .signals import BTC, CORES, GOLD, STEADY, Candles, account_weights


def _row(name: str, s: dict) -> str:
    return f"| {name} | {s['total_return']:+.1%} | {s['yearly_return']:+.1%} | {s['max_drawdown']:.1%} | {s['orders']} |"


def research_text(candles: Candles) -> str:
    found = study(candles)
    head = ["| | Return | Per year | Worst drop | Orders |", "|---|---|---|---|---|"]
    lines = ["Gates (2022-2024 only)", ""]
    for group in ("cores", "sleeves"):
        for name, s in found[group].items():
            lines.append(f"- {name}: {'PASS' if s['passed'] else 'fail'}, return {s['total_return']:+.1%}, "
                         f"worst drop {s['max_drawdown']:.1%}, neighbours {', '.join(f'{n:+.0%}' for n in s['neighbours'])}")
    if found["core"] is None:
        return "\n".join([*lines, "", "No core passed, so there is nothing to test."])
    pick = account_weights(candles, found["core"], found["picked"], SLEEVE_SIZE)
    lines += ["", f"Picked: {found['core']} + {', '.join(found['picked']) or 'no sleeves'}"]
    for title, window in (("Training years 2022-2024", TRAIN), ("Locked years 2025 onwards", LOCKED)):
        lines += ["", title, "", *head, _row("**picked system**", run_portfolio(candles, pick, *window).stats)]
        if window is LOCKED:
            lines.append(_row("picked, double costs", run_portfolio(candles, pick, *window, **DOUBLE).stats))
        for name, b, g in (("hold BTC", 1, 0), ("hold gold", 0, 1), ("hold half and half", 0.5, 0.5)):
            lines.append(_row(name, run_portfolio(candles, hold(candles, b, g), *window).stats))
        for name, rule in CORES.items():
            lines.append(_row(name, run_portfolio(candles, rule(candles), *window).stats))
    return "\n".join(lines)


def steady_text(candles: Candles, coins: dict) -> str:
    """The second study: new rules, after Indian tax. ``coins`` maps a coin
    name to its daily candles since 2018."""
    def stats(data, weights, *window):
        return run_portfolio(data, weights, *window, taxed=True).stats

    found = study_steady(candles)
    pick = found["picked"]
    lines = ["All figures are after fees, slippage and Indian tax, as if everything were sold at the end.", ""]
    for name, s in found["rules"].items():
        lines.append(f"- {name}: {'PASS' if s['passed'] else 'fail'} on 2022-2024, neighbours "
                     f"{', '.join(f'{n:+.0%}' for n in s['neighbours'])}, double costs {s['double_cost']:+.0%}")
    if pick is None:
        return "\n".join([*lines, "", "Nothing passed."])
    lines += ["", f"Picked: {pick}", "", f"2018-2021, never used for any choice: {pick} against holding", "",
              "| | Return | Per year | Worst drop | Orders |", "|---|---|---|---|---|"]
    for coin, start in OLDER.items():
        data = older_candles(coins[coin])
        lines.append(_row(f"**{coin}, {pick}**", stats(data, STEADY[pick](data), start, OLDER_END)))
        lines.append(_row(f"{coin}, hold", stats(data, hold(data, 1, 0), start, OLDER_END)))
    everything = {**STEADY, **CORES, "hold BTC": lambda c: hold(c, 1, 0), "hold gold": lambda c: hold(c, 0, 1),
                  "hold half and half": lambda c: hold(c, 0.5, 0.5)}
    for title, window in (("2022-2024 (used to choose)", TRAIN), ("2025 onwards (seen before these rules were written)", LOCKED)):
        lines += ["", title, "", "| | Return | Per year | Worst drop | Orders |", "|---|---|---|---|---|"]
        lines += [_row(n, stats(candles, rule(candles), *window)) for n, rule in everything.items()]
    return "\n".join(lines)


def write_report(state: dict, folder: str | Path) -> str:
    table = equity_table(folder)
    drops = (1 - table / table.cummax().clip(lower=STARTING_CASH)).max()
    accounts = state["accounts"]
    lines = [
        "# Paper league",
        "",
        f"Simulated money, live prices, after Indian tax (30% + cess on wins, 1% TDS). Started {state['started'][:10]}, updated {state['updated']} "
        f"(daily runs: {len(table)}).",
        "",
        f"BTC {state['prices'][BTC]:,.0f} · gold (PAXG) {state['prices'][GOLD]:,.0f}",
        "",
        "| Account | Equity | Return | Worst drop | Holding now |",
        "|---|---|---|---|---|",
    ]
    for name in sorted(accounts, key=lambda n: -accounts[n]["equity"]):
        a = accounts[name]
        held = ", ".join(f"{s.split('/')[0]} {q * state['prices'][s] / a['equity']:.0%}" for s, q in a["qty"].items())
        label = f"{name} (benchmark)" if name in BENCHMARKS else f"**{name}** (main)" if name == MAIN else name
        lines.append(f"| {label} | {a['equity']:,.2f} | {a['equity'] / STARTING_CASH - 1:+.2%} | {drops[name]:.1%} | "
                     f"{'HALTED' if a['halted'] else held or 'cash'} |")
    lines += ["", f"{len(STRATEGIES)} strategies run at once, so one will look good by luck. "
              "Judge after months, against the benchmarks, not after a good week.", ""]
    text = "\n".join(lines)
    (Path(folder) / "REPORT.md").write_text(text)
    return text
