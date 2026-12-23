"""Plain-text results for the research study and the paper league."""

from __future__ import annotations

from pathlib import Path

from .league import BENCHMARKS, STARTING_CASH, STRATEGIES, equity_table
from .portfolio import run_portfolio
from .research import DOUBLE, LOCKED, SLEEVE_SIZE, TRAIN, hold, study
from .signals import BTC, CORES, GOLD, Candles, account_weights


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


def write_report(state: dict, folder: str | Path) -> str:
    table = equity_table(folder)
    drops = (1 - table / table.cummax().clip(lower=STARTING_CASH)).max()
    accounts = state["accounts"]
    lines = [
        "# Paper league",
        "",
        f"Simulated money, live prices. Started {state['started'][:10]}, updated {state['updated']} "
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
        label = f"{name} (benchmark)" if name in BENCHMARKS else name
        lines.append(f"| {label} | {a['equity']:,.2f} | {a['equity'] / STARTING_CASH - 1:+.2%} | {drops[name]:.1%} | "
                     f"{'HALTED' if a['halted'] else held or 'cash'} |")
    lines += ["", f"{len(STRATEGIES)} strategies run at once, so one will look good by luck. "
              "Judge after months, against the benchmarks, not after a good week.", ""]
    text = "\n".join(lines)
    (Path(folder) / "REPORT.md").write_text(text)
    return text
