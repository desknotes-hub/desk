#!/usr/bin/env python3
"""Does the ten-day-low exit help, or is it just the stop and the time cap doing the work?

The live rule has three exits and only two of them have ever been tested on their own. The ten-day low
exit has been sitting in the rule since the first breakout test, inherited rather than justified. It
could be doing one of three things: helping by cutting dead trends, hurting by cutting live ones short,
or nothing at all once the 10% stop and the 60-day cap are accounted for.

So: same entry, same stop, same cap, and only the trend exit changes. `exit_n=0` removes it entirely,
which is the honest control.

  ~/.venv-chart/bin/python exit_test.py
"""
import argparse
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines
from breakout_test import UNIVERSE, FEE_BPS

ENTRY_N, STOP, CAP = 20, 10.0, 60
VARIANTS = [("no trend exit", 0), ("5-day low", 5), ("10-day low (live)", 10),
            ("15-day low", 15), ("20-day low", 20), ("30-day low", 30)]


def run(kl, exit_n):
    out, i = [], ENTRY_N + 1
    n = len(kl)
    while i < n - 2:
        prior_hi = max(float(x[2]) for x in kl[i - ENTRY_N:i])
        if float(kl[i][4]) > prior_hi:
            ei = i + 1
            o = float(kl[ei][1])
            stop = o * (1 - STOP / 100)
            exit_px, exit_i, why = None, None, ""
            for j in range(ei, min(ei + CAP, n)):
                if float(kl[j][3]) <= stop:
                    exit_px, exit_i, why = stop, j, "stop"
                    break
                if exit_n and j - ei >= exit_n and \
                        float(kl[j][4]) < min(float(x[3]) for x in kl[j - exit_n:j]):
                    exit_px, exit_i, why = float(kl[j][4]), j, "trend exit"
                    break
            if exit_px is None:
                j = min(ei + CAP, n - 1)
                exit_px, exit_i, why = float(kl[j][4]), j, "time"
            net = (exit_px / o - 1) - FEE_BPS / 10000 * 2
            out.append((net / (STOP / 100), net, exit_i - ei, why))
            i = exit_i + 1
        else:
            i += 1
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from", dest="start", default="2021-01")
    p.add_argument("--until", default="2026-12")
    a = p.parse_args()
    s = int(datetime.fromisoformat(a.start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    e = int(datetime.fromisoformat(a.until + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    data = {sym: klines(sym, s, e) for sym in UNIVERSE}

    print(f"{'variant':<18} {'trades':>6} {'win%':>5} {'avgR':>7} {'medR':>7} {'sumR':>7} "
          f"{'avg days':>8} {'net%/tr':>8} {'exits'}")
    best = None
    for label, exit_n in VARIANTS:
        Rs, nets, days, whys = [], [], [], {}
        for kl in data.values():
            for R, net, d, why in run(kl, exit_n):
                Rs.append(R); nets.append(net); days.append(d)
                whys[why] = whys.get(why, 0) + 1
        R, net, d = np.array(Rs), np.array(nets), np.array(days)
        exits = " ".join(f"{k[:5]}:{v}" for k, v in sorted(whys.items()))
        print(f"{label:<18} {len(R):>6} {100 * float(np.mean(R > 0)):>4.0f}% {R.mean():>+7.3f} "
              f"{np.median(R):>+7.3f} {R.sum():>+7.1f} {d.mean():>8.1f} "
              f"{100 * net.mean():>+7.2f}%  {exits}")
        if best is None or R.mean() > best[1]:
            best = (label, R.mean())
    print(f"\nbest average R: {best[0]} at {best[1]:+.3f}")
    print("R is net of 19 bps round trip divided by the 10% stop, so the rows are on one scale.")
    print("Removing the trend exit is the control: if it does not lose anything, the exit has been")
    print("costing us trades for no reason since the first test.")


if __name__ == "__main__":
    main()
