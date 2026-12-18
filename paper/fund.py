#!/usr/bin/env python3
"""A paper 0.5 SOL bootstrap account, run on one fixed rule and judged forward only.

The goal is to try to build 0.5 SOL, not to prove we can predict every launch. That makes the shape of the
account different from the variant table: tickets are small, there is no target capping the tail, and the
only reason to take a ticket is the one detection feature that survived a two-halves split (low volume per
trade at detection).

Rule, fixed at START and never edited to fit the results:
  entry   launch passes pump.ENTRY_GATE and vol_per_trade <= 22.2
  stake   0.01 SOL per ticket (2% of the starting balance), max 10 open at once
  exit    stop -50%, no take profit, time exit 60 minutes

  ./fund.py report   rebuild the account from the observed ledger and write reports/fund.json
  ./fund.py show     print the last report, rebuilding if there is none
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import pump as P

START = "2026-12-18T20:55:00+00:00"
INITIAL_SOL = 0.5
STAKE_SOL = 0.01
MAX_OPEN = 10
RULE = {**P.ENTRY_GATE, "entry_min_age": 0, "vol_per_trade_max": 22.2,
        "tp": None, "stop": -0.50, "max_hold_min": 60}
REPORT = os.path.join(BASE, "reports", "fund.json")


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def build():
    entries = P._entries()
    tickets = []
    for e in entries:
        t = P.replay(RULE, e.get("series") or [], since=START)
        if not t:
            continue
        try:
            et = ts(t["at"])
        except Exception:
            continue
        xt = et + timedelta(minutes=max(0.0, t.get("held_min") or 0))
        tickets.append({
            "mint": e.get("mint"), "name": e.get("name"), "entry_at": t["at"],
            "exit_at": xt.isoformat(timespec="seconds"), "entry_fdv": e.get("fdv"),
            "vol_per_trade": e.get("vol_per_trade"), "outcome": t["outcome"],
            "held_min": t.get("held_min"), "mfe": t.get("mfe"), "net": t["net"],
        })
    tickets.sort(key=lambda r: r["entry_at"])

    cash = INITIAL_SOL
    open_pos = []          # list of (exit_time, ticket)
    closed = []
    skipped = 0
    peak_equity = INITIAL_SOL
    max_dd = 0.0
    for tk in tickets:
        et = ts(tk["entry_at"])
        # settle positions that closed before this entry
        keep = []
        for xt, pos in sorted(open_pos, key=lambda x: x[0]):
            if xt <= et:
                cash += STAKE_SOL * (1 + pos["net"])
                pos["closed_at"] = xt.isoformat(timespec="seconds")
                pos["stake"] = STAKE_SOL
                closed.append(pos)
            else:
                keep.append((xt, pos))
        open_pos = keep
        if len(open_pos) >= MAX_OPEN or cash < STAKE_SOL:
            skipped += 1
            continue
        cash -= STAKE_SOL
        xt = ts(tk["exit_at"])
        open_pos.append((xt, {**tk, "stake": STAKE_SOL}))
        equity = cash + len(open_pos) * STAKE_SOL
        peak_equity = max(peak_equity, equity)
        max_dd = min(max_dd, equity - peak_equity)

    # close everything still marked open at the ledger edge, so the report has a single balance
    open_equity = 0.0
    for xt, pos in sorted(open_pos, key=lambda x: x[0]):
        cash += STAKE_SOL * (1 + pos["net"])
        pos["closed_at"] = "open (marked)"
        pos["stake"] = STAKE_SOL
        closed.append(pos)
    equity = cash
    peak_equity = max(peak_equity, equity)
    max_dd = min(max_dd, equity - peak_equity)

    wins = [r for r in closed if r["net"] > 0]
    out = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "start": START, "initial_sol": INITIAL_SOL, "stake_sol": STAKE_SOL, "max_open": MAX_OPEN,
        "rule": RULE,
        "equity_sol": round(equity, 4),
        "return_pct": round(100 * (equity / INITIAL_SOL - 1), 2),
        "max_drawdown_pct": round(100 * max_dd / INITIAL_SOL, 2),
        "closed": len(closed), "wins": len(wins), "win_pct": round(100 * len(wins) / len(closed), 1) if closed else 0.0,
        "skipped_for_cap": skipped,
        "outcomes": {k: sum(1 for r in closed if r["outcome"] == k)
                     for k in ("take_profit", "stop", "time", "open", "vanished")},
        "trades": closed[-100:],
    }
    json.dump(out, open(REPORT, "w"), indent=1)
    return out


def show():
    d = build() if not os.path.exists(REPORT) else json.load(open(REPORT))
    print(f"fund: {d['equity_sol']} SOL from {d['initial_sol']} ({d['return_pct']:+.2f}%), "
          f"{d['closed']} closed, {d['win_pct']}% wins, max dd {d['max_drawdown_pct']}% "
          f"since {d['start']}")
    for r in d.get("trades", [])[-5:]:
        print(f"  {r['entry_at'][11:16]} {str(r['name'])[:30]:<30} {r['outcome']:<10} "
              f"net {r['net']:+.2f} held {r['held_min']}m")
    return d


ALERT_STATE = os.path.join(BASE, "reports", "fund_state.json")
REVIEW_CLOSED = 100
REVIEW_EQUITY = 0.35


def review_alert(d):
    """Shout once when the fund hits either review trigger agreed at START: 100 closed tickets or equity
    below 0.35 SOL (a 30% drawdown on the 0.5 start). One message per trigger, not per cron tick."""
    try:
        st = json.load(open(ALERT_STATE))
    except Exception:
        st = {}
    fired = []
    if d["closed"] >= REVIEW_CLOSED and not st.get("closed"):
        st["closed"] = True
        fired.append(f"fund review trigger: {d['closed']} closed tickets, equity {d['equity_sol']} SOL "
                     f"({d['return_pct']:+.1f}%), {d['win_pct']}% wins")
    if d["equity_sol"] < REVIEW_EQUITY and not st.get("equity"):
        st["equity"] = True
        fired.append(f"fund review trigger: equity {d['equity_sol']} SOL below {REVIEW_EQUITY}, "
                     f"{d['closed']} closed, max dd {d['max_drawdown_pct']}%")
    if fired:
        try:
            import alert
            for text in fired:
                alert.send(text, key="fund:review")
        except Exception as e:
            print(f"fund alert failed: {type(e).__name__}: {e}")
        json.dump(st, open(ALERT_STATE, "w"), indent=1)
    return fired


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    d = build() if cmd == "report" else show()
    if cmd == "report":
        print(f"fund: {d['equity_sol']} SOL from {d['initial_sol']} ({d['return_pct']:+.2f}%), "
              f"{d['closed']} closed, {d['win_pct']}% wins, max dd {d['max_drawdown_pct']}%")
        for line in review_alert(d):
            print(line)
