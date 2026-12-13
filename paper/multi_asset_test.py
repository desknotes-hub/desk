#!/usr/bin/env python3
"""Same rule, six coins, and both directions: does the funding split travel?

BTC gave us "short when longs pay" (+0.40R against -0.34R) and "the long side is the better side".
One asset is an anecdote, so this repeats it on liquid Binance perps using daily bars, which lets us
cover years rather than the two years of minute data we have. Daily bars, so the stop is checked
against the daily high/low and the time stop exits at that day's close.

  ~/.venv-chart/bin/python multi_asset_test.py --from 2021-01 --until 2026-12
"""
import argparse
import json
import os
import time
import urllib.request
from datetime import datetime, timezone

import numpy as np

SCRATCH = os.path.expanduser("~/scratch")
QTY = 0.00075            # for BTC; scaled per coin below so each is one fixed risk unit
FEE_BPS = 19
FX = 6.87
COINS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "NEARUSDT", "AAVEUSDT")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def klines(sym, start_ms, end_ms):
    """Daily bars for the window, and nothing but the window.

    The cache used to be returned whenever its last bar was recent enough, without checking what
    window it covered. A cache fetched for a different start, or left half-refetched, then decided
    the trade count of every backtest that imported this. Provenance is now recorded next to the
    cache: a cache is only reused if it was fetched for a start at or before the one we need.
    """
    cache = os.path.join(SCRATCH, "daily_klines", f"{sym}.json")
    meta = cache.replace(".json", ".meta.json")
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    if os.path.exists(cache) and os.path.exists(meta):
        d = json.load(open(cache))
        m = json.load(open(meta))
        if d and d[-1][0] >= end_ms - 3 * 86400000 and m.get("req_start", start_ms + 1) <= start_ms:
            return [r for r in d if start_ms <= r[0] <= end_ms]
    out, cur = [], start_ms
    while cur < end_ms:
        rows = get(f"https://fapi.binance.com/fapi/v1/klines?symbol={sym}&interval=1d"
                   f"&startTime={cur}&limit=1500")
        if not rows:
            break
        out += rows
        cur = rows[-1][0] + 86400000
        time.sleep(0.2)
    json.dump(out, open(cache, "w"))
    json.dump({"req_start": start_ms, "first_bar": out[0][0] if out else None,
               "last_bar": out[-1][0] if out else None}, open(meta, "w"))
    return [r for r in out if start_ms <= r[0] <= end_ms]


def funding(sym, start_ms, end_ms):
    cache = os.path.join(SCRATCH, "funding", f"{sym}.json")
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    data = json.load(open(cache)) if os.path.exists(cache) else []
    if not data or data[-1]["fundingTime"] < end_ms - 2 * 86400000:
        cur = start_ms
        seen = {x["fundingTime"] for x in data}
        while cur < end_ms:
            rows = get(f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={sym}"
                       f"&startTime={cur}&endTime={end_ms}&limit=1000")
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


def run(kl, fund, side, stop_pct=5.0, days=10):
    """(funding of prior day, R, net) for every entry that has a full holding window."""
    rows = []
    for i in range(1, len(kl) - days - 1):
        d = kl[i][0] // 86400000
        fp = fund.get(d - 1)
        if fp is None:
            continue
        o = float(kl[i][1])
        hi = [float(x[2]) for x in kl[i + 1:i + days + 1]]
        lo = [float(x[3]) for x in kl[i + 1:i + days + 1]]
        close = float(kl[i + days][4])
        if side == "short":
            stop = o * (1 + stop_pct / 100)
            exit_px, hit = None, False
            for j, h in enumerate(hi):
                if h >= stop:
                    exit_px, hit = stop, True
                    break
            if exit_px is None:
                exit_px = close
            gross = (o - exit_px)
        else:
            stop = o * (1 - stop_pct / 100)
            exit_px, hit = None, False
            for j, l in enumerate(lo):
                if l <= stop:
                    exit_px, hit = stop, True
                    break
            if exit_px is None:
                exit_px = close
            gross = (exit_px - o)
        # normalise to one risk unit so coins of different prices are comparable
        net = gross / (o * stop_pct / 100) - FEE_BPS / 10000 * 2 / (stop_pct / 100)
        rows.append((fp * 100, net))
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from", dest="start", default="2021-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--stop", type=float, default=5.0)
    p.add_argument("--days", type=int, default=10)
    a = p.parse_args()
    s_ms = int(datetime.fromisoformat(a.start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    e_ms = int(datetime.fromisoformat(a.until + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)

    print(f"stop {a.stop:g}%, time stop {a.days} days, fees {FEE_BPS} bps, results in R\n")
    for side in ("short", "long"):
        print(f"=== {side} ===")
        print(f"{'coin':<10} {'entries':>7} {'all R':>7} | {'fund>0 R':>9} {'n':>5} | {'fund<=0 R':>9} {'n':>5}")
        for sym in COINS:
            try:
                kl = klines(sym, s_ms, e_ms)
                fd = funding(sym, s_ms, e_ms)
            except Exception as e:
                print(f"{sym:<10} fetch failed: {e}")
                continue
            rows = run(kl, fd, side, a.stop, a.days)
            if len(rows) < 100:
                print(f"{sym:<10} only {len(rows)} entries, skipped")
                continue
            R = np.array([r[1] for r in rows])
            F = np.array([r[0] for r in rows])
            pos, neg = F > 0, F <= 0
            print(f"{sym:<10} {len(rows):>7} {R.mean():>+7.3f} | "
                  f"{R[pos].mean():>+9.3f} {pos.sum():>5} | {R[neg].mean():>+9.3f} {neg.sum():>5}")
        print()


if __name__ == "__main__":
    main()
