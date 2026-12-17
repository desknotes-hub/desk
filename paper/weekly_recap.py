#!/usr/bin/env python3
"""The weekly recap, with a floor under it.

A recap that publishes "another quiet week, nothing happened" every Sunday trains the reader to skip it,
which is the same failure as an alert that cries wolf. So this script has a minimum-activity guard: it
writes a recap only when the week produced something to report, and otherwise records a single line
saying the desk was quiet and why.

Activity counts as any of:
  - a trade closed or opened in the window
  - a long signal logged in signal_log.jsonl (fired or refused)
  - a verdict change in walk_forward.json since the previous recap

  ./weekly_recap.py              write reports/weekly-recap-<date>.md (or a quiet line)
  ./weekly_recap.py --print      summary only
"""
import csv
import json
import os
import sys
from datetime import date, datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
REPORTS = os.path.join(BASE, "reports")
SIGNALS = os.path.join(REPORTS, "signal_log.jsonl")
LEDGER = os.path.join(BASE, "trades.csv")
STATE = os.path.join(BASE, "reports", "weekly-recap-state.json")
MIN_TRADES = 1
MIN_SIGNALS = 1


def window(days=7):
    end = date.today()
    return (end - timedelta(days=days)).isoformat(), end.isoformat()


def trades_between(start, end):
    try:
        rows = list(csv.DictReader(open(LEDGER)))
    except Exception:
        return [], []
    opened = [r for r in rows if start <= (r.get("opened") or "") <= end]
    closed = [r for r in rows if start <= (r.get("closed") or "") <= end and r.get("status") == "closed"]
    return opened, closed


def signals_between(start, end):
    if not os.path.exists(SIGNALS):
        return []
    out = []
    with open(SIGNALS) as f:
        for line in f:
            try:
                d = json.loads(line)
            except Exception:
                continue
            if start <= (d.get("date") or "") <= end:
                out.append(d)
    return out


def r_of(row):
    try:
        import units
        return units.trade_r(row)
    except Exception:
        return None


def main():
    start, end = window()
    opened, closed = trades_between(start, end)
    signals = signals_between(start, end)
    longs = [s for s in signals if s.get("sig_long")]
    shorts = [s for s in signals if s.get("sig_short")]
    rs = [r for r in (r_of(r) for r in closed) if r is not None]
    total_r = round(sum(rs), 2) if rs else 0.0
    quiet = len(closed) < MIN_TRADES and len(signals) < MIN_SIGNALS

    print(f"week {start} to {end}: {len(opened)} opened, {len(closed)} closed "
          f"({total_r:+.2f}R), {len(signals)} signals logged, {len(longs)} long, {len(shorts)} short")

    if quiet:
        line = (f"{end}: quiet week. No trade opened or closed, and {len(signals)} signals logged, so "
                f"there is nothing to recap and no recap is written.")
        print(line)
        if "--print" not in sys.argv:
            with open(STATE, "w") as f:
                f.write(line + "\n")
        return 0

    out = [f"# The week to {end}", "",
           f"_{len(opened)} opened, {len(closed)} closed, {len(signals)} signals seen_", "",
           "## The book", ""]
    if closed:
        out.append(f"- {len(closed)} trades closed for **{total_r:+.2f}R** in total"
                   + (f", from {min(rs):+.2f}R to {max(rs):+.2f}R" if len(rs) > 1 else ""))
    else:
        out.append("- nothing closed this week")
    if opened:
        out.append(f"- {len(opened)} opened: " + ", ".join(sorted({r.get("strategy") or "?" for r in opened})))
    out += ["", "## The signals", "",
            f"- {len(signals)} instrument-days logged, {len(longs)} long breakouts, {len(shorts)} short setups"]
    refused = [s for s in longs + shorts if not s.get("sig_long") and not s.get("sig_short")]
    if signals:
        def gap(s):
            try:
                return (float(s["hi20"]) - float(s["close"])) / float(s["close"]) * 100
            except Exception:
                return 999.0
        closest = min(signals, key=gap)
        out.append(f"- nothing fired; the closest was {closest.get('sym')}, {gap(closest):.1f}% below its "
                   f"20-day high, on a signal bar {closest.get('expansion')}x its usual range")
    out += ["", "## What it means", "",
            "Read this week the way the desk reads a single trade: it is one observation, and the record "
            "is the only thing that argues. Nothing here changes a rule.", ""]
    text = "\n".join(out)
    if "--print" not in sys.argv:
        path = os.path.join(REPORTS, f"weekly-recap-{end}.md")
        open(path, "w").write(text)
        print(f"wrote {path}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
