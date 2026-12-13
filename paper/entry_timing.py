#!/usr/bin/env python3
"""Does it matter that the live rule enters at the signal close and the tested rule at the next open?

`rules.py` writes a trade at the last close, because a daily scan cannot go back in time and fill at
the next open. The backtest fills at the next open, which is the honest fill if you act when the daily
bar closes. Those are two different trades, and the gap between them is a silent bias in every number
we have published, so measure it rather than assume it is small.

  ~/.venv-chart/bin/python entry_timing.py
"""
import argparse
import sys
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines
from breakout_test import UNIVERSE, FEE_BPS

ENTRY_N, EXIT_N, CAP, STOP = 20, 10, 60, 10.0


def trades(kl, entry_at, min_ts=0):
    out, i = [], ENTRY_N + 1
    while i < len(kl) - 2:
        prior_hi = max(float(x[2]) for x in kl[i - ENTRY_N:i])
        if float(kl[i][4]) > prior_hi:
            ei = i if entry_at == "close" else i + 1
            o = float(kl[ei][4]) if entry_at == "close" else float(kl[ei][1])
            stop = o * (1 - STOP / 100)
            exit_px, exit_i, why = None, None, ""
            # the entry bar itself counts for a next-open fill, but not for a close fill, where the
            # stop cannot have been touched before the trade existed
            first = ei if entry_at == "open" else ei + 1
            for j in range(first, min(ei + CAP, len(kl))):
                if float(kl[j][3]) <= stop:
                    exit_px, exit_i, why = stop, j, "stop"
                    break
                if j - ei >= EXIT_N and float(kl[j][4]) < min(float(x[3]) for x in kl[j - EXIT_N:j]):
                    exit_px, exit_i, why = float(kl[j][4]), j, "breakdown"
                    break
            if exit_px is None:
                j = min(ei + CAP, len(kl) - 1)
                exit_px, exit_i, why = float(kl[j][4]), j, "time"
            net = (exit_px / o - 1) - FEE_BPS / 10000 * 2
            if kl[ei][0] >= min_ts:      # the buffer before the window exists for indicators only
                out.append((net / (STOP / 100), net, why))
            i = max(exit_i + 1, ei + 1)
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

    print(f"{'coin':<10} {'n close':>8} {'avgR close':>11} {'n open':>7} {'avgR open':>10} "
          f"{'gap':>7} {'win gap':>9}")
    pool = {"close": [], "open": []}
    for sym in UNIVERSE:
        kl = klines(sym, s - 30 * 86400000, e)
        c = trades(kl, "close", min_ts=s)
        o = trades(kl, "open", min_ts=s)
        if len(c) < 8 or len(o) < 8:
            continue
        Rc = np.array([x[0] for x in c])
        Ro = np.array([x[0] for x in o])
        pool["close"] += list(Rc)
        pool["open"] += list(Ro)
        # how often does filling at the close look better than filling at the open?
        print(f"{sym:<10} {len(Rc):>8} {Rc.mean():>+11.3f} {len(Ro):>7} {Ro.mean():>+10.3f} "
              f"{Rc.mean() - Ro.mean():>+7.3f} "
              f"{100 * float(np.mean(Rc > 0)) - 100 * float(np.mean(Ro > 0)):>+10.0f}pp")
    Rc, Ro = np.array(pool["close"]), np.array(pool["open"])
    print(f"{'pooled':<10} {len(Rc):>8} {Rc.mean():>+11.3f} {len(Ro):>7} {Ro.mean():>+10.3f} "
          f"{Rc.mean() - Ro.mean():>+7.3f} "
          f"{100 * float(np.mean(Rc > 0)) - 100 * float(np.mean(Ro > 0)):>+8.1f}pp")
    print()
    print("Both size risk against their own entry, so the gap is not a sizing artefact.")
    print("A positive gap means the live rule's close entry flatters the backtest, which would make")
    print("the published edge optimistic rather than conservative.")


if __name__ == "__main__":
    main()
