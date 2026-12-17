#!/usr/bin/env python3
"""Does +0.301R survive coins the desk never fitted?

the human, 2026-12-17: "currently all we need is more price data". The reconstruction uses fifteen coins,
and the 2022-2026 average on them is +0.301R a trade with a median of about -1R. Fifteen coins is a
small sample of crypto, and a Donchian breakout is a generic rule, so the honest test is: run exactly
the same code on coins that were never in the universe, over exactly the window the headline quotes.

Coins are chosen for listing date, not for how they behaved: everything below had a Binance USDT
perpetual before 2022-01-01, so the 2022-2026 window is full for all of them. Nothing here is forward
evidence either. It is a wider in-sample window, which is a weaker test than time out of sample but a
stronger one than the same fifteen coins that produced the number.

  ./expand_universe.py            write reports/universe_expansion.json
  ./expand_universe.py --print    summary to stdout only
"""
import json
import os
import sys
from datetime import date, datetime, timezone

from breakout_test import FEE_BPS, UNIVERSE
from multi_asset_test import klines
from reconstruct import PARAMS, below200_at, day, ms, summarise, curve, MARKET
from walk_forward import run

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "reports", "universe_expansion.json")
START = "2022-01-01"     # the window the site's headline quotes, not 2021
BUFFER = 260

# listed before 2022-01-01 on Binance USDT perps, and not in breakout_test.UNIVERSE
UNSEEN = [
    "BNBUSDT", "ADAUSDT", "DOTUSDT", "LTCUSDT", "BCHUSDT", "ETCUSDT", "XLMUSDT", "TRXUSDT",
    "EOSUSDT", "ATOMUSDT", "MANAUSDT", "SANDUSDT", "AXSUSDT", "FILUSDT", "THETAUSDT",
    "ALGOUSDT", "VETUSDT", "IOTAUSDT", "ZILUSDT", "ONEUSDT", "RUNEUSDT", "KSMUSDT",
    "UNIUSDT", "SUSHIUSDT", "COMPUSDT", "SNXUSDT", "CRVUSDT", "ZECUSDT", "DASHUSDT",
    "QTUMUSDT", "CHZUSDT", "ENJUSDT",
]


def main():
    start = ms(START) - BUFFER * 86400000
    end = ms(date.today().isoformat())
    groups = {"unseen": UNSEEN, "fitted": list(UNIVERSE)}
    out = {"generated": str(datetime.now(timezone.utc))[:19], "window": [START, date.today().isoformat()],
           "fee_bps": FEE_BPS, "params": PARAMS, "groups": {}}
    for name, syms in groups.items():
        rows, skipped = [], []
        for sym in syms:
            try:
                kl = klines(sym, start, end)
            except Exception as e:
                skipped.append(f"{sym}: {e}")
                continue
            if len(kl) < 300:
                skipped.append(f"{sym}: only {len(kl)} bars")
                continue
            got = 0
            for R, entry_ms, days, why in run(kl, start_ms=ms(START), end_ms=end, side="long", **PARAMS):
                rows.append({"sym": sym, "side": "long", "entry": day(entry_ms),
                             "days": int(days), "R": round(float(R), 3), "why": why})
                got += 1
            print(f"  {name:7s} {sym:<9} {got:3d} trades", file=sys.stderr)
        rows.sort(key=lambda r: (r["entry"], r["sym"]))
        s = summarise(rows) if rows else {}
        rs = sorted((r["R"] for r in rows), reverse=True)
        if rs:
            mid = rs[len(rs) // 2] if len(rs) % 2 else (rs[len(rs) // 2 - 1] + rs[len(rs) // 2]) / 2
            s["median_r"] = round(mid, 3)
            s["top8_share_pct"] = round(100 * sum(rs[:8]) / sum(rs), 1) if sum(rs) else 0.0
        s["skipped"] = skipped
        out["groups"][name] = s
        print(f"{name}: {s.get('n')} trades, {s.get('avg_r', 0):+.3f}R mean, "
              f"{s.get('median_r', 0):+.3f}R median, {s.get('win_rate', 0):.0f}% wins, "
              f"top8 {s.get('top8_share_pct', 0):.0f}% of the total")
    if "--print" not in sys.argv:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(out, open(OUT, "w"), indent=1)
        print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
