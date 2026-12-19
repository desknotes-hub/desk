#!/usr/bin/env python3
"""Fund B: a forward-only paper account on the desk's own breakout stack, separate from Fund A.

Fund A (fund.py) is the pump.fun launch book and it is not touched by this file. Fund B trades the
long-only daily breakout that rules.py already scans, but only the filtered subset: an expanded signal
bar (range >= 1.806x the mean of the twenty before it) and trend alignment (close no more than 9.39%
below its own 200-day average). Both thresholds were chosen by rule_lab.py on 2022-2024 and then
reported untouched on 2025-2026.

What the filter earned in the lab (rule_lab.py --filter, reports/rule_lab.json):
  fit 2022-2024     168 trades, +1.035R mean, 35.1% win
  holdout 2025-2026  83 trades, +0.864R mean, 30.1% win
  unfiltered holdout 420 trades, +0.007R mean, 24.5% win
The median trade is still a -1R stop: the mean is carried by a few large winners, which is why the
account is sized in R and not by conviction.

Account rules, fixed here and never edited to fit results:
  notional      0.5 SOL at START, compounding on closed trades only
  risk per trade 5% of current equity (so a stop costs 0.05R of the account, position = 5x the risk)
  entry         the live price rules.py logged at its 01:10 scan (column px), not the stale close
  exit          10% stop, close below the prior 10-day low, or a 60-day cap, 18 bps round trip
  concurrency   at most 6 open positions, first-come in date order

Only signals dated on or after START count. Nothing before it is backfilled, so this sleeve has no
in-sample tail and its first real evidence arrives one trade at a time.

  ./fundb.py report   rebuild from reports/signal_log.jsonl and write reports/fundb.json
  ./fundb.py show     print the stored report, rebuilding if missing
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from multi_asset_test import klines

START = "2026-12-19"
INITIAL_SOL = 0.5
RISK_PCT = 5.0
STOP_PCT = 10.0
EXIT_N = 10
MAX_DAYS = 60
MAX_OPEN = 6
FEE_R = 0.0018 / (STOP_PCT / 100)     # 18 bps round trip expressed in R
EXPANSION_CUT = 1.806
ABOVE200_CUT = -9.39
LOG = os.path.join(BASE, "reports", "signal_log.jsonl")
OUT = os.path.join(BASE, "reports", "fundb.json")


def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def bars_for(sym):
    end = int(datetime.now(timezone.utc).timestamp() * 1000)
    return klines(sym, ms("2020-06-01"), end)


def above200_at(bars, when, close):
    """Logged close versus the mean of the 200 completed closes before the signal date.

    Deliberately uses only bars that had closed when rules.py scanned at 01:10, plus the close it
    recorded itself: the alignment has to be something the desk could have known that morning.
    """
    seen = [b for b in bars if b[0] < when]
    if len(seen) < 200:
        return None
    sma = sum(float(b[4]) for b in seen[-200:]) / 200
    return round((close / sma - 1) * 100, 2) if sma else None


def resolve(entry_px, entry_ms, bars):
    """Verbatim the exits sleeve_resolve.py uses, so the two sleeves answer with the same ruler."""
    stop = entry_px * (1 - STOP_PCT / 100)
    fwd = [b for b in bars if b[0] > entry_ms]
    for i, b in enumerate(fwd):
        hi, lo, close = float(b[2]), float(b[3]), float(b[4])
        if lo <= stop:
            return -1.0 - FEE_R, i + 1, "stop", close
        if i >= EXIT_N - 1:
            prior_low = min(float(x[3]) for x in fwd[max(0, i - EXIT_N + 1): i + 1])
            if close < prior_low:
                return (close - entry_px) / (entry_px * STOP_PCT / 100) - FEE_R, i + 1, "exit_10d", close
        if i + 1 >= MAX_DAYS:
            return (close - entry_px) / (entry_px * STOP_PCT / 100) - FEE_R, i + 1, "cap", close
    if fwd:
        close = float(fwd[-1][4])
        return None, len(fwd), "open", close
    return None, 0, "open", entry_px


def signals():
    rows = []
    if not os.path.exists(LOG):
        return rows
    with open(LOG) as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("sig_long") and r.get("date", "") >= START:
                rows.append(r)
    rows.sort(key=lambda r: (r["date"], r["inst"]))
    return rows


def build():
    rows = signals()
    cache, tickets = {}, []
    for r in rows:
        sym = r["sym"]
        if sym not in cache:
            try:
                cache[sym] = bars_for(sym)
            except Exception as e:
                print(f"  {sym}: no bars ({e})", file=sys.stderr)
                cache[sym] = []
        bars = cache[sym]
        when = ms(r["date"])
        align = above200_at(bars, when, float(r["close"]))
        keep = (r.get("expansion") is not None and r["expansion"] >= EXPANSION_CUT
                and align is not None and align >= ABOVE200_CUT)
        tickets.append({**{k: r.get(k) for k in ("date", "sym", "inst", "close", "px", "expansion")},
                        "above200": align, "kept": bool(keep)})

    cash = INITIAL_SOL
    taken, skipped = [], []
    open_n = 0
    for t in [t for t in tickets if t["kept"]]:
        if open_n >= MAX_OPEN:
            skipped.append({**t, "why": "cap"})
            continue
        bars = cache[t["sym"]]
        entry_px, entry_ms = float(t["px"]), ms(t["date"])
        R, days, why, last = resolve(entry_px, entry_ms, bars)
        risk_sol = cash * RISK_PCT / 100.0
        if R is None:
            mark_R = (last - entry_px) / (entry_px * STOP_PCT / 100) - FEE_R
            open_n += 1
            taken.append({**t, "entry_px": entry_px, "R": round(mark_R, 3), "mark_R": round(mark_R, 3),
                          "days": days, "why": "open", "risk_sol": round(risk_sol, 5),
                          "net_sol": round(mark_R * risk_sol, 5), "closed": False})
            continue
        cash += R * risk_sol
        exit_at = datetime.fromtimestamp(entry_ms / 1000, timezone.utc) + timedelta(days=days)
        taken.append({**t, "entry_px": entry_px, "R": round(R, 3), "days": days, "why": why,
                      "exit_at": exit_at.isoformat(timespec="seconds"),
                      "risk_sol": round(risk_sol, 5), "net_sol": round(R * risk_sol, 5), "closed": True})

    closed = [t for t in taken if t["closed"]]
    rs = [t["R"] for t in closed]
    report = {
        "fund": "B: filtered breakout long, forward only",
        "start": START, "generated": str(datetime.now(timezone.utc))[:19],
        "params": {"initial_sol": INITIAL_SOL, "risk_pct": RISK_PCT, "stop_pct": STOP_PCT,
                   "exit_n": EXIT_N, "max_days": MAX_DAYS, "max_open": MAX_OPEN,
                   "expansion_cut": EXPANSION_CUT, "above200_cut": ABOVE200_CUT,
                   "lab": {"fit": {"n": 168, "mean": 1.035, "win_pct": 35.1},
                           "holdout": {"n": 83, "mean": 0.864, "win_pct": 30.1},
                           "unfiltered_holdout": {"n": 420, "mean": 0.007, "win_pct": 24.5}}},
        "signals_seen": len(rows), "kept": len(taken) + len(skipped), "skipped_cap": len(skipped),
        "closed": len(closed), "open": len(taken) - len(closed),
        "mean_r": round(sum(rs) / len(rs), 3) if rs else None,
        "win_pct": round(100 * sum(1 for x in rs if x > 0) / len(rs), 1) if rs else None,
        "total_r": round(sum(rs), 3) if rs else 0.0,
        "equity_sol": round(cash, 5), "tickets": taken, "skipped": skipped,
        "note": "Fund A (fund.py, pump launches) is a separate book and is never pooled with this one.",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(report, open(OUT, "w"), indent=1)
    return report


def show(r):
    print(f"Fund B {r['start']}: equity {r['equity_sol']:.4f} SOL from {r['params']['initial_sol']} "
          f"({(r['equity_sol'] / r['params']['initial_sol'] - 1) * 100:+.2f}%)")
    print(f"  signals {r['signals_seen']}, kept {r['kept']}, closed {r['closed']}, open {r['open']}"
          + (f", refused by cap {r['skipped_cap']}" if r['skipped_cap'] else ""))
    if r["closed"]:
        print(f"  mean {r['mean_r']:+.3f}R over {r['closed']}, win {r['win_pct']}%, "
              f"total {r['total_r']:+.2f}R")
    else:
        print("  no closed trades yet: the sleeve starts counting from the first filtered signal")


if __name__ == "__main__":
    rep = build()
    show(rep)
    print(f"wrote {OUT}")
    sys.exit(0)
