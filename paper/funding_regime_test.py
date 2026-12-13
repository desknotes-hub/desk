#!/usr/bin/env python3
"""Does funding improve the Donchian short, or only unconditional shorts?

Two tests were run on 2026-12-13 and neither answered this. The regime split tagged Donchian trades
with the trend at entry and found one positive short cell (coin above its 200 day average, BTC below)
on 18 trades. The out-of-sample funding test found that funding above zero beats funding below zero by
+0.231R out of sample, on unconditional shorts that all lost money anyway.

The question left open: inside the rule we actually trade, does prior-day funding sort the winners?
That is the only version that could justify touching `rel-weak-short`, so it gets its own test.

Same rule, same costs, same pinned data cache. Each Donchian short trade is tagged at entry with the
previous day's summed funding, and every cut is reported with its n.

  ~/.venv-chart/bin/python funding_regime_test.py
  ~/.venv-chart/bin/python funding_regime_test.py --side long
"""
import argparse
from datetime import datetime, timezone

import numpy as np

import regime_test as rt
from breakout_test import UNIVERSE
from multi_asset_test import klines, funding


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from", dest="start", default="2021-01")
    p.add_argument("--until", default="2026-12")
    p.add_argument("--side", default="short", choices=["long", "short"])
    a = p.parse_args()
    s_ms = int(datetime.fromisoformat(a.start + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)
    e_ms = int(datetime.fromisoformat(a.until + "-01").replace(tzinfo=timezone.utc).timestamp() * 1000)

    kl_mkt = klines(rt.MARKET, s_ms, e_ms)
    mkt_below = rt.sma_below(kl_mkt, 200)

    rows = []
    for sym in UNIVERSE:
        try:
            kl = klines(sym, s_ms, e_ms)
            fund = funding(sym, s_ms, e_ms)
        except Exception as e:
            print(f"skip {sym}: {e}")
            continue
        own_below = rt.sma_below(kl, 200)
        for R, entry_i, exit_i in rt.trades(kl, a.side):
            day = kl[entry_i][0] // 86400000
            f = fund.get(day - 1)
            own = own_below.get(day)
            mkt = mkt_below.get(kl_mkt[entry_i][0] // 86400000) if entry_i < len(kl_mkt) else None
            if f is None or own is None or mkt is None:
                continue
            rows.append({"sym": sym, "day": day, "R": R, "fund": f * 100, "own": own, "mkt": mkt,
                         "live_cell": (own is False and mkt is True)})

    if not rows:
        raise SystemExit("no trades with funding and regime tags, nothing to report")

    R = np.array([r["R"] for r in rows])
    F = np.array([r["fund"] for r in rows])
    live = np.array([r["live_cell"] for r in rows])

    def show(label, m):
        if m.sum() < 10:
            print(f"{label:<42} {m.sum():>4}  too few to read")
            return
        print(f"{label:<42} {m.sum():>4} {R[m].mean():>+7.3f} {100 * (R[m] > 0).mean():>5.0f}%")

    print(f"=== Donchian {a.side}, 10% stop, tagged with prior-day funding ===")
    print(f"{'split':<42} {'n':>4} {'avgR':>7} {'win%':>6}")
    show("all trades", np.ones(len(rows), bool))
    show("funding > 0 (longs pay)", F > 0)
    show("funding <= 0 (shorts pay)", F <= 0)
    if len(rows) >= 60:
        hi, lo = np.quantile(F, 2 / 3), np.quantile(F, 1 / 3)
        show("funding top third", F >= hi)
        show("funding bottom third", F <= lo)
    print()
    print("--- inside the live short cell (coin above 200dma, BTC below) ---")
    show("live cell, all", live)
    show("live cell & funding > 0", live & (F > 0))
    show("live cell & funding <= 0", live & (F <= 0))
    print()
    print("--- by regime, funding positive against negative ---")
    for own in (True, False):
        for mkt in (True, False):
            m = np.array([(r["own"] is own and r["mkt"] is mkt) for r in rows])
            if m.sum() < 10:
                continue
            pos, neg = m & (F > 0), m & (F <= 0)
            gap = (R[pos].mean() - R[neg].mean()) if pos.sum() >= 10 and neg.sum() >= 10 else float("nan")
            print(f"own_below={str(own):<5} mkt_below={str(mkt):<5} n={m.sum():>4} "
                  f"avgR {R[m].mean():+.3f}  gap(f+ minus f-) {gap:+.3f}")

    print()
    print(f"trades with a funding tag: {len(rows)} of a possible "
          f"{sum(1 for _ in rows)}; coins {len({r['sym'] for r in rows})}")


if __name__ == "__main__":
    main()
