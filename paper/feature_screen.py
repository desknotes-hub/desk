#!/usr/bin/env python3
"""A screen, not a search: six features measured on the signal bar, one pass, reported honestly.

The point is to have a pile of things worth testing rather than one hypothesis polished until it shines.
Each feature is computed from bars that existed before the fill, split at its own median, and reported
three ways: mean R either side, the year-by-year sign, and how concentrated the winning side is. A feature
that only works in one year, or whose gain is one trade, is labelled as such.

This is a screen and nothing else. Every number here is in-sample over 2022-2026 on 47 coins, the same
window the reconstruction uses, and none of it is evidence that a rule works forward.

  ./feature_screen.py            write reports/feature_screen.json
  ./feature_screen.py --print    table only
"""
import json
import os
import statistics as st
import sys
from datetime import date, datetime, timezone

from breakout_test import UNIVERSE
from expand_universe import UNSEEN
from multi_asset_test import klines
from reconstruct import PARAMS, day, ms
from walk_forward import run

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "reports", "feature_screen.json")
START = "2022-01-01"


def bar_index(kl, when_ms):
    return next((i for i, b in enumerate(kl) if b[0] >= when_ms), None)


def features(kl, i):
    """Everything measurable at the signal bar (i-1), using nothing after it."""
    if i is None or i < 110:
        return None
    sig = kl[i - 1]
    o, h, l, c, v = (float(sig[1]), float(sig[2]), float(sig[3]), float(sig[4]),
                     float(sig[5]) if len(sig) > 5 else 0.0)
    if c <= 0:
        return None
    prev = kl[i - 2]
    prev_c = float(prev[4])
    rng = (h - l) / c * 100

    def mean_range(a, b):
        vals = [(float(x[2]) - float(x[3])) / float(x[4]) * 100 for x in kl[a:b]]
        return sum(vals) / len(vals) if vals else None

    r20, r100 = mean_range(i - 21, i - 1), mean_range(i - 101, i - 1)
    vols = [float(x[5]) for x in kl[i - 21:i - 1] if len(x) > 5]
    vmean = sum(vols) / len(vols) if vols else 0.0
    closes = [float(x[4]) for x in kl[max(0, i - 201):i]]
    sma200 = sum(closes) / len(closes)
    return {
        "expansion": round(rng / r20, 3) if r20 else None,       # tonight's study, for reference
        "volume": round(v / vmean, 3) if vmean else None,        # signal bar against its own average
        "squeeze": round(r20 / r100, 3) if (r20 and r100) else None,   # was the range compressed first
        "above200": round((c / sma200 - 1) * 100, 2) if sma200 else None,  # trend alignment in percent
        "runup5": round((c / float(kl[i - 6][4]) - 1) * 100, 2) if i >= 6 else None,
        "gap": round((o / prev_c - 1) * 100, 3) if prev_c else None,
    }


def halves(rows, key):
    """Split at the median of one feature and report both sides, plus the year-by-year sign."""
    got = [r for r in rows if r.get(key) is not None]
    if len(got) < 100:
        return None
    vals = sorted(r[key] for r in got)
    cut = st.median(vals)
    low = [r for r in got if r[key] <= cut]
    high = [r for r in got if r[key] > cut]

    def s(rs):
        v = [r["R"] for r in rs]
        return {"n": len(v), "mean": round(sum(v) / len(v), 3), "median": round(st.median(v), 3),
                "win_pct": round(100 * sum(1 for x in v if x > 0) / len(v), 1),
                "total": round(sum(v), 1)}

    years, wins = {}, 0
    for y in sorted({r["entry"][:4] for r in got}):
        a = [r["R"] for r in low if r["entry"][:4] == y]
        b = [r["R"] for r in high if r["entry"][:4] == y]
        if not a or not b:
            continue
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        years[y] = {"low": round(ma, 3), "high": round(mb, 3), "high_wins": mb > ma}
        wins += 1 if mb > ma else 0
    top8 = sorted((r["R"] for r in got), reverse=True)[:8]
    return {"cut": round(cut, 3), "low": s(low), "high": s(high), "years_high_wins": wins,
            "years": len(years), "by_year": years,
            "high_share_of_total": round(100 * sum(top8) / sum(r["R"] for r in got), 1)
            if sum(r["R"] for r in got) else None}


def main():
    syms = list(dict.fromkeys(UNIVERSE + UNSEEN))
    start, end = ms(START), ms(date.today().isoformat())
    buf = start - 260 * 86400000
    rows = []
    for sym in syms:
        try:
            kl = klines(sym, buf, end)
        except Exception:
            continue
        if len(kl) < 300:
            continue
        for R, e, days, why in run(kl, start_ms=start, end_ms=end, side="long", **PARAMS):
            f = features(kl, bar_index(kl, e))
            if not f:
                continue
            rows.append({"sym": sym, "entry": day(e), "R": round(float(R), 3), **f})
    keys = ["expansion", "volume", "squeeze", "above200", "runup5", "gap"]
    out = {"generated": str(datetime.now(timezone.utc))[:19], "window": [START, date.today().isoformat()],
           "coins": len(syms), "trades": len(rows), "features": {}, "rows": rows}
    print(f"{len(rows)} trades, {len(syms)} coins\n")
    print(f"{'feature':<10}{'cut':>8}{'low mean':>10}{'high mean':>11}{'low n':>7}{'high n':>7}"
          f"{'years high wins':>18}")
    for k in keys:
        res = halves(rows, k)
        if not res:
            continue
        out["features"][k] = res
        print(f"{k:<10}{res['cut']:>8.3f}{res['low']['mean']:>10.3f}{res['high']['mean']:>11.3f}"
              f"{res['low']['n']:>7}{res['high']['n']:>7}{res['years_high_wins']:>13}/{res['years']}")
    if "--print" not in sys.argv:
        json.dump(out, open(OUT, "w"), indent=1)
        print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
