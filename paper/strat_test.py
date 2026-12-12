#!/usr/bin/env python3
"""Stop-distance and time-stop grid for the short rule, on minute data.

The strategy question that minute data can actually answer: is a 6.5% stop and a 10-day time stop
the right pair, or were they picked because daily bars hid the path? Every entry is a short at
00:00 UTC, stops are checked against minute highs (adverse first), the time stop exits at the close
of the deadline bar, and results are expressed in R so a 2% stop and a 6.5% stop are comparable.

Needs numpy, so run it with the chart venv:
  ~/.venv-chart/bin/python strat_test.py --from 2025-01 --until 2026-12
  ~/.venv-chart/bin/python strat_test.py --filter 200dma
"""
import argparse
import csv
import gzip
import os
from datetime import datetime, timezone

import numpy as np

LOCAL = os.path.expanduser("~/scratch/intraday")
QTY = 0.00075
FEE_BPS = 19
FX = 6.87
BARS_PER_DAY = 1440


def months(a, b):
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    out = []
    while (ya, ma) <= (yb, mb):
        out.append(f"{ya:04d}-{ma:02d}")
        ma += 1
        if ma == 13:
            ya, ma = ya + 1, 1
    return out


def load(sym, ms):
    ts, highs, lows, closes = [], [], [], []
    for ym in ms:
        p = os.path.join(LOCAL, sym, f"{ym}.csv.gz")
        if not os.path.exists(p):
            raise SystemExit(f"missing {p}")
        with gzip.open(p, "rt") as f:
            for r in csv.DictReader(f):
                ts.append(int(r["t"]))
                highs.append(float(r["h"]))
                lows.append(float(r["l"]))
                closes.append(float(r["c"]))
    t = np.array(ts, dtype=np.int64)
    return t, np.array(highs), np.array(lows), np.array(closes)


def day_starts(t):
    """Index of the first bar of each UTC day."""
    days = (t // 86400000).astype(np.int64)
    idx = np.flatnonzero(np.r_[True, days[1:] != days[:-1]])
    return idx, days[idx]


def dma_filter(t, closes, days, period=200):
    """True when the day's open is below its rolling mean, i.e. a downtrend regime."""
    day_close = {}
    for i, d in zip(range(len(t)), days):
        day_close[int(d)] = float(closes[i])
    ds = sorted(int(x) for x in days)
    closes_by_day = {d: day_close[d] for d in ds}
    order = sorted(closes_by_day)
    vals = np.array([closes_by_day[d] for d in order], dtype=float)
    below = {}
    for i, d in enumerate(order):
        if i < period:
            below[d] = True          # before the average exists, do not filter
            continue
        ma = vals[i - period + 1:i + 1].mean()
        below[d] = vals[i] < ma
    return below


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sym", default="BTCUSDT")
    p.add_argument("--from", dest="start", default="2025-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--stops", default="2,3,4,5,6.5")
    p.add_argument("--times", default="2,3,5,10")
    p.add_argument("--filter", dest="filt", default="none", choices=["none", "200dma"])
    p.add_argument("--qty", type=float, default=QTY)
    a = p.parse_args()

    t, h, l, c = load(a.sym, months(a.start, a.until))
    idx, days = day_starts(t)
    print(f"{a.sym}: {len(t):,} minute bars, {len(idx)} entry days "
          f"({datetime.fromtimestamp(t[idx[0]] / 1000, timezone.utc):%Y-%m-%d} to "
          f"{datetime.fromtimestamp(t[idx[-1]] / 1000, timezone.utc):%Y-%m-%d})")

    keep = np.ones(len(idx), dtype=bool)
    if a.filt == "200dma":
        below = dma_filter(t, c, days)
        keep = np.array([below[int(d)] for d in days], dtype=bool)
        print(f"200dma filter: {keep.sum()} of {len(idx)} days qualify as downtrend")

    max_hold = int(max(float(x) for x in a.times.split(",")) * BARS_PER_DAY)
    entries = idx[keep]
    # stop the walk before the array ends
    entries = entries[entries + max_hold + 2 < len(t)]
    entry_px = c[entries]
    risk_dkk = entry_px * a.qty * FX * 0.01        # per 1% of stop distance

    print(f"\n{'stop':>5} {'days':>5} {'n':>5} {'avgR':>7} {'win%':>6} {'avg net':>8} "
          f"{'median':>7} {'worst':>7} {'sum net':>9}")
    print("-" * 70)
    rows = []
    for stop_pct in (float(x) for x in a.stops.split(",")):
        stop_level = entry_px * (1 + stop_pct / 100)
        risk = risk_dkk * stop_pct                  # DKK at risk if the stop is hit
        # for each entry, when does the minute high first cross the stop
        hit_at = np.full(len(entries), -1, dtype=np.int64)
        for k, e in enumerate(entries):
            hi = h[e + 1:e + max_hold + 1]
            cross = np.flatnonzero(hi >= stop_level[k])
            hit_at[k] = int(cross[0]) + 1 if len(cross) else -1
        for days_hold in (float(x) for x in a.times.split(",")):
            n = int(days_hold * BARS_PER_DAY)
            stop_first = np.where((hit_at > 0) & (hit_at <= n), hit_at, -1)
            took_stop = stop_first > 0
            exit_px = np.where(took_stop, stop_level, c[entries + n])
            gross = (entry_px - exit_px) * a.qty * FX
            fees = entry_px * a.qty * FX * FEE_BPS / 10000 * 2
            net = gross - fees
            r = net / risk
            rows.append((stop_pct, days_hold, len(net), r.mean(), 100 * (net > 0).mean(),
                         net.mean(), float(np.median(net)), net.min(), net.sum()))
            print(f"{stop_pct:>5g} {days_hold:>5g} {len(net):>5} {r.mean():>+7.2f} "
                  f"{100 * (net > 0).mean():>5.0f}% {net.mean():>+8.1f} {np.median(net):>+7.1f} "
                  f"{net.min():>+7.1f} {net.sum():>+9.0f}")

    best = max(rows, key=lambda x: x[3])
    print(f"\nbest by avgR: stop {best[0]:g}%, time stop {best[1]:g} days, avgR {best[3]:+.2f}, "
          f"win {best[4]:.0f}%")
    print("(R is net profit divided by the DKK at risk at that stop distance, so rows are comparable)")


if __name__ == "__main__":
    main()
