#!/usr/bin/env python3
"""Out-of-sample check of the funding entry filter, on daily bars from 2019 to 2024.

The filter was found on 2025-2026 minute data. Finding a pattern and believing it in the same
dataset is how backtests lie, so this asks the same question on years the search never touched:
short at the open, 5% stop checked against the daily high, 10-day time stop, split by the previous
day's summed Binance funding.

  ~/.venv-chart/bin/python funding_oos.py --from 2019-09 --until 2024-12
"""
import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np

from multi_asset_test import klines

DAILY = os.path.expanduser("~/scratch/daily/BTC-USD_max.json")
FUND = os.path.expanduser("~/scratch/funding/BTCUSDT.json")
QTY = 0.00075
FEE_BPS = 19
FX = 6.87


def bars(source="binance", start="2019-09", until="2024-12"):
    """Daily bars, from the provenance-checked Binance cache by default.

    The original version read a Yahoo BTC-USD dump with no recorded window, so its numbers could not
    be pinned like the rest of the research. `--source yahoo` keeps that path only to show what the
    change of source does to the result.
    """
    if source == "binance":
        s_ms = int(datetime.fromisoformat(start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
        e_ms = int(datetime.fromisoformat(until + "-28").replace(tzinfo=timezone.utc).timestamp() * 1000)
        return [(r[0] // 86400000, float(r[1]), float(r[2]), float(r[3]), float(r[4]))
                for r in klines("BTCUSDT", s_ms, e_ms)]
    if not os.path.exists(DAILY):
        os.makedirs(os.path.dirname(DAILY), exist_ok=True)
        import urllib.request
        url = ("https://query1.finance.yahoo.com/v8/finance/chart/BTC-USD"
               "?period1=1451606400&period2=1798761600&interval=1d")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
        json.dump(d, open(DAILY, "w"))
    else:
        d = json.load(open(DAILY))
    r = d["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    out = []
    for i, t in enumerate(r["timestamp"]):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        out.append((t // 86400, o, h, l, c))
    return out


def funding():
    if not os.path.exists(FUND):
        raise SystemExit("no funding cache, run entry_test.py once first")
    out = {}
    for x in json.load(open(FUND)):
        d = x["fundingTime"] // 86400000
        out[d] = out.get(d, 0.0) + float(x["fundingRate"])
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--from", dest="start", default="2019-09")
    a.add_argument("--until", default="2024-12")
    a.add_argument("--stop", type=float, default=5.0)
    a.add_argument("--days", type=int, default=10)
    a.add_argument("--source", default="binance", choices=["binance", "yahoo"])
    p = a.parse_args()
    d0 = int(datetime.fromisoformat(p.start + "-01").replace(tzinfo=timezone.utc).timestamp() // 86400)
    d1 = int(datetime.fromisoformat(p.until + "-28").replace(tzinfo=timezone.utc).timestamp() // 86400)

    b = [x for x in bars(p.source, p.start, p.until) if d0 <= x[0] <= d1]
    f = funding()
    print(f"daily bars {p.start} to {p.until}: {len(b)} sessions, funding days cached: {len(f)}")

    rows = []
    for i in range(25, len(b) - p.days - 1):
        day, o = b[i][0], b[i][1]
        fp = f.get(day - 1)
        if fp is None:
            continue
        hi20 = max(x[2] for x in b[i - 20:i])
        stop = o * (1 + p.stop / 100)
        exit_px, hit = None, False
        for j in range(i + 1, i + p.days + 1):
            if b[j][2] >= stop:
                exit_px, hit = stop, True
                break
        if exit_px is None:
            exit_px = b[i + p.days][4]
        net = (o - exit_px) * QTY * FX - o * QTY * FX * FEE_BPS / 10000 * 2
        risk = o * QTY * FX * p.stop / 100
        rows.append((fp * 100, (o / hi20 - 1) * 100, net / risk, net))

    R = np.array([r[2] for r in rows])
    NET = np.array([r[3] for r in rows])
    F = np.array([r[0] for r in rows])
    D = np.array([r[1] for r in rows])
    print(f"\nbaseline: n={len(rows)}  avgR {R.mean():+.3f}  win {100 * (R > 0).mean():.0f}%  sum {R.sum():+.1f}\n")

    print(f"{'split':<28} {'n':>4} {'avgR':>7} {'win%':>6} {'sum R':>8}")
    print("-" * 52)
    for label, m in (("funding > 0 (longs pay)", F > 0),
                     ("funding <= 0 (shorts pay)", F <= 0),
                     ("funding top third", F >= np.quantile(F, 2 / 3)),
                     ("funding bottom third", F <= np.quantile(F, 1 / 3)),
                     ("far below 20d high", D <= np.quantile(D, 1 / 3)),
                     ("near 20d high", D >= np.quantile(D, 2 / 3)),
                     ("far below high & funding > 0", (D <= np.quantile(D, 1 / 3)) & (F > 0)),
                     ("far below high & funding <= 0", (D <= np.quantile(D, 1 / 3)) & (F <= 0))):
        if m.sum() >= 20:
            print(f"{label:<28} {m.sum():>4} {R[m].mean():>+7.3f} {100 * (R[m] > 0).mean():>5.0f}% "
                  f"{R[m].sum():>+8.1f}")


if __name__ == "__main__":
    main()
