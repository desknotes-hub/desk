#!/usr/bin/env python3
"""What happened to every signal, including the ones the desk refused.

`rules.py` writes one line per instrument per day to `reports/signal_log.jsonl`: the close, the 20-day
high and low, the signal-bar expansion, and whether the long or short rule fired. Firing is not the
same as taking: the gate refuses some signals, and a refused signal is evidence that was thrown away.
This script resolves every logged long signal to an R using the same exit logic as the reconstruction
(10% stop, exit on a close below the prior 10-day low, 60-day cap, 18 bps of round-trip cost), so the
refused ones count too.

It is a shadow sleeve. It places no orders and touches no ledger.

  ./sleeve_resolve.py            resolve and write reports/sleeve.json
  ./sleeve_resolve.py --print    summary only
"""
import json
import os
import sys
from datetime import datetime, timezone

from multi_asset_test import klines

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "reports", "signal_log.jsonl")
OUT = os.path.join(BASE, "reports", "sleeve.json")
FEE_R = 0.0018 / 0.10      # 18 bps round trip on a 10% risk unit, in R
STOP_PCT, EXIT_N, MAX_DAYS = 10.0, 10, 60
QUIET_CUT = 1.879          # the threshold entry_range.py chose on 2022-2024 only


def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def resolve(entry_px, entry_ms, bars):
    """Same exits as the rule: stop on the low, else 10-day low close, else the 60-day cap."""
    stop = entry_px * (1 - STOP_PCT / 100)
    for i, b in enumerate(bars):
        if b[0] <= entry_ms:
            continue
        hi, lo, close = float(b[2]), float(b[3]), float(b[4])
        if lo <= stop:
            return -1.0 - FEE_R, i + 1, "stop"
        if i >= EXIT_N - 1:
            prior_low = min(float(x[3]) for x in bars[max(0, i - EXIT_N + 1): i + 1])
            if close < prior_low:
                return (close - entry_px) / (entry_px * STOP_PCT / 100) - FEE_R, i + 1, "exit_10d"
        if i + 1 >= MAX_DAYS:
            return (close - entry_px) / (entry_px * STOP_PCT / 100) - FEE_R, i + 1, "cap"
    return None, None, "open"


def load_log():
    rows = []
    if not os.path.exists(LOG):
        return rows
    with open(LOG) as f:
        for line in f:
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    return rows


def main():
    rows = [r for r in load_log() if r.get("sig_long")]
    if not rows:
        print(f"no long signals yet: {len(load_log())} rows logged, none of them a breakout. "
              "The sleeve starts counting from the first signal rules.py sees")
        return 0
    cache, out = {}, []
    for r in rows:
        sym = r["sym"]
        if sym not in cache:
            try:
                cache[sym] = klines(sym, ms("2021-01-01"), int(datetime.now(timezone.utc).timestamp() * 1000))
            except Exception as e:
                print(f"  {sym}: no bars ({e})", file=sys.stderr)
                cache[sym] = []
        R, days, why = resolve(float(r["px"]), ms(r["date"]), cache[sym])
        out.append({**{k: r.get(k) for k in ("date", "sym", "inst", "px", "expansion")},
                    "R": None if R is None else round(R, 3), "days": days, "why": why})
    done = [o for o in out if o["R"] is not None]
    quiet = [o for o in done if (o["expansion"] or 0) < QUIET_CUT]
    loud = [o for o in done if (o["expansion"] or 0) >= QUIET_CUT]

    def s(rs):
        if not rs:
            return {"n": 0}
        v = [o["R"] for o in rs]
        return {"n": len(v), "mean_r": round(sum(v) / len(v), 3),
                "total_r": round(sum(v), 3), "win_pct": round(100 * sum(1 for x in v if x > 0) / len(v), 1)}

    summary = {"generated": str(datetime.now(timezone.utc))[:19], "quiet_cut": QUIET_CUT,
               "all": s(done), "quiet": s(quiet), "expanded": s(loud),
               "open": sum(1 for o in out if o["R"] is None), "signals": len(rows), "resolved": out}
    print(f"signals {len(rows)}, resolved {len(done)}, open {summary['open']}")
    for k in ("all", "quiet", "expanded"):
        print(f"  {k:8s} {summary[k]}")
    if "--print" not in sys.argv:
        json.dump(summary, open(OUT, "w"), indent=1)
        print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
