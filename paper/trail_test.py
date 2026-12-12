#!/usr/bin/env python3
"""Trailing-stop test on minute bars, for a specific short entry.

The daily-bar version of this test said an 8% trail exited at 54,848 and missed the crash leg, but
daily bars cannot tell us whether the trail was clipped by an intrabar wick or by the actual close.
On minute bars we can, with one honest assumption kept in the code: when a bar is both above the
stop and beyond the anchor, we take the stop first (adverse move first), so the result is the
pessimistic one rather than the flattering one.

  ./trail_test.py --sym BTCUSDT --level 46000 --after 2026-12-06 --trails 5,8,10,15 --stop 6.5
"""
import argparse
import csv
import gzip
import os
import sys
from datetime import datetime, timedelta, timezone

LOCAL = os.path.expanduser("~/scratch/intraday")
QTY = 0.00075          # our actual paper size on trade 7
FEE_BPS = 19           # taker both sides plus the fomo surcharge, same as the ledger
FX = 6.87              # rough DKK per USD, only used to compare with the ledger


def load(sym, months):
    rows = []
    for ym in months:
        p = os.path.join(LOCAL, sym, f"{ym}.csv.gz")
        if not os.path.exists(p):
            sys.exit(f"missing {p}, run intraday.py first")
        with gzip.open(p, "rt") as f:
            rows += [[int(r["t"]), float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"])]
                     for r in csv.DictReader(f)]
    rows.sort(key=lambda r: r[0])
    return rows


def months_between(a, b):
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    out = []
    while (ya, ma) <= (yb, mb):
        out.append(f"{ya:04d}-{ma:02d}")
        ma += 1
        if ma == 13:
            ya, ma = ya + 1, 1
    return out


def find_entry(rows, level, after):
    """First minute at or after `after` whose high reaches the level, entering at that bar's close."""
    t0 = datetime.fromisoformat(after).replace(tzinfo=timezone.utc).timestamp() * 1000
    for r in rows:
        if r[0] >= t0 and r[2] >= level:
            return r
    return None


def simulate(rows, entry_bar, side=-1, trail_pct=None, stop_pct=None, target=None,
             time_stop_days=None, fixed_stop=None):
    """Walk minute bars from the entry, return (exit_time, exit_price, reason)."""
    entry = entry_bar[4]
    # a short's stop sits ABOVE the entry, a long's below; getting this backwards makes every
    # rule exit one bar after entry, which is what the first run of this script did.
    if fixed_stop:
        stop = fixed_stop
    elif stop_pct:
        stop = entry * (1 + side * -1 * stop_pct / 100 if side < 0 else 1 - stop_pct / 100)
        stop = entry * (1 + stop_pct / 100) if side < 0 else entry * (1 - stop_pct / 100)
    else:
        stop = None
    anchor = entry
    deadline = entry_bar[0] + int(time_stop_days * 86400 * 1000) if time_stop_days else None
    for r in rows:
        if r[0] <= entry_bar[0]:
            continue
        t, o, h, l, c = r
        # adverse move first: for a short that means the high is checked before the low
        if stop is not None and h >= stop:
            return t, stop, "stop" if trail_pct is None else "trail"
        # only arm a target that is on the profitable side of the entry for this direction
        if target is not None and ((side < 0 and target < entry) or (side > 0 and target > entry)) \
                and ((side < 0 and l <= target) or (side > 0 and h >= target)):
            return t, target, "target"
        if trail_pct is not None:
            anchor = min(anchor, l)                      # ratchet, never loosens
            stop = anchor * (1 + trail_pct / 100)
        if deadline and t >= deadline:
            return t, c, "time stop"
    return None, None, "still open"


def dkk(entry, exit_px, qty=QTY, fee_bps=FEE_BPS, fx=FX):
    gross_usd = (entry - exit_px) * qty                # short: profit when exit is lower
    fees_dkk = entry * qty * fx * fee_bps / 10000 * 2
    return gross_usd * fx - fees_dkk, fees_dkk


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sym", default="BTCUSDT")
    p.add_argument("--level", type=float, default=46000)
    p.add_argument("--after", default="2026-12-06")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--trails", default="5,8,10,15")
    p.add_argument("--stop", type=float, default=6.5)
    p.add_argument("--target", type=float, default=43700)
    p.add_argument("--time-stop-days", dest="tsd", type=float, default=10)
    p.add_argument("--entry-price", dest="entry_price", type=float, default=None,
                   help="book the entry at this price instead of the trigger bar close")
    p.add_argument("--at", help="enter at the first bar at or after this UTC time, e.g. '2026-11-10 12:00'")
    p.add_argument("--sweep", action="store_true",
                   help="enter a short at 00:00 UTC on every day in the window and report the spread")
    a = p.parse_args()

    rows = load(a.sym, months_between(a.after[:7], a.until[:7]))
    if a.at:
        t0 = datetime.fromisoformat(a.at).replace(tzinfo=timezone.utc).timestamp() * 1000
        eb = next((r for r in rows if r[0] >= t0), None)
    else:
        eb = find_entry(rows, a.level, a.after)
    if not eb:
        sys.exit(f"no bar at or after {a.at or a.after}")
    if a.sweep:
        t0 = datetime.fromisoformat(a.after).replace(tzinfo=timezone.utc).timestamp() * 1000
        t1 = datetime.fromisoformat(a.until).replace(tzinfo=timezone.utc).timestamp() * 1000
        days = [r for r in rows if t0 <= r[0] < t1]
        starts, seen = [], set()
        for r in days:
            d = datetime.fromtimestamp(r[0] / 1000, timezone.utc).date()
            if d not in seen:
                seen.add(d); starts.append(r)
        print(f"sweep: short entered at 00:00 UTC on each of {len(starts)} days, "
              f"{days[0][0] and datetime.fromtimestamp(days[0][0] / 1000, timezone.utc):%Y-%m-%d} to "
              f"{datetime.fromtimestamp(days[-1][0] / 1000, timezone.utc):%Y-%m-%d}")
        print(f"{'exit rule':<22} {'avg net DKK':>12} {'median':>8} {'win%':>6} {'best':>7} {'worst':>7}")
        print("-" * 68)
        rules = [(f"stop {a.stop:g}% only", dict(stop_pct=a.stop, time_stop_days=5))]
        rules.append((f"target {a.target:,.0f}", dict(stop_pct=a.stop, target=a.target, time_stop_days=5)))
        for trail in (float(x) for x in a.trails.split(",")):
            rules.append((f"trail {trail:g}%", dict(trail_pct=trail, stop_pct=a.stop, time_stop_days=5)))
        rules.append(("hold 5 days", dict(time_stop_days=5)))
        for label, kw in rules:
            nets = []
            for st in starts:
                _, px, _ = simulate(rows, st, **kw)   # simulate returns (time, price, reason)
                exit_px = px if px is not None else rows[-1][4]
                nets.append(dkk(st[4], exit_px)[0])
            nets_sorted = sorted(nets)
            med = nets_sorted[len(nets_sorted) // 2]
            wins = 100 * sum(1 for n in nets if n > 0) / len(nets)
            print(f"{label:<22} {sum(nets)/len(nets):>12.0f} {med:>8.0f} {wins:>5.0f}% {max(nets):>7.0f} {min(nets):>7.0f}")
        print("\n(each entry is at that day's open, adverse-move-first inside every minute)")
        return
    if a.entry_price:
        eb = [eb[0], eb[1], eb[2], eb[3], a.entry_price]
    t = datetime.fromtimestamp(eb[0] / 1000, timezone.utc)
    print(f"entry: short {QTY} BTC at {eb[4]:,.0f} on {t:%Y-%m-%d %H:%M} UTC (first touch of {a.level:,.0f})")
    lows = [r[3] for r in rows if r[0] > eb[0]]
    highs = [r[2] for r in rows if r[0] > eb[0]]
    print(f"window: {len(rows):,} minute bars, fees {FEE_BPS} bps round trip on {QTY} BTC")
    if lows:
        tl = min(lows); th = max(highs)
        ti = next(datetime.fromtimestamp(r[0] / 1000, timezone.utc) for r in rows if r[3] == tl)
        print(f"from one bar after entry: low {tl:,.0f} on {ti:%Y-%m-%d %H:%M}, high {th:,.0f}, "
              f"last {rows[-1][4]:,.0f}\n")

    print(f"{'exit rule':<26} {'exit':>10} {'when':<20} {'reason':<10} {'net DKK':>9}")
    print("-" * 78)

    def rowout(label, res):
        t_ex, px, why = res
        if px is None:
            last = rows[-1][4]
            net, _ = dkk(eb[4], last)
            when = datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc)
            print(f"{label:<26} {last:>10,.0f} {when:%Y-%m-%d %H:%M}   {why:<10} {net:>+9.0f}")
            return
        net, _ = dkk(eb[4], px)
        when = datetime.fromtimestamp(t_ex / 1000, timezone.utc)
        print(f"{label:<26} {px:>10,.0f} {when:%Y-%m-%d %H:%M}   {why:<10} {net:>+9.0f}")

    rowout(f"fixed stop {a.stop:g}%", simulate(rows, eb, stop_pct=a.stop, time_stop_days=a.tsd))
    rowout(f"target {a.target:,.0f}", simulate(rows, eb, stop_pct=a.stop, target=a.target, time_stop_days=a.tsd))
    for trail in (float(x) for x in a.trails.split(",")):
        rowout(f"trail {trail:g}% (stop {a.stop:g}%)", simulate(rows, eb, trail_pct=trail, stop_pct=a.stop,
                                                              time_stop_days=a.tsd))
    rowout("hold to the end", simulate(rows, eb, time_stop_days=a.tsd))
    print("\n(adverse-move-first on every bar, so these are the pessimistic numbers)")


if __name__ == "__main__":
    main()
