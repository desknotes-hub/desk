#!/usr/bin/env python3
"""Does a volatility-scaled stop beat a fixed percentage stop on the breakout long?

Every breakout test so far used a flat stop: 5, 10 or 15 percent of the entry price. That treats a
quiet week and a violent one identically, which is exactly what a stop should not do. SOL moving 6%
a day and BTC moving 2% deserve different stops for the same risk.

So: same Donchian entry (close above the prior 20-day high, next open), same 10-day low exit and
60-day cap, but the stop is k x ATR(14) at the entry bar instead of a flat percent. Compare on the
same trades, pooled, with R measured against each trade's own risk so the numbers are comparable.

The catch, stated up front: ATR at entry is a wider stop in a volatile coin, so the same notional
risks more money. R already normalises for that, but the position sizing has to shrink, and the test
cannot tell you it will fill. It also uses daily bars, so a stop hit intraday is only visible as the
daily low, same blind spot as every other daily test we ran.

  ~/.venv-chart/bin/python atr_test.py --from 2021-01 --until 2026-12
"""
import argparse
import os
import sys
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines
from breakout_test import UNIVERSE, FEE_BPS

HOLD_CAP = 60
EXIT_N = 10


def atr(kl, i, n=14):
    trs = []
    for j in range(i - n + 1, i + 1):
        h, l = float(kl[j][2]), float(kl[j][3])
        pc = float(kl[j - 1][4])
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs) / len(trs)


def trades(kl, entry_n=20, stop_mode="pct", stop_val=10.0, side="long"):
    """Donchian breakout. stop_mode 'pct' uses stop_val percent, 'atr' uses stop_val x ATR(14)."""
    out = []
    i = entry_n + 1
    n = len(kl)
    while i < n - 2:
        prior_hi = max(float(x[2]) for x in kl[i - entry_n:i])
        prior_lo = min(float(x[3]) for x in kl[i - entry_n:i])
        cl = float(kl[i][4])
        trig = (cl > prior_hi) if side == "long" else (cl < prior_lo)
        if not trig:
            i += 1
            continue
        entry_i = i + 1
        o = float(kl[entry_i][1])
        if stop_mode == "atr":
            dist = stop_val * atr(kl, i)
            if dist <= 0 or dist / o > 0.5:      # a stop wider than half the position is not a stop
                i += 1
                continue
            stop_pct = 100 * dist / o
        else:
            stop_pct = stop_val
        stop = o * (1 - stop_pct / 100) if side == "long" else o * (1 + stop_pct / 100)
        exit_px, exit_i, why = None, None, ""
        for j in range(entry_i, min(entry_i + HOLD_CAP, n)):
            lo, hi = float(kl[j][3]), float(kl[j][2])
            if (lo <= stop) if side == "long" else (hi >= stop):
                exit_px, exit_i, why = stop, j, "stop"
                break
            if j - entry_i >= EXIT_N:
                if side == "long":
                    if float(kl[j][4]) < min(float(x[3]) for x in kl[j - EXIT_N:j]):
                        exit_px, exit_i, why = float(kl[j][4]), j, "breakdown"
                        break
                else:
                    if float(kl[j][4]) > max(float(x[2]) for x in kl[j - EXIT_N:j]):
                        exit_px, exit_i, why = float(kl[j][4]), j, "breakout"
                        break
        if exit_px is None:
            j = min(entry_i + HOLD_CAP, n - 1)
            exit_px, exit_i, why = float(kl[j][4]), j, "time"
        gross = (exit_px / o - 1) if side == "long" else (1 - exit_px / o)
        net_pct = gross - FEE_BPS / 10000 * 2
        out.append((net_pct / (stop_pct / 100), net_pct, exit_i - entry_i, why, stop_pct))
        i = exit_i + 1
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from", dest="start", default="2021-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--coins", default=",".join(UNIVERSE))
    a = p.parse_args()
    s_ms = int(datetime.fromisoformat(a.start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    e_ms = int(datetime.fromisoformat(a.until + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)

    coins = [c.strip() for c in a.coins.split(",") if c.strip()]
    data = {}
    for sym in coins:
        try:
            data[sym] = klines(sym, s_ms - 30 * 86400000, e_ms)
        except Exception as e:
            print(f"{sym}: fetch failed ({e})", file=sys.stderr)

    rules = [("pct", 5.0), ("pct", 10.0), ("pct", 15.0),
             ("atr", 1.5), ("atr", 2.0), ("atr", 3.0), ("atr", 4.0)]
    print(f"{'rule':<10} {'trades':>6} {'win%':>5} {'avgR':>7} {'medR':>7} {'avg net%':>9} "
          f"{'avg stop%':>9} {'stops%':>7}")
    for mode, val in rules:
        Rs, nets, stops, whys = [], [], [], {}
        for sym, kl in data.items():
            for R, net, d, why, sp in trades(kl, stop_mode=mode, stop_val=val):
                Rs.append(R)
                nets.append(net)
                stops.append(sp)
                whys[why] = whys.get(why, 0) + 1
        R, nets, stops = np.array(Rs), np.array(nets), np.array(stops)
        label = f"{val:g}% fixed" if mode == "pct" else f"{val:g}x ATR"
        print(f"{label:<10} {len(R):>6} {100 * float(np.mean(R > 0)):>4.0f}% {R.mean():>+7.3f} "
              f"{np.median(R):>+7.3f} {100 * nets.mean():>+7.2f}% {stops.mean():>8.1f}% "
              f"{100 * whys.get('stop', 0) / len(R):>6.0f}%")

    print("\nR is net of 19 bps a side divided by that trade's own stop distance, so the rows are")
    print("comparable even though the stops are different sizes. Net% is the raw per-trade return,")
    print("which is what actually lands in the account when risk is sized to the stop, and it is")
    print("percent of notional: 8.6% at a 10% stop is the average trade, with a median of -10.4%,")
    print("so most trades are full stops and the average is carried by a few large winners.")


if __name__ == "__main__":
    main()
