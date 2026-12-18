#!/usr/bin/env python3
"""Is the desk under water, and how much should that cut the size?

Measured on the reconstruction (rule_lab2.py --curve), over the realised 2022-2026 sequence: holding risk
constant gives +278.4R with a -123.5R peak-to-trough drawdown. Halving risk whenever the cumulative R is
below its running high gives +233.3R with a -62.0R drawdown, so return per unit of drawdown goes from 2.25
to 3.77. The throttle gives up 16% of the total to halve the pain.

This is the one new rule from the second bench that does not require believing anything about the next
trade, because it is a statement about the curve rather than about a signal. It is a multiplier, not a rule:
the strategies keep their own risk_pct in risk_state.json and this scales what actually reaches the order.

  ./curve.py            the state as JSON
"""
import csv
import json
import os

from units import trade_r

BASE = os.path.dirname(os.path.abspath(__file__))
TRADES = os.path.join(BASE, "trades.csv")
UNDER_WATER_MULT = 0.5


def curve():
    """Closed trades in the order they closed, each as R, and the cumulative peak."""
    try:
        rows = [r for r in csv.DictReader(open(TRADES)) if r["status"] == "closed"]
    except Exception:
        return {"n": 0, "cum": 0.0, "peak": 0.0, "under_water": False, "mult": 1.0}
    rows.sort(key=lambda r: (r.get("closed") or "", r.get("id") or ""))
    cum = peak = 0.0
    for r in rows:
        cum += trade_r(r)
        peak = max(peak, cum)
    return {"n": len(rows), "cum": round(cum, 3), "peak": round(peak, 3),
            "under_water": cum < peak - 1e-9,
            "mult": UNDER_WATER_MULT if cum < peak - 1e-9 else 1.0}


def main():
    print(json.dumps(curve(), indent=1))


if __name__ == "__main__":
    main()
