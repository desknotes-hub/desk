#!/usr/bin/env python3
"""The test that decides whether the breakout long is real: anchored walk-forward.

Everything so far was fitted once on the whole sample, then reported on the whole sample. The
Donchian breakout long (+0.571R, 450 trades, 28% wins) is the first rule that looked like an edge,
and it has never seen a single day it was not allowed to look at. So: fit the parameters on a
training stretch, then trade the next stretch with those parameters and never touch them.

Schedule (anchored, expanding training window, one slice tested at a time):

  fit 2021-01..2023-12  -> test 2024
  fit 2021-01..2024-12  -> test 2025
  fit 2021-01..2025-12  -> test 2026 (to the latest bar)

The choice made from training is the best point of a small grid by pooled average R, and it needs
at least MIN_TRAIN_TRADES trades before it is allowed to win, otherwise the best cell is a coin
flip with three trades in it.

Two numbers matter in each slice:

  fitted    what the parameters chosen on training actually earned on the unseen slice
  default   the 20/10/10/60 rule as originally specified, also on the unseen slice

The second is the honest control. If picking parameters on training does not beat the boring
default, the fitting is noise. And if both are worse than +0.2R on unseen data, the paper desk is
trading a story.

Caveats stated up front, because they decide how much this is worth:
  - coins that listed late (ARB 2023, SUI 2023, TON 2024, ENA 2024) simply do not appear in the
    early slices, so the universe changes between slices and results are not strictly comparable
  - one position at a time per coin, but coins are pooled as if independent; they are not, they
    correlate hard, so the effective sample is much smaller than the trade count
  - fees are 19 bps a side throughout; slippage on the entry open is not modelled
  - the first slice (2024) is the only one where the training window is the original full-sample
    window, so later slices benefit from more training data as well as from anything real

  ~/.venv-chart/bin/python walk_forward.py
  ~/.venv-chart/bin/python walk_forward.py --slices 2024,2025 --min-trades 25
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines
from breakout_test import UNIVERSE, FEE_BPS

GRID_ENTRY = [10, 20, 30, 55]
GRID_EXIT = [5, 10, 20]
GRID_STOP = [5.0, 10.0, 15.0]
GRID_DAYS = [20, 60]
DEFAULT = dict(entry_n=20, exit_n=10, stop_pct=10.0, max_days=60)
MIN_TRAIN_TRADES = 40
BUFFER = 60          # bars of history kept before a window so the 55-day lookback is valid


def ms(ym):
    y, m = (int(x) for x in ym.split("-"))
    return int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp() * 1000)


def run(kl, entry_n, exit_n, stop_pct, max_days, start_ms, end_ms, side="long"):
    """Breakout trades whose ENTRY falls inside [start_ms, end_ms).

    Same mechanics as breakout_test.breakout: enter at next open after the close clears the prior
    N-day extreme, stop at stop_pct from the open, exit on the opposite N-day extreme once held
    exit_n days, or after max_days. R is net of two round trips of fees, divided by the stop
    distance. Returns (R, entry_ms, days, why) per trade.
    """
    out = []
    i = entry_n + 1
    n = len(kl)
    while i < n - 2:
        if kl[i][0] < start_ms:
            i += 1
            continue
        if kl[i][0] >= end_ms:
            break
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
        for j in range(entry_i, min(entry_i + max_days, n)):
            lo, hi = float(kl[j][3]), float(kl[j][2])
            if (lo <= stop) if side == "long" else (hi >= stop):
                exit_px, exit_i, why = stop, j, "stop"
                break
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
            j = min(entry_i + max_days, n - 1)
            exit_px, exit_i, why = float(kl[j][4]), j, "time"
        gross = (exit_px / o - 1) if side == "long" else (1 - exit_px / o)
        R = (gross - FEE_BPS / 10000 * 2) / (stop_pct / 100)
        out.append((R, kl[entry_i][0], exit_i - entry_i, why))
        i = exit_i + 1
    return out


def pooled(data, params, start, end, side="long"):
    Rs, days, whys = [], [], {}
    for sym, kl in data.items():
        # keep a buffer of history so the lookback is valid at the window edge
        lo = max(0, next((k for k, b in enumerate(kl) if b[0] >= start), len(kl)) - BUFFER)
        sub = kl[lo:]
        for R, ent, d, why in run(sub, start_ms=start, end_ms=end, side=side,
                                  **{k: v for k, v in params.items()}):
            Rs.append(R)
            days.append(d)
            whys[why] = whys.get(why, 0) + 1
    return np.array(Rs), np.array(days) if days else np.array([]), whys


def load(start_ms, end_ms):
    data = {}
    for sym in UNIVERSE:
        try:
            data[sym] = klines(sym, start_ms - BUFFER * 86400000, end_ms)
        except Exception as e:
            print(f"  {sym}: fetch failed ({e})", file=sys.stderr)
    return data


def fmt(R, days, whys):
    if len(R) == 0:
        return "no trades"
    return (f"n={len(R):>3}  win {100 * float(np.mean(R > 0)):>3.0f}%  "
            f"avgR {R.mean():>+6.3f}  sumR {R.sum():>+7.1f}  avg days {days.mean():>4.1f}  "
            f"exits " + " ".join(f"{k}:{v}" for k, v in sorted(whys.items())))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--slices", default="2024,2025,2026",
                   help="test years, comma separated")
    p.add_argument("--min-trades", type=int, default=MIN_TRAIN_TRADES)
    p.add_argument("--side", default="long", choices=["long", "short"])
    p.add_argument("--select", default="r", choices=["r", "pct"],
                   help="what the training window is allowed to choose on: average R, or average "
                        "net percent per trade. R divides by the stop distance, so a 5%% stop "
                        "inflates R relative to a 15%% stop; pct does not.")
    a = p.parse_args()

    years = [int(y) for y in a.slices.split(",")]
    full_start = ms("2021-01")
    data = load(full_start, ms(f"{max(years) + 1}-01"))
    print(f"loaded {len(data)} coins, {sum(len(v) for v in data.values()):,} daily bars")

    results = []
    for ty in years:
        train_end = ms(f"{ty}-01")
        test_start, test_end = ms(f"{ty}-01"), ms(f"{ty + 1}-01")
        print(f"\n=== test slice {ty} ===")
        print(f"training window 2021-01..{ty - 1}-12")

        best, best_R = None, -9e9
        for entry_n in GRID_ENTRY:
            for exit_n in GRID_EXIT:
                for stop_pct in GRID_STOP:
                    for max_days in GRID_DAYS:
                        params = dict(entry_n=entry_n, exit_n=exit_n,
                                      stop_pct=stop_pct, max_days=max_days)
                        R, _, _ = pooled(data, params, full_start, train_end, a.side)
                        if len(R) < a.min_trades:
                            continue
                        score = (float(R.mean()) * stop_pct / 100) if a.select == "pct" \
                            else float(R.mean())
                        if score > best_R:
                            best, best_R = params, score
        if best is None:
            print("  no grid point had enough training trades, skipped")
            continue
        unit = "train avgR" if a.select == "r" else "train avg net %/trade"
        print(f"  fitted on training: {best}  {unit} {best_R:+.3f}")

        Rf, df, wf = pooled(data, best, test_start, test_end, a.side)
        Rd, dd, wd = pooled(data, DEFAULT, test_start, test_end, a.side)
        print(f"  fitted    {fmt(Rf, df, wf)}  net {Rf.sum() * best['stop_pct']:>+7.1f}% summed")
        print(f"  default   {fmt(Rd, dd, wd)}  net {Rd.sum() * DEFAULT['stop_pct']:>+7.1f}% summed")
        results.append((ty, best, best_R, Rf.mean() if len(Rf) else float("nan"),
                        Rd.mean() if len(Rd) else float("nan"), len(Rf), len(Rd), Rf, Rd))

        # per-coin on the fitted params, because a pooled number can be one coin
        print(f"  {'coin':<10} {'n':>3} {'win%':>5} {'avgR':>7}")
        for sym, kl in sorted(data.items()):
            lo = max(0, next((k for k, b in enumerate(kl) if b[0] >= test_start), len(kl)) - BUFFER)
            rs = [x[0] for x in run(kl[lo:], start_ms=test_start, end_ms=test_end, **best)]
            if not rs:
                continue
            print(f"  {sym:<10} {len(rs):>3} {100 * np.mean(np.array(rs) > 0):>4.0f}% "
                  f"{np.mean(rs):>+7.3f}")

    print("\n=== verdict ===")
    print(f"{'slice':<7} {'fitted avgR':>12} {'default avgR':>13} {'n fitted':>9} {'n default':>10}")
    ok = True
    allf, alld = [], []
    for ty, best, trainR, fitR, defR, nf, nd, Rf, Rd in results:
        print(f"{ty:<7} {fitR:>+12.3f} {defR:>+13.3f} {nf:>9} {nd:>10}")
        if not (fitR >= 0.2):
            ok = False
        allf += list(Rf)
        alld += list(Rd)
    print()
    if allf:
        Af, Ad = np.array(allf), np.array(alld)
        print(f"pooled out of sample: fitted n={len(Af)} avgR {Af.mean():+.3f} "
              f"win {100 * float(np.mean(Af > 0)):.0f}%  |  default n={len(Ad)} "
              f"avgR {Ad.mean():+.3f} win {100 * float(np.mean(Ad > 0)):.0f}%")
        print(f"the test slice counts are small ({len(Af)} fitted trades over three years), and the "
              f"coins\ncorrelate, so read the pooled number as a range, not a measurement.")
        print()
    if ok:
        print("PASS: the fitted rule clears +0.2R on every unseen slice.")
    else:
        print("FAIL: at least one unseen slice is below +0.2R. Until that changes, the breakout")
        print("long is a fitted story, and the paper desk should treat it as one: minimum size,")
        print("and no increase in risk budget from these numbers.")

    # This verdict is the number the live risk setting rests on, and it was previously written into
    # prose by hand, which is how the recorded 2024/2026 figures ended up not matching a re-run. So
    # every run writes the result down with the arguments that produced it. research_check.py compares
    # this file against the baseline, and the args are here so a run with different flags cannot pass
    # itself off as the pinned one.
    out = {
        "recorded": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "args": {"slices": a.slices, "side": a.side, "select": a.select,
                 "min_trades": a.min_trades},
        "slices": {str(row[0]): {"fitted": round(float(row[3]), 3),
                                 "default": round(float(row[4]), 3),
                                 "n_fitted": int(row[5]), "n_default": int(row[6])}
                   for row in results},
        "verdict": "PASS" if ok else "FAIL",
    }
    if allf:
        out["pooled"] = {"fitted": round(float(Af.mean()), 3),
                         "default": round(float(Ad.mean()), 3),
                         "n_fitted": int(len(Af)), "n_default": int(len(Ad))}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports", "walk_forward.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
