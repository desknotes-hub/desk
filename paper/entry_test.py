#!/usr/bin/env python3
"""Entry filters, tested on the same 707 days the exit grid used.

Exit mechanics gave us +0.03 to +0.06R and nothing more, so the remaining question is whether we can
refuse the bad days without throwing away the good ones. This computes a handful of features that we
can actually observe *before* entering, buckets each into fifths, and reports the edge per bucket.

Exit rule is fixed at 5% stop and a 10-day time stop for every row, so the only thing varying is the
filter. R is net profit over the DKK at risk.

  ~/.venv-chart/bin/python entry_test.py --from 2025-01 --until 2026-12
  ~/.venv-chart/bin/python entry_test.py --stop 6.5 --combine
"""
import argparse
import csv
import gzip
import json
import os
import time
import urllib.request
from datetime import datetime, timezone

import numpy as np

LOCAL = os.path.expanduser("~/scratch/intraday")
SCRATCH = os.path.expanduser("~/scratch")
QTY = 0.00075
FEE_BPS = 19
FX = 6.87
BAR = 1440


def months(a, b):
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    out = []
    while (ya, ma) <= (yb, mb):
        out.append(f"{ya:04d}-{ma:02d}")
        ma += 1
        if ma == 13:
            ya, ma = ya + 1, 1
    return out


def load(sym, ms):
    ts, hi, lo, cl = [], [], [], []
    for ym in ms:
        p = os.path.join(LOCAL, sym, f"{ym}.csv.gz")
        if not os.path.exists(p):
            raise SystemExit(f"missing {p}")
        with gzip.open(p, "rt") as f:
            for r in csv.DictReader(f):
                ts.append(int(r["t"])); hi.append(float(r["h"]))
                lo.append(float(r["l"])); cl.append(float(r["c"]))
    return np.array(ts, np.int64), np.array(hi), np.array(lo), np.array(cl)


def daily_bars(t, hi, lo, cl):
    """Per UTC day: index of first bar, open, high, low, close."""
    d = (t // 86400000).astype(np.int64)
    start = np.flatnonzero(np.r_[True, d[1:] != d[:-1]])
    end = np.r_[start[1:] - 1, len(t) - 1]
    days = d[start]
    o = cl[start]
    h = np.maximum.reduceat(hi, start)
    l = np.minimum.reduceat(lo, start)
    c = cl[end]
    return days, start, o, h, l, c


def funding_daily(start_day, until_day):
    """Summed Binance funding per UTC day, keyed by day number since epoch."""
    os.makedirs(os.path.join(SCRATCH, "funding"), exist_ok=True)
    cache = os.path.join(SCRATCH, "funding", "BTCUSDT.json")
    data = json.load(open(cache)) if os.path.exists(cache) else []
    want_from = int(start_day * 86400000) - 86400000 * 40
    want_to = int(until_day * 86400000)
    if not data or data[0]["fundingTime"] > want_from or data[-1]["fundingTime"] < want_to:
        seen = {d["fundingTime"] for d in data}
        cur = want_from
        while cur < want_to:
            url = ("https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT"
                   f"&startTime={cur}&endTime={want_to}&limit=1000")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    rows = json.load(r)
            except Exception as e:
                print(f"funding fetch stopped: {e}")
                break
            if not rows:
                break
            new = [x for x in rows if x["fundingTime"] not in seen]
            data += new
            seen |= {x["fundingTime"] for x in new}
            cur = rows[-1]["fundingTime"] + 1
            time.sleep(0.2)
        data.sort(key=lambda x: x["fundingTime"])
        json.dump(data, open(cache, "w"))
    out = {}
    for x in data:
        d = x["fundingTime"] // 86400000
        out[d] = out.get(d, 0.0) + float(x["fundingRate"])
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sym", default="BTCUSDT")
    p.add_argument("--from", dest="start", default="2025-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--stop", type=float, default=5.0)
    p.add_argument("--days", type=float, default=10)
    p.add_argument("--filter", dest="filt", default="none", choices=["none", "200dma"])
    p.add_argument("--combine", action="store_true", help="also test two-feature combinations")
    a = p.parse_args()

    t, hi, lo, cl = load(a.sym, months(a.start, a.until))
    days, start, o, h, l, c = daily_bars(t, hi, lo, cl)
    n = len(days)
    print(f"{a.sym}: {n} days, {len(t):,} minute bars")

    # features observable at the open of each day, using only prior data
    dist_high = np.full(n, np.nan)
    prev_range = np.full(n, np.nan)
    ret5 = np.full(n, np.nan)
    for i in range(20, n):
        hi20 = h[i - 20:i].max()
        dist_high[i] = (o[i] / hi20 - 1) * 100            # negative when below the 20-day high
        prev_range[i] = (h[i - 1] - l[i - 1]) / c[i - 1] * 100
    for i in range(5, n):
        ret5[i] = (o[i] / c[i - 5] - 1) * 100
    ma200 = np.full(n, np.nan)
    for i in range(200, n):
        ma200[i] = c[i - 200:i].mean()
    below200 = np.array([(not np.isnan(ma200[i])) and o[i] < ma200[i] for i in range(n)])

    fund = funding_daily(int(days[0]), int(days[-1]))
    fund_prev = np.array([fund.get(int(days[i]) - 1, np.nan) * 100 for i in range(n)])   # % per day

    # outcomes: short at the open, stop checked on minute highs, time stop at the deadline close
    hold = int(a.days * BAR)
    entries = np.arange(20, n)
    bidx = start[entries]
    ok_end = bidx + hold < len(t)          # a full holding window must exist
    entries, bidx = entries[ok_end], bidx[ok_end]
    stop_level = o[entries] * (1 + a.stop / 100)
    hit = np.full(len(entries), -1, np.int64)
    for k in range(len(entries)):
        seg = hi[bidx[k] + 1:bidx[k] + hold + 1]
        cross = np.flatnonzero(seg >= stop_level[k])
        hit[k] = int(cross[0]) + 1 if len(cross) else -1
    exit_px = np.where(hit > 0, stop_level, cl[bidx + hold])
    gross = (o[entries] - exit_px) * QTY * FX
    fees = o[entries] * QTY * FX * FEE_BPS / 10000 * 2
    net = gross - fees
    risk = o[entries] * QTY * FX * a.stop / 100
    R = net / risk

    keep = np.ones(len(entries), bool) if a.filt == "none" else below200[entries]
    base_R = R[keep].mean()
    print(f"exit rule: stop {a.stop:g}%, time stop {a.days:g} days, "
          f"{keep.sum()} trades, baseline avgR {base_R:+.3f}\n")

    feats = {
        "distance below 20d high %": dist_high[entries],
        "prior day range %": prev_range[entries],
        "5-day return %": ret5[entries],
        "prior day funding %": fund_prev[entries],
    }

    for name, vals in feats.items():
        v = vals[keep]
        r = R[keep]
        ok = ~np.isnan(v)
        if ok.sum() < 50:
            print(f"{name}: not enough data ({ok.sum()})")
            continue
        qs = np.quantile(v[ok], [0.2, 0.4, 0.6, 0.8])
        buckets = np.digitize(v, qs)
        print(f"{name}")
        print(f"  {'fifth':<7} {'range':<22} {'n':>4} {'avgR':>7} {'win%':>6} {'sum net':>8}")
        for b in range(5):
            m = (buckets == b) & ok
            if m.sum() == 0:
                continue
            lo_v, hi_v = v[m].min(), v[m].max()
            print(f"  {b + 1:<7} {f'{lo_v:+.2f} to {hi_v:+.2f}':<22} {m.sum():>4} "
                  f"{r[m].mean():>+7.3f} {100 * (net[keep][m] > 0).mean():>5.0f}% "
                  f"{net[keep][m].sum():>+8.0f}")
        print()

    # below/above the 200-day average, as a binary split
    for label, mask in (("below 200dma", below200[entries]),
                        ("above 200dma", ~below200[entries] & ~np.isnan(ma200[entries]))):
        m = mask & keep if a.filt == "none" else mask
        if m.sum() >= 20:
            print(f"{label:<16} n={m.sum():>4}  avgR {R[m].mean():>+.3f}  "
                  f"win {100 * (net[m] > 0).mean():>3.0f}%  sum {float(net[m].sum()):>+7.0f}")

    if a.combine:
        print("\ntwo-feature combinations (best fifth of one crossed with a binary of the other)")
        ok = ~np.isnan(dist_high[entries]) & ~np.isnan(fund_prev[entries])
        dh = dist_high[entries]
        fv = fund_prev[entries]
        third = np.quantile(dh[ok], [1 / 3, 2 / 3])
        # digitize returns 0 for the most negative, so index 0 is FARTHEST below the high
        for i, lab in enumerate(("far below 20d high", "middle", "near 20d high")):
            m_dh = ok & (np.digitize(dh, third) == i)
            for f_lab, f_mask in (("funding > 0", fv > 0), ("funding < 0", fv < 0)):
                m = m_dh & f_mask & keep
                if m.sum() >= 20:
                    tot = float(net[m].sum())
                    print(f"  {lab:<18} {f_lab:<12} n={m.sum():>4}  avgR {R[m].mean():>+.3f}  "
                          f"win {100 * (net[m] > 0).mean():>3.0f}%  sum {tot:>+7.0f}")


if __name__ == "__main__":
    main()
