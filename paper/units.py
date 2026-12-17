#!/usr/bin/env python3
"""R is the only unit this desk publishes.

Why this module exists: sizing moved to a percentage of a virtual notional on 2026-12-17, so the kroner
columns in the ledger stopped describing an account and started describing an artefact. A balance is
also the one number that must never reach a public page. Everything user-facing therefore reads in R,
and it is derived from prices rather than from a stored balance, so it cannot drift when the notional
changes:

    R = ((exit / entry - 1) * side) / 0.10 - (2 * fee_bps / 10000) / 0.10

One R is a tenth of the notional, because that is where the stop sits. Fees are charged in R, not in
currency, for the same reason.
"""
STOP_FRAC = 0.10


def trade_r(row):
    """A closed trade row as R, or None if the row cannot be priced."""
    try:
        entry = float(row.get("entry") or 0)
        exit_ = float(row.get("exit") or 0)
        if entry <= 0 or exit_ <= 0:
            return None
        side = 1 if (row.get("side") or "long").strip().lower() == "long" else -1
        move = (exit_ / entry - 1) * side
        fees = 2 * float(row.get("fee_bps") or 9) / 10000.0
        return move / STOP_FRAC - fees / STOP_FRAC
    except Exception:
        return None


def book_r(rows):
    """The closed record in R: count, total, mean, win rate, and the best and worst trade."""
    vals = [trade_r(r) for r in rows if (r.get("status") or "").strip().lower() == "closed"]
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0, "total": 0.0, "mean": 0.0, "win_pct": 0.0, "best": 0.0, "worst": 0.0}
    return {"n": len(vals), "total": round(sum(vals), 2), "mean": round(sum(vals) / len(vals), 2),
            "win_pct": round(100 * sum(1 for v in vals if v > 0) / len(vals), 1),
            "best": round(max(vals), 2), "worst": round(min(vals), 2)}


def fmt_r(v):
    return f"{v:+.2f}R"
