#!/usr/bin/env python3
"""Rebuild the two rules over the whole record, in R, so the desk has a history to show.

Why this exists: the live paper ledger has eight trades, because an account small enough that a
minimum commission is a few percent of it, with a twelve-round-trips-a-month cap, refuses most of its
own signals. That is a correct way to run a small account and a terrible way to gather evidence. So the evidence gets
collected separately, by running the same two rules over the same bars the desk trades, back to
2021, with every trade written down.

It is NOT forward evidence and the site must never present it as such. It is the same engine the
walk-forward uses (`walk_forward.run`), on the same cached klines, with the same stop and fee
assumptions, so a reconstructed number and a walk-forward number for the same window should agree.
If they ever stop agreeing, the engine moved and one of the two pages is wrong.

  ./reconstruct.py              write reports/ledger_reconstructed.json
  ./reconstruct.py --print      print the summary instead
"""
import json
import os
import sys
from datetime import date, datetime, timezone

from breakout_test import UNIVERSE, FEE_BPS
from multi_asset_test import klines
from walk_forward import run

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "reports", "ledger_reconstructed.json")
START = "2021-01-01"
MARKET = "BTCUSDT"          # the short rule's market filter
PARAMS = {"entry_n": 20, "exit_n": 10, "stop_pct": 10.0, "max_days": 60}
BUFFER = 260                # bars of history before the window, so the 200-day average is real


def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def day(ms_value):
    return datetime.fromtimestamp(ms_value / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def sma200_at(kl, when_ms):
    """The coin's own 200-day average as of the bar at or before when_ms. None if the coin is young."""
    idx = None
    for i, bar in enumerate(kl):
        if bar[0] <= when_ms:
            idx = i
        else:
            break
    if idx is None or idx < 200:
        return None
    window = [float(b[4]) for b in kl[idx - 199: idx + 1]]
    return sum(window) / len(window)


def below200_at(kl, when_ms):
    avg = sma200_at(kl, when_ms)
    if avg is None:
        return None
    idx = next((i for i, b in enumerate(kl) if b[0] > when_ms), len(kl) - 1)
    return float(kl[max(0, idx - 1)][4]) < avg


def load():
    start = ms(START) - BUFFER * 86400000
    end = ms(date.today().isoformat())
    data = {}
    for sym in UNIVERSE:
        try:
            bars = klines(sym, start, end)
        except Exception as e:
            print(f"  {sym}: fetch failed ({e})", file=sys.stderr)
            continue
        if len(bars) > 260:
            data[sym] = bars
    return data


def trades(data):
    """Both rules, one row per trade, entry dated. The short rule's market filter is applied to the
    entries the engine returns, evaluated at the entry bar, which is when the live rule checks it."""
    start, end = ms(START), ms(date.today().isoformat())
    mkt = data.get(MARKET) or []
    rows = []
    for sym, kl in data.items():
        for side, keep in (("long", None), ("short", "rel-weak")):
            for R, entry_ms, days, why in run(kl, start_ms=start, end_ms=end, side=side, **PARAMS):
                if keep == "rel-weak":
                    own = below200_at(kl, entry_ms)
                    market = below200_at(mkt, entry_ms) if mkt else None
                    # the live rule needs the coin ABOVE its own average and BTC BELOW its:
                    # a coin in a downtrend shorted into a falling market is a different trade
                    if own is not False or market is not True:
                        continue
                rows.append({"sym": sym, "side": side, "entry": day(entry_ms),
                             "days": int(days), "R": round(float(R), 3), "why": why})
        print(f"  {sym}: {sum(1 for r in rows if r['sym'] == sym)} trades")
    rows.sort(key=lambda r: (r["entry"], r["sym"]))
    return rows


def curve(rows):
    """Cumulative R by entry date, and the deepest drawdown from a peak, in R."""
    total, peak, worst = 0.0, 0.0, 0.0
    points = []
    for r in rows:
        total += r["R"]
        peak = max(peak, total)
        worst = min(worst, total - peak)
        points.append({"d": r["entry"], "c": round(total, 3)})
    return points, round(worst, 3)


def summarise(rows):
    by_year = {}
    for r in rows:
        y = r["entry"][:4]
        b = by_year.setdefault(y, {"n": 0, "total": 0.0, "wins": 0})
        b["n"] += 1
        b["total"] += r["R"]
        b["wins"] += 1 if r["R"] > 0 else 0
    for b in by_year.values():
        b["avg"] = round(b["total"] / b["n"], 3) if b["n"] else 0.0
        b["total"] = round(b["total"], 3)
        b["win_rate"] = round(100 * b["wins"] / b["n"], 1) if b["n"] else 0.0
    points, dd = curve(rows)
    return {
        "n": len(rows),
        "total_r": round(sum(r["R"] for r in rows), 3),
        "avg_r": round(sum(r["R"] for r in rows) / len(rows), 3) if rows else 0.0,
        "win_rate": round(100 * sum(1 for r in rows if r["R"] > 0) / len(rows), 1) if rows else 0.0,
        "max_drawdown_r": dd,
        "by_year": dict(sorted(by_year.items())),
    }


def main():
    data = load()
    rows = trades(data)
    out = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "window": {"start": START, "end": str(date.today())},
        "universe": sorted(data),
        "params": PARAMS,
        "fee_bps": FEE_BPS,
        "note": "Reconstructed on historical bars by the same engine as the walk-forward. Not traded "
                "live and never to be described as forward evidence.",
        "summary": summarise(rows),
        # the two rules are different propositions and must never be pooled in public: the long rule
        # is 456 trades and the short filter is 16, so a combined average describes neither
        "by_side": {side: summarise([r for r in rows if r["side"] == side])
                    for side in ("long", "short")},
        "curve": curve(rows)[0],
        "trades": rows,
    }
    if "--print" in sys.argv:
        print(json.dumps(out["summary"], indent=1))
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f)
    s = out["summary"]
    print(f"wrote {OUT}: {s['n']} trades, {s['avg_r']:+.3f}R average, {s['total_r']:+.1f}R total, "
          f"{s['win_rate']:.0f}% wins, worst drawdown {s['max_drawdown_r']:.1f}R")


if __name__ == "__main__":
    main()
