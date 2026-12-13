#!/usr/bin/env python3
"""What a stop actually costs: the overshoot past the stop level, measured on minute bars.

The paper desk fills every stop at exactly the stop price. That is the most optimistic assumption in
the whole book, and it sits on the trades that matter most, because 59% of breakout trades end in a
stop. A stop is the one order that must be filled immediately in the direction the market is already
running, so it is the worst order type to fill.

So measure it. Build daily bars from our own minute data, run the live rule (20-day entry, 10-day
exit, 10% stop, 60-day cap), and for every stop exit look at the minute that first traded through the
stop:

  touched  the minute opened above the stop and traded through it  -> fill at the stop is plausible
  gapped   the minute opened below the stop                        -> fill at that open, worse

The overshoot is (stop - fill) / stop in bps. This is a floor on the real cost, not a ceiling: a
1-minute bar can hide a slice through several levels, and a real stop order in a cascade can fill
worse than the first crossing minute's open. It is still the honest order of magnitude, which is what
we do not have yet.

  ~/.venv-chart/bin/python stop_slip.py
"""
import csv
import glob
import gzip
import os
from datetime import datetime, timezone

import numpy as np

LOCAL = os.path.expanduser("~/scratch/intraday")
SYMS = ("BTCUSDT", "SOLUSDT", "NEARUSDT")
FEE_BPS = 19
STOP_PCT = 10.0
ENTRY_N, EXIT_N, CAP = 20, 10, 60


def minute_series(sym):
    """(t_ms, o, h, l, c) arrays over every cached month, plus the day each bar belongs to."""
    ts, o, h, l, c = [], [], [], [], []
    for f in sorted(glob.glob(os.path.join(LOCAL, sym, "*.csv.gz"))):
        with gzip.open(f, "rt") as fh:
            for row in csv.DictReader(fh):
                ts.append(int(row["t"]))
                o.append(float(row["o"]))
                h.append(float(row["h"]))
                l.append(float(row["l"]))
                c.append(float(row["c"]))
    return np.array(ts), np.array(o), np.array(h), np.array(l), np.array(c)


def daily_from_minute(ts, o, h, l, c):
    """Daily bars as (day_index, o, h, l, c), where day_index counts UTC days from the first bar."""
    day = (ts - ts[0]) // 86400000
    out = []
    start = 0
    n = len(day)
    while start < n:
        end = start
        while end + 1 < n and day[end + 1] == day[start]:
            end += 1
        out.append([int(day[start]), float(o[start]), float(h[start:end + 1].max()),
                    float(l[start:end + 1].min()), float(c[end])])
        start = end + 1
    return out


def picks(dkl):
    """Breakout trades on daily bars: (entry_day_i, stop, exit_day_i, why)."""
    out = []
    i = ENTRY_N + 1
    while i < len(dkl) - 2:
        prior_hi = max(b[2] for b in dkl[i - ENTRY_N:i])
        if dkl[i][4] > prior_hi:
            ei = i + 1
            o = dkl[ei][1]
            stop = o * (1 - STOP_PCT / 100)
            exit_i, why = None, ""
            for j in range(ei, min(ei + CAP, len(dkl))):
                if dkl[j][3] <= stop:
                    exit_i, why = j, "stop"
                    break
                if j - ei >= EXIT_N and dkl[j][4] < min(b[3] for b in dkl[j - EXIT_N:j]):
                    exit_i, why = j, "breakdown"
                    break
            if exit_i is None:
                exit_i, why = min(ei + CAP, len(dkl) - 1), "time"
            out.append((ei, stop, exit_i, why))
            i = exit_i + 1
        else:
            i += 1
    return out


def main():
    print(f"{'coin':<10} {'stops':>6} {'touched':>8} {'gapped':>7} {'median bps':>11} "
          f"{'mean bps':>9} {'p90 bps':>8}")
    for sym in SYMS:
        ts, o, h, l, c = minute_series(sym)
        dkl = daily_from_minute(ts, o, h, l, c)
        day_of = (ts - ts[0]) // 86400000
        overs = []
        touched = gapped = 0
        for ei, stop, xi, why in picks(dkl):
            if why != "stop":
                continue
            mask = day_of == dkl[xi][0]
            idx = np.flatnonzero(mask)
            cross = idx[l[idx] <= stop]
            if len(cross) == 0:
                continue
            k = int(cross[0])
            fill = min(stop, float(o[k]))
            if float(o[k]) < stop:
                gapped += 1
            else:
                touched += 1
            overs.append((stop - fill) / stop * 1e4)
        a = np.array(overs)
        if len(a) == 0:
            print(f"{sym:<10} no stop exits found")
            continue
        print(f"{sym:<10} {len(a):>6} {touched:>8} {gapped:>7} {np.median(a):>11.1f} "
              f"{a.mean():>9.1f} {np.percentile(a, 90):>8.1f}")
    print("\nbps of the stop distance? No: bps of price, so compare it with the fee assumption")
    print("(9 bps a side, 18 bps round trip) and with the out-of-sample edge (~150 bps of notional")
    print("per trade at a 10% stop, +1.5%).")


if __name__ == "__main__":
    main()
