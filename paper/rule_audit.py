#!/usr/bin/env python3
"""Check that the rule the desk says it trades is the rule the code actually trades.

Three separate bugs on 2026-12-12 were the same thing: the code and the claim had drifted and nothing
complained. A missing exit, an entry at the wrong price, a retired trail still attached to an open
trade. None of those raise an exception. They just quietly make the track record describe something
other than the strategy.

So this file checks the claims against the artefacts, mechanically:

  1 every live strategy has all three exits implemented in monitor.py
  2 the risk size in rules.py comes from risk_state.json, not a hardcoded constant that has drifted
  3 no open trend trade carries a trailing stop (trails were retired on 2026-12-08)
  4 stop direction is right: a long's stop is below its entry, a short's is above
  5 open trades stay inside the config's risk, margin and position limits
  6 every open instrument is whitelisted and executable
  7 time stops do not exceed the tested cap
  8 strategies in the ledger are ones we actually run

Exit code 1 if anything is wrong, so cron or a human can act. No model, no network.

  ./rule_audit.py
"""
import csv
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
TREND = ("breakout-long", "rel-weak-short")
# every live rule whose own exit is "close back through the opposite Donchian level". fade-short was
# added on 2026-12-18 and was missing from both this list and monitor.py's, so a fade trade would have
# held past its cover level with nothing complaining. Keep the two lists identical.
DONCHIAN_EXIT = ("breakout-long", "rel-weak-short", "fade-short")
TESTED_CAP = 60


def load(name, default=None):
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        return default
    with open(p) as f:
        return json.load(f) if name.endswith(".json") else f.read()


def rows():
    with open(os.path.join(BASE, "trades.csv"), newline="") as f:
        return list(csv.DictReader(f))


def whitelist():
    with open(os.path.join(BASE, "whitelist.csv"), newline="") as f:
        return {r["instrument"]: r for r in csv.DictReader(f)}


def main():
    problems = []
    rs = rows()
    c = load("config.json", {})
    state = load("risk_state.json", {})
    wl = whitelist()
    monitor = load("monitor.py", "")
    rules = load("rules.py", "")

    # 1 exits implemented for every trend strategy
    for name in ("stop", "time stop", "10-day"):
        if name not in monitor:
            problems.append(f"monitor.py has no '{name}' exit, so a trend trade is not trading the "
                            f"rule that was tested")
    scoped = 'r["strategy"] in ("' + '", "'.join(DONCHIAN_EXIT) + '")'
    if scoped not in monitor:
        problems.append("monitor.py does not scope the 10-day exit to "
                        f"{', '.join(DONCHIAN_EXIT)}, so one of them trades without its tested exit")

    # 2 sizing comes from state, not a constant
    if "risk_for(" not in rules:
        problems.append("rules.py does not read risk_state.json, so self_review cannot resize the book")
    if not state:
        problems.append("risk_state.json missing, sizes have no owner")
    for strat in DONCHIAN_EXIT:
        if strat not in state:
            problems.append(f"risk_state.json has no entry for {strat}")

    # 3, 4, 5, 6, 7, 8 per open trade
    openn = [r for r in rs if r["status"] == "open"]
    for r in openn:
        tid, inst = r["id"], r["instrument"]
        qty, entry, stop = float(r["qty"]), float(r["entry"]), float(r["stop"] or 0)
        strat, side = r["strategy"], r["side"]
        if r["trail_pct"]:
            problems.append(f"#{tid} {inst}: carries a {r['trail_pct']}% trail, but trails were retired "
                            f"on 2026-12-08 after the minute-bar test")
        if stop:
            if side == "long" and not stop < entry:
                problems.append(f"#{tid} {inst}: long with stop {stop} above entry {entry}")
            if side == "short" and not stop > entry:
                problems.append(f"#{tid} {inst}: short with stop {stop} below entry {entry}")
        if qty <= 0:
            problems.append(f"#{tid} {inst}: qty {qty}")
        risk_dkk = abs(entry - stop) * qty * float(c.get("fx_usd_dkk", 6.87))
        eq = float(c.get("equity_dkk", 500))
        pct = 100 * risk_dkk / eq if eq else 0
        if pct > float(c.get("max_risk_per_trade_pct", 10)) + 0.5:
            problems.append(f"#{tid} {inst}: risks {pct:.1f}% of equity, cap is "
                            f"{c.get('max_risk_per_trade_pct')}%")
        if inst not in wl:
            problems.append(f"#{tid} {inst}: not on the whitelist")
        elif r["executable"] != "yes":
            problems.append(f"#{tid} {inst}: not executable, so it is not a real trade")
        tsd = r.get("time_stop_days") or ""
        if strat in TREND and tsd and int(float(tsd)) > TESTED_CAP:
            problems.append(f"#{tid} {inst}: time stop {tsd}d exceeds the tested {TESTED_CAP}d cap")
        if strat in TREND and not tsd:
            problems.append(f"#{tid} {inst}: no time stop, and the tested rule has one")

    known = set(TREND) | set(DONCHIAN_EXIT) | {"trend-short", "momo-short", "carry", "sprint-dip", "momo-long", "manual"}
    for r in rs:
        if r["strategy"] not in known:
            problems.append(f"#{r['id']}: strategy '{r['strategy']}' is not one we run")

    # margin and position limits across the book
    margin = sum(float(r["margin_dkk"] or 0) for r in openn)
    eq = float(c.get("equity_dkk", 500))
    if eq and 100 * margin / eq > float(c.get("max_margin_pct_of_equity", 60)) + 0.5:
        problems.append(f"open margin {margin:.0f} DKK is over the "
                        f"{c.get('max_margin_pct_of_equity')}% cap")
    if len(openn) > int(c.get("max_open_positions", 2)):
        problems.append(f"{len(openn)} open positions, cap is {c.get('max_open_positions')}")

    if problems:
        print("### Rule audit problems")
        for p in problems:
            print(f"  - {p}")
        print(f"\nrule audit: {len(problems)} problem(s)")
        return 1
    print("rule audit: clean, the code matches the claims")
    return 0


if __name__ == "__main__":
    sys.exit(main())
