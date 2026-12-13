#!/usr/bin/env python3
"""Two families that are not the failed-breakdown idea: Donchian breakout, and funding carry.

Everything we tested so far is a reversal pattern. This tries the opposite family (buy strength,
sell weakness) and a directionless one (collect funding), on a wider coin list, because one asset
and one family is how you fool yourself.

  ~/.venv-chart/bin/python breakout_test.py --family breakout
  ~/.venv-chart/bin/python breakout_test.py --family carry
"""
import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines, funding

FEE_BPS = 19
UNIVERSE = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "NEARUSDT", "AAVEUSDT",
            "SUIUSDT", "AVAXUSDT", "LINKUSDT", "DOGEUSDT", "APTUSDT", "ARBUSDT",
            "OPUSDT", "TONUSDT", "ENAUSDT"]


def breakout(kl, entry_n=20, exit_n=10, stop_pct=10.0, max_days=60, side="long"):
    """Donchian: enter when the close clears the prior N-day extreme, stop wide, exit on the
    opposite N-day extreme or after max_days. Returns (R, days held, win) per trade."""
    out = []
    i = entry_n + 1
    while i < len(kl) - 2:
        prior_hi = max(float(x[2]) for x in kl[i - entry_n:i])
        prior_lo = min(float(x[3]) for x in kl[i - entry_n:i])
        cl = float(kl[i][4])
        trig = (cl > prior_hi) if side == "long" else (cl < prior_lo)
        if not trig:
            i += 1
            continue
        entry_i = i + 1
        o = float(kl[entry_i][1])
        stop = o * (1 - stop_pct / 100) if side == "long" else o * (1 + stop_pct / 100)
        exit_px, exit_i, why = None, None, ""
        for j in range(entry_i, min(entry_i + max_days, len(kl))):
            lo, hi = float(kl[j][3]), float(kl[j][2])
            hit = lo <= stop if side == "long" else hi >= stop
            if hit:
                exit_px, exit_i, why = stop, j, "stop"
                break
            # opposite Donchian extreme as the trailing exit
            if j - entry_i >= exit_n:
                if side == "long":
                    if float(kl[j][4]) < min(float(x[3]) for x in kl[j - exit_n:j]):
                        exit_px, exit_i, why = float(kl[j][4]), j, "breakdown"
                        break
                else:
                    if float(kl[j][4]) > max(float(x[2]) for x in kl[j - exit_n:j]):
                        exit_px, exit_i, why = float(kl[j][4]), j, "breakout"
                        break
        if exit_px is None:
            j = min(entry_i + max_days, len(kl) - 1)
            exit_px, exit_i, why = float(kl[j][4]), j, "time"
        gross = (exit_px / o - 1) if side == "long" else (1 - exit_px / o)
        net = gross - FEE_BPS / 10000 * 2
        R = net / (stop_pct / 100)
        out.append((R, exit_i - entry_i, why))
        i = exit_i + 1                       # one position at a time, no pyramiding
    return out


def carry(fd, days=None):
    """What collecting funding would have paid, before the cost of being delta neutral."""
    vals = [fd[d] for d in sorted(fd)]
    if days:
        vals = vals[-days:]
    if not vals:
        return None
    a = np.array(vals)
    return {
        "n": len(a),
        "mean_pct_day": a.mean() * 100,
        "apr_pct": a.mean() * 365 * 100,
        "pct_positive": 100 * (a > 0).mean(),
        "pct_negative": 100 * (a < 0).mean(),
        "worst_day_pct": a.min() * 100,
        "best_day_pct": a.max() * 100,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--family", default="breakout", choices=["breakout", "carry", "both"])
    p.add_argument("--from", dest="start", default="2021-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--side", default="long", choices=["long", "short", "both"])
    p.add_argument("--stop", type=float, default=10.0)
    a = p.parse_args()
    s_ms = int(datetime.fromisoformat(a.start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    e_ms = int(datetime.fromisoformat(a.until + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)

    if a.family in ("breakout", "both"):
        sides = ["long", "short"] if a.side == "both" else [a.side]
        for side in sides:
            print(f"=== Donchian breakout, {side}, 20-day entry / 10-day exit, {a.stop:g}% stop ===")
            print(f"{'coin':<10} {'trades':>6} {'win%':>5} {'avgR':>7} {'avg days':>8} {'sumR':>7}")
            pooled = []
            for sym in UNIVERSE:
                try:
                    kl = klines(sym, s_ms, e_ms)
                except Exception as e:
                    print(f"{sym:<10} fetch failed: {e}")
                    continue
                res = breakout(kl, stop_pct=a.stop, side=side)
                if len(res) < 12:
                    continue
                R = np.array([r[0] for r in res])
                pooled += list(R)
                print(f"{sym:<10} {len(res):>6} {100 * np.mean(R > 0):>4.0f}% {R.mean():>+7.3f} "
                      f"{np.mean([r[1] for r in res]):>8.1f} {R.sum():>+7.1f}")
            if pooled:
                print(f"{'pooled':<10} {len(pooled):>6} {100 * np.mean(np.array(pooled) > 0):>4.0f}% "
                      f"{np.mean(pooled):>+7.3f}")
            print()

    if a.family in ("carry", "both"):
        print("=== Funding carry: what the crowd paid, per coin, before cost ===")
        print(f"{'coin':<10} {'days':>5} {'mean %/day':>11} {'APR %':>8} {'% days +':>9} "
              f"{'worst day %':>12}")
        for sym in ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "NEARUSDT", "AAVEUSDT",
                    "SUIUSDT", "AVAXUSDT", "LINKUSDT", "DOGEUSDT"]:
            try:
                fd = funding(sym, s_ms, e_ms)
            except Exception as e:
                print(f"{sym:<10} fetch failed: {e}")
                continue
            c = carry(fd)
            if not c:
                continue
            print(f"{sym:<10} {c['n']:>5} {c['mean_pct_day']:>+11.4f} {c['apr_pct']:>+8.1f} "
                  f"{c['pct_positive']:>8.0f}% {c['worst_day_pct']:>+12.3f}")
        print("\n(a harvest needs spot plus perp, so it costs two round trips to open and close; "
              f"{FEE_BPS} bps each side of the pair)")


if __name__ == "__main__":
    main()
