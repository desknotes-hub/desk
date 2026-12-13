#!/usr/bin/env python3
"""The long side of the rule, tested the way we would actually trade it.

The six-coin screen above entered long at an arbitrary open every day, which measures the drift of
the asset, not our rule. This uses the actual long trigger from the backtest: level = lowest low of
the last N days, signal when the day's low reaches the level but the close climbs back above it,
entry at the next open, 6.5% stop, 10-day time stop. Then it splits by funding, because that is the
one filter that has replicated so far.

  ~/.venv-chart/bin/python long_rule_test.py --from 2021-01 --until 2026-12
  ~/.venv-chart/bin/python long_rule_test.py --lookback 10 --stop 6.5
"""
import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import COINS, klines, funding

FEE_BPS = 19


def entries(kl, lookback=10):
    """Failed-breakdown long signals: (index of entry day, level that was tested)."""
    out = []
    for i in range(lookback + 1, len(kl) - 12):
        prior = [float(x[3]) for x in kl[i - lookback:i]]
        level = min(prior)
        lo, cl = float(kl[i][3]), float(kl[i][4])
        if lo <= level and cl > level:
            out.append(i + 1)          # trade the next day's open
    return out


def simulate(kl, i, stop_pct=6.5, days=10):
    o = float(kl[i][1])
    stop = o * (1 - stop_pct / 100)
    for j in range(i, min(i + days, len(kl))):
        if float(kl[j][3]) <= stop:
            return stop, True
    j = min(i + days, len(kl) - 1)
    return float(kl[j][4]), False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from", dest="start", default="2021-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--lookback", type=int, default=10)
    p.add_argument("--stop", type=float, default=6.5)
    p.add_argument("--days", type=int, default=10)
    a = p.parse_args()
    s_ms = int(datetime.fromisoformat(a.start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    e_ms = int(datetime.fromisoformat(a.until + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)

    print(f"failed-breakdown long, lookback {a.lookback}d, stop {a.stop:g}%, time stop {a.days}d, "
          f"fees {FEE_BPS} bps, results in R\n")
    print(f"{'coin':<10} {'signals':>7} {'win%':>5} {'all R':>7} | {'fund>0':>8} {'n':>5} | "
          f"{'fund<=0':>8} {'n':>5}")
    tot = []
    for sym in COINS:
        try:
            kl = klines(sym, s_ms, e_ms)
            fd = funding(sym, s_ms, e_ms)
        except Exception as e:
            print(f"{sym:<10} fetch failed: {e}")
            continue
        idx = entries(kl, a.lookback)
        rows = []
        for i in idx:
            if i >= len(kl) - 1:
                continue
            d = kl[i][0] // 86400000
            fp = fd.get(d - 1)
            o = float(kl[i][1])
            px, hit = simulate(kl, i, a.stop, a.days)
            gross = (px - o) / o
            net = gross - FEE_BPS / 10000 * 2
            net_r = net / (a.stop / 100)
            rows.append((fp * 100 if fp is not None else np.nan, net_r, px > o))
        if not rows:
            print(f"{sym:<10} no signals")
            continue
        R = np.array([r[1] for r in rows])
        F = np.array([r[0] for r in rows])
        wins = 100 * np.mean(R > 0)
        pos = F > 0
        neg = F <= 0
        print(f"{sym:<10} {len(rows):>7} {wins:>4.0f}% {R.mean():>+7.3f} | "
              f"{R[pos].mean():>+8.3f} {pos.sum():>5} | {R[neg].mean():>+8.3f} {neg.sum():>5}")
        tot += list(R)
    if tot:
        print(f"\npooled over all coins: {len(tot)} signals, avgR {np.mean(tot):+.3f}, "
              f"win {100 * np.mean(np.array(tot) > 0):.0f}%")
        print("(compare with the daily short sweep's +0.03 to +0.06R)")


if __name__ == "__main__":
    main()
