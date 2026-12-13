#!/usr/bin/env python3
"""Regime split: is there a time to be short, or was the short side just bad?

Averaging five years says long works and short does not, but the honest question is conditional, not
absolute: when the whole market is below its 200-day average, does the short rule pay? This tags every
Donchian trade with the regime at entry, both its own coin's trend and the market's, and reports each
cell. Same 15 coins, same rule, same costs, 2021-2026, daily bars.

  ~/.venv-chart/bin/python regime_test.py --side both
"""
import argparse
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines
from breakout_test import UNIVERSE, FEE_BPS

MARKET = "BTCUSDT"


def trades(kl, side, entry_n=20, exit_n=10, stop_pct=10.0, max_days=60):
    """Donchian trades with the entry index kept, so each can be tagged with its regime."""
    out = []
    i = entry_n + 1
    while i < len(kl) - 2:
        prior_hi = max(float(x[2]) for x in kl[i - entry_n:i])
        prior_lo = min(float(x[3]) for x in kl[i - entry_n:i])
        cl = float(kl[i][4])
        if not ((cl > prior_hi) if side == "long" else (cl < prior_lo)):
            i += 1
            continue
        entry_i = i + 1
        o = float(kl[entry_i][1])
        stop = o * (1 - stop_pct / 100) if side == "long" else o * (1 + stop_pct / 100)
        exit_px, exit_i = None, None
        for j in range(entry_i, min(entry_i + max_days, len(kl))):
            if (float(kl[j][3]) <= stop) if side == "long" else (float(kl[j][2]) >= stop):
                exit_px, exit_i = stop, j
                break
            if j - entry_i >= exit_n:
                if side == "long":
                    if float(kl[j][4]) < min(float(x[3]) for x in kl[j - exit_n:j]):
                        exit_px, exit_i = float(kl[j][4]), j
                        break
                else:
                    if float(kl[j][4]) > max(float(x[2]) for x in kl[j - exit_n:j]):
                        exit_px, exit_i = float(kl[j][4]), j
                        break
        if exit_px is None:
            j = min(entry_i + max_days, len(kl) - 1)
            exit_px, exit_i = float(kl[j][4]), j
        gross = (exit_px / o - 1) if side == "long" else (1 - exit_px / o)
        out.append(((gross - FEE_BPS / 10000 * 2) / (stop_pct / 100), entry_i, exit_i))
        i = exit_i + 1
    return out


def sma_below(kl, period=200):
    """day -> True when that day's close is below its own rolling mean."""
    out = {}
    closes = [float(x[4]) for x in kl]
    for i in range(len(kl)):
        d = kl[i][0] // 86400000
        if i < period:
            out[d] = None
            continue
        out[d] = closes[i] < float(np.mean(closes[i - period + 1:i + 1]))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from", dest="start", default="2021-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--side", default="both", choices=["long", "short", "both"])
    p.add_argument("--stop", type=float, default=10.0)
    a = p.parse_args()
    s_ms = int(datetime.fromisoformat(a.start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    e_ms = int(datetime.fromisoformat(a.until + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)

    kl_mkt = klines(MARKET, s_ms, e_ms)
    mkt_below = sma_below(kl_mkt, 200)

    sides = ["long", "short"] if a.side == "both" else [a.side]
    for side in sides:
        cells = {}
        for sym in UNIVERSE:
            try:
                kl = klines(sym, s_ms, e_ms)
            except Exception:
                continue
            own_below = sma_below(kl, 200)
            for R, entry_i, exit_i in trades(kl, side, stop_pct=a.stop):
                d = kl[entry_i][0] // 86400000
                own = own_below.get(d)
                mkt = mkt_below.get(kl_mkt[entry_i][0] // 86400000) if entry_i < len(kl_mkt) else None
                if own is None or mkt is None:
                    continue
                cells.setdefault((own, mkt), []).append(R)
        print(f"=== Donchian {side}, {a.stop:g}% stop, split by regime at entry ===")
        print(f"{'coin below 200dma':<18} {'market below 200dma':<20} {'n':>5} {'avgR':>7} {'win%':>6} "
              f"{'sumR':>7}")
        for own in (True, False):
            for mkt in (True, False):
                v = cells.get((own, mkt), [])
                if not v:
                    continue
                R = np.array(v)
                print(f"{str(own):<18} {str(mkt):<20} {len(R):>5} {R.mean():>+7.3f} "
                      f"{100 * np.mean(R > 0):>5.0f}% {R.sum():>+7.1f}")
        allr = np.array([x for v in cells.values() for x in v])
        if len(allr):
            print(f"{'pooled':<39} {len(allr):>5} {allr.mean():>+7.3f} "
                  f"{100 * np.mean(allr > 0):>5.0f}% {allr.sum():>+7.1f}")
        print()


if __name__ == "__main__":
    main()
