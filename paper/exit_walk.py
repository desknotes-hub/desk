#!/usr/bin/env python3
"""Does a wide-or-absent trend exit survive unseen data, or was that in-sample flattery?

`exit_test.py` said removing the ten-day-low exit is worth about half a risk unit per trade. That was
measured on the whole sample, which is the same mistake the entry walk-forward was built to avoid. So:
fit the exit length on everything up to a year, then trade that year with it, and compare against the
10-day rule we actually run.

Grid is the exit length only: 0 (none), 5, 10, 15, 20, 30. Everything else is fixed, so the answer is
about one decision.

  ~/.venv-chart/bin/python exit_walk.py
"""
import sys
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines
from breakout_test import UNIVERSE, FEE_BPS

ENTRY_N, STOP, CAP = 20, 10.0, 60
GRID = [0, 5, 10, 15, 20, 30]
MIN_TRAIN = 60


def ms(ym):
    y, m = (int(x) for x in ym.split("-"))
    return int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp() * 1000)


def run(kl, exit_n, start, end):
    """Trades whose ENTRY falls in [start, end), with the given trend exit length."""
    out, i = [], ENTRY_N + 1
    n = len(kl)
    while i < n - 2:
        if kl[i][0] < start:
            i += 1
            continue
        if kl[i][0] >= end:
            break
        if float(kl[i][4]) > max(float(x[2]) for x in kl[i - ENTRY_N:i]):
            ei = i + 1
            o = float(kl[ei][1])
            stop = o * (1 - STOP / 100)
            exit_px, exit_i = None, None
            for j in range(ei, min(ei + CAP, n)):
                if float(kl[j][3]) <= stop:
                    exit_px, exit_i = stop, j
                    break
                if exit_n and j - ei >= exit_n and \
                        float(kl[j][4]) < min(float(x[3]) for x in kl[j - exit_n:j]):
                    exit_px, exit_i = float(kl[j][4]), j
                    break
            if exit_px is None:
                j = min(ei + CAP, n - 1)
                exit_px, exit_i = float(kl[j][4]), j
            net = (exit_px / o - 1) - FEE_BPS / 10000 * 2
            out.append(net / (STOP / 100))
            i = exit_i + 1
        else:
            i += 1
    return out


def pooled(data, exit_n, start, end):
    R = []
    for kl in data.values():
        R += run(kl, exit_n, start, end)
    return np.array(R)


def main():
    start_all, end_all = ms("2021-01"), ms("2027-01")
    data = {sym: klines(sym, start_all, end_all) for sym in UNIVERSE}
    print(f"loaded {len(data)} coins, {sum(len(v) for v in data.values()):,} bars\n")
    print(f"{'slice':<7} {'fitted exit':>12} {'train avgR':>11} {'test avgR':>10} "
          f"{'10-day test':>12} {'n test':>7} {'verdict'}")
    for year in (2024, 2025, 2026):
        train_end, test_start, test_end = ms(f"{year}-01"), ms(f"{year}-01"), ms(f"{year + 1}-01")
        best, best_r = None, -9e9
        for exit_n in GRID:
            R = pooled(data, exit_n, start_all, train_end)
            if len(R) < MIN_TRAIN:
                continue
            if R.mean() > best_r:
                best, best_r = exit_n, float(R.mean())
        if best is None:
            print(f"{year:<7} no grid point had {MIN_TRAIN} training trades")
            continue
        fit = pooled(data, best, test_start, test_end)
        live = pooled(data, 10, test_start, test_end)
        label = "none" if best == 0 else f"{best}-day"
        better = "fitted wins" if fit.mean() > live.mean() else "10-day wins"
        print(f"{year:<7} {label:>12} {best_r:>+11.3f} {fit.mean():>+10.3f} {live.mean():>+12.3f} "
              f"{len(fit):>7} {better}")
    print("\nIf the fitted exit does not beat the 10-day on every unseen slice, the in-sample result")
    print("in 2026-12-12-trend-exit-test.md was flattery and the live rule stays as it is.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
