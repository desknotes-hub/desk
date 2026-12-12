#!/usr/bin/env python3
"""Minute data, cached as one gzipped CSV per symbol per month, stored on the NAS.

Why: every stop, trail and time-stop result we have so far was computed on daily bars, where we
cannot see the path inside a day. That assumption decided most of the trailing-short debate, and
daily bars cannot settle it. A minute of history costs nothing to keep (a month of one symbol is
about 2 MB gzipped) and the NAS has 700 GB free.

Source is Binance's public klines endpoint: no key, no account, full history back to 2017. It is
BTCUSDT spot rather than our Hyperliquid perp, which is the honest caveat: same market, different
venue, so treat minute-level levels as evidence about path, not about fills.

  ./intraday.py --sym BTCUSDT --from 2025-01 --to 2026-12
  ./intraday.py --sym BTCUSDT --list
  ./intraday.py --sym BTCUSDT --check 2026-11
"""
import csv
import gzip
import io
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

API = "https://api.binance.com/api/v3/klines"
LOCAL = os.path.expanduser("~/scratch/intraday")
NAS_DIR = "/volume1/Bibbity Server/intraday"
NAS = "goose@192.168.50.54"
COLS = ["t", "o", "h", "l", "c", "v"]


def month_range(start, end):
    y, m = (int(x) for x in start.split("-"))
    ye, me = (int(x) for x in end.split("-"))
    while (y, m) <= (ye, me):
        yield f"{y:04d}-{m:02d}"
        m += 1
        if m == 13:
            y, m = y + 1, 1


def month_bounds(ym):
    y, m = (int(x) for x in ym.split("-"))
    start = int(datetime(y, m, 1, tzinfo=timezone.utc).timestamp() * 1000)
    end = int(datetime(y + (m == 12), (m % 12) + 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return start, end - 1


def fetch(sym, start_ms, end_ms):
    """All 1m bars in the window, 1000 per request, retrying on rate limits."""
    out, cur, tries = [], start_ms, 0
    while cur <= end_ms:
        url = f"{API}?symbol={sym}&interval=1m&startTime={cur}&endTime={end_ms}&limit=1000"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                rows = json.load(r)
        except Exception as e:
            tries += 1
            if tries > 5:
                raise
            print(f"  retry after {e}")
            time.sleep(2 * tries)
            continue
        if not rows:
            break
        for k in rows:
            out.append([int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5])])
        cur = int(rows[-1][0]) + 60000
        tries = 0
        time.sleep(0.12)
    return out


def path(sym, ym):
    return os.path.join(LOCAL, sym, f"{ym}.csv.gz")


def write_month(sym, ym, rows):
    p = path(sym, ym)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(COLS)
    for r in rows:
        w.writerow([r[0], r[1], r[2], r[3], r[4], r[5]])
    with gzip.open(p, "wt") as f:
        f.write(buf.getvalue())
    return p


def push_to_nas(sym, ym, local):
    os.system(f"ssh -o BatchMode=yes -o ConnectTimeout=10 {NAS} "
              f"'mkdir -p \"{NAS_DIR}/{sym}\"' 2>/dev/null")
    rc = os.system(f"ssh -o BatchMode=yes {NAS} 'cat > \"{NAS_DIR}/{sym}/{ym}.csv.gz\"' < {local} 2>/dev/null")
    return rc == 0


def read_month(sym, ym):
    p = path(sym, ym)
    if not os.path.exists(p):
        return []
    with gzip.open(p, "rt") as f:
        return [[int(r["t"]), float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["v"])]
                for r in csv.DictReader(f)]


def main():
    a = sys.argv[1:]
    sym = "BTCUSDT"
    if "--sym" in a:
        sym = a[a.index("--sym") + 1]
    if "--list" in a:
        d = os.path.join(LOCAL, sym)
        if not os.path.isdir(d):
            print("nothing cached yet")
            return
        for f in sorted(os.listdir(d)):
            print(f)
        return
    if "--check" in a:
        ym = a[a.index("--check") + 1]
        rows = read_month(sym, ym)
        if not rows:
            print("missing")
            return
        gaps = sum(1 for i in range(1, len(rows)) if rows[i][0] - rows[i - 1][0] > 60000)
        y, m = (int(x) for x in ym.split("-"))
        import calendar
        expect = calendar.monthrange(y, m)[1] * 1440
        print(f"{ym} {sym}: {len(rows):,} bars, expected ~{expect:,}, {gaps} gaps, "
              f"{datetime.fromtimestamp(rows[0][0] / 1000, timezone.utc):%Y-%m-%d %H:%M} to "
              f"{datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc):%Y-%m-%d %H:%M} UTC")
        return
    start = a[a.index("--from") + 1] if "--from" in a else "2025-01"
    end = a[a.index("--to") + 1] if "--to" in a else datetime.now(timezone.utc).strftime("%Y-%m")
    for ym in month_range(start, end):
        p = path(sym, ym)
        if os.path.exists(p) and "--force" not in a:
            print(f"{ym} cached already")
            continue
        s, e = month_bounds(ym)
        rows = fetch(sym, s, e)
        if not rows:
            print(f"{ym} no data")
            continue
        p = write_month(sym, ym, rows)
        ok = push_to_nas(sym, ym, p)
        print(f"{ym} {len(rows):,} bars -> {p} (nas: {'ok' if ok else 'FAILED'})")


if __name__ == "__main__":
    main()
