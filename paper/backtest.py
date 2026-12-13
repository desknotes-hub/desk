#!/usr/bin/env python3
"""Backtest the fail-retest trend rule on daily bars. No lookahead, one position at a time.

Rule (the one trade 7 uses):
  level  = highest high of the last LOOKBACK days, excluding today
  signal = today's high reached the level but the close fell back below it
  entry  = that close
  stop   = entry * (1 +/- STOP_PCT)
  trail  = once price moves in favour, stop ratchets at anchor * (1 -/+ TRAIL_PCT)
  exit   = stop, trail, or TIME_STOP days, whichever comes first
  side   = short (trend continuation) or long (breakout failure), reported separately

Daily bars cannot tell us whether the high or the low came first inside a day, so the
engine assumes the bad one first: the stop is checked before the target and before the
trail is allowed to improve. That biases results against the strategy, which is the
direction I want the error to point.
"""
import csv
import json
import os
import sys
import urllib.request
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "..", "data", "daily")
STOP_PCT = 6.5
TRAIL_PCT = 8.0
TIME_STOP = 10
LOOKBACK = 10
RISK_PCT = 10.0


def bars(sym, rng="max"):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, f"{sym.replace('^', '_')}_{rng}.json")
    if not os.path.exists(p):
        p1 = 1451606400  # 2016-01-01
        p2 = 1798761600  # 2026-12-31
        u = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
             f"?period1={p1}&period2={p2}&interval=1d")
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            open(p, "wb").write(r.read())
    d = json.load(open(p))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    out = []
    for t, h, l, c in zip(d["timestamp"], q["high"], q["low"], q["close"]):
        if h and l and c:
            out.append(dict(d=datetime.utcfromtimestamp(t).date(), h=h, l=l, c=c))
    return out


def sma(bs, n=200):
    out = [None] * len(bs)
    for i in range(n - 1, len(bs)):
        out[i] = sum(b["c"] for b in bs[i - n + 1:i + 1]) / n
    return out


def run(bs, side, stop_pct=STOP_PCT, trail_pct=TRAIL_PCT, tstop=TIME_STOP, lookback=LOOKBACK,
        regime=False):
    ma = sma(bs) if regime else None
    trades, i = [], lookback + 1
    while i < len(bs) - 1:
        level = max(b["h"] for b in bs[i - lookback:i])
        b = bs[i]
        hit = b["h"] >= level and b["c"] < level if side == "short" else b["l"] <= level and b["c"] > level
        if hit and regime:
            if ma[i] is None:
                hit = False
            elif side == "short" and b["c"] > ma[i]:
                hit = False
            elif side == "long" and b["c"] < ma[i]:
                hit = False
        if not hit:
            i += 1
            continue
        entry = b["c"]
        stop = entry * (1 + stop_pct / 100) if side == "short" else entry * (1 - stop_pct / 100)
        anchor, j = entry, i + 1
        while j < min(i + 1 + tstop, len(bs)):
            x = bs[j]
            adverse = x["h"] if side == "short" else x["l"]
            favour = x["l"] if side == "short" else x["h"]
            if (adverse - stop) * (-1 if side == "short" else 1) <= 0:
                trades.append((b["d"], x["d"], "stop", stop, side)); break
            anchor = min(anchor, favour) if side == "short" else max(anchor, favour)
            stop = min(stop, anchor * (1 + trail_pct / 100)) if side == "short" else max(stop, anchor * (1 - trail_pct / 100))
            j += 1
        else:
            trades.append((b["d"], bs[j - 1]["d"], "time", bs[j - 1]["c"], side))
        i = j
    return [(d0, d1, why, px, s) for d0, d1, why, px, s in trades]


def stats(bs, tr, side):
    eq, peak, dd, rs = 1.0, 1.0, 0.0, []
    for d0, d1, why, px, s in tr:
        entry = next(b["c"] for b in bs if b["d"] == d0)
        move = (entry - px) / entry if s == "short" else (px - entry) / entry
        r = move / (STOP_PCT / 100)  # one unit of R is the stop distance
        rs.append(r)
        eq *= (1 + RISK_PCT / 100 * r)
        peak = max(peak, eq)
        dd = min(dd, eq / peak - 1)
    if not tr:
        return None
    wins = [r for r in rs if r > 0]
    return dict(n=len(tr), wr=len(wins) / len(tr) * 100, avgR=sum(rs) / len(rs),
                eq=(eq - 1) * 100, dd=dd * 100,
                avg_win=(sum(wins) / len(wins)) if wins else 0,
                avg_loss=(sum(r for r in rs if r <= 0) / max(1, len(rs) - len(wins))))


if __name__ == "__main__":
    for sym in sys.argv[1:] or ["BTC-USD"]:
        bs = bars(sym)
        print(f"\n{sym}: {len(bs)} daily bars, {bs[0]['d']} to {bs[-1]['d']}")
        print(f"  buy and hold {(bs[-1]['c'] / bs[0]['c'] - 1) * 100:+.0f}%")
        for side in ("short", "long"):
            for regime in (False, True):
                s = stats(bs, run(bs, side, regime=regime), side)
                if s:
                    tag = f"{side:<5} {'200dma filter' if regime else 'unfiltered  '}"
                    print(f"  {tag} n={s['n']:<3} win {s['wr']:5.1f}%  avgR {s['avgR']:+.2f}  "
                          f"avg win {s['avg_win']:+.2f}R  avg loss {s['avg_loss']:+.2f}R  "
                          f"at {RISK_PCT:.0f}% risk: {s['eq']:+.0f}%  maxDD {s['dd']:.0f}%")
