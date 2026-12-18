#!/usr/bin/env python3
"""Daily paper portfolio report. Read only: it never places, changes or closes anything.

Run by cron at 23:30 server time. Writes:
  reports/YYYY-MM-DD.md   the report for that day
  reports/latest.md       copy of the most recent report
  reports/history.csv     one row per day, for the equity curve
"""
import csv
import json

from units import trade_r
import os
import sys
import urllib.request
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(BASE, "reports")
SYM = {"NVDA": "NVDA", "SPY": "SPY", "C25": "^OMXC25", "GLD": "GLD",
       "BTC-PERP": "BTC-USD", "BTCEUR": "VBTC.DE", "MES": "ES=F", "NQ": "NQ=F"}
TIME_STOP = {"sprint-dip": 3, "momo-short": 5}


def load(name, default=None):
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        return default
    with open(p) as f:
        return json.load(f)


def rows():
    p = os.path.join(BASE, "trades.csv")
    if not os.path.exists(p):
        return []
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def wl():
    with open(os.path.join(BASE, "whitelist.csv"), newline="") as f:
        return {r["instrument"]: r for r in csv.DictReader(f)}


def quote(sym):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=1d&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]["meta"]
    return float(d["regularMarketPrice"])


def main():
    c = load("config.json", {})
    eq0 = float(c.get("equity_dkk", 500))
    fx = quote("DKK=X")
    W = wl()
    all_rows = rows()
    open_rows = [r for r in all_rows if r["status"] == "open"]
    closed = [r for r in all_rows if r["status"] == "closed"]

    lines = []
    flags = []
    total_unreal = 0.0
    moves = []
    per_strat = {}

    for r in open_rows:
        cur = (W.get(r["instrument"]) or {}).get("currency", "USD")
        conv = fx if cur == "USD" else 1.0
        try:
            px = quote(SYM.get(r["instrument"], r["instrument"]))
        except Exception as e:
            flags.append(f"no quote for {r['instrument']}: {e}")
            continue
        side = 1 if r["side"] == "long" else -1
        entry = float(r["entry"])
        qty = float(r["qty"])
        mv = (px / entry - 1) * 100 * side
        pnl = (px - entry) * qty * side * conv
        total_unreal += pnl
        moves.append(mv)
        stop = float(r["stop"]) if r.get("stop") else None
        dist = ((px - stop) / px * 100 * side) if stop else None
        risk = abs(entry - stop) * qty * conv if stop else None
        held = (date.today() - datetime.strptime(r["opened"], "%Y-%m-%d").date()).days
        lev = float(r["leverage"] or 1)
        if lev > 1:
            liq = entry * (1 - 1.0 / lev + 0.005) if r["side"] == "long" else entry * (1 + 1.0 / lev - 0.005)
            to_liq = f"{abs(px - liq) / px * 100:.2f}%"
            if abs(px - liq) / px < 0.03:
                flags.append(f"near liquidation: {r['instrument']} {to_liq} from {liq:.2f}")
        else:
            to_liq = "-"
        s = per_strat.setdefault(r.get("strategy") or "-", {"n": 0, "mv": [], "pnl": 0.0})
        s["n"] += 1
        s["mv"].append(mv)
        s["pnl"] += pnl
        # the same position in R: the unit this desk publishes, derived from prices rather than from a balance
        move_r = ((px / entry - 1) * side) / 0.10 if entry else 0.0
        s.setdefault("rv", []).append(move_r)
        s.setdefault("risk", []).append(move_r)

        if stop and dist is not None and dist <= 0:
            flags.append(f"STOP BREACHED: {r['instrument']} at {px}, stop {stop}")
        if r.get("strategy") in TIME_STOP and held >= TIME_STOP[r["strategy"]]:
            flags.append(f"TIME STOP: {r['instrument']} held {held} days, rule says {TIME_STOP[r['strategy']]}")
        if dist is not None and 0 < dist < 1.0:
            flags.append(f"close to stop: {r['instrument']} {dist:.2f}% away")

        rr = f"{mv/dist:.2f}R" if dist and dist > 0 else "-"
        lines.append(f"| {r['id']} | {r.get('strategy','-'):<11} | {r['instrument']:<8} | {r['side']:<5} "
                     f"| {entry:>10.2f} | {px:>10.2f} | {mv:>+7.2f}% | {rr:>6} "
                     f"| {(f'{dist:.2f}%' if dist else '-'):>7} | {to_liq:>7} | {held:>4}d |")

    try:
        import units as _units
        _book = _units.book_r(all_rows)
    except Exception:
        _book = {"n": 0, "total": 0.0, "mean": 0.0, "win_pct": 0.0, "best": 0.0, "worst": 0.0}
    realised = sum(float(r["pnl_dkk"] or 0) for r in closed)
    fees = sum(float(r["fees_dkk"] or 0) for r in closed)
    equity = eq0 + realised + total_unreal
    peak = eq0
    eq_hist = os.path.join(REP, "history.csv")
    if os.path.exists(eq_hist):
        with open(eq_hist, newline="") as f:
            for h in csv.DictReader(f):
                peak = max(peak, float(h["equity_dkk"]))
    dd = (equity / peak - 1) * 100 if peak else 0.0
    kill = c.get("kill_switch_drawdown_pct", 50)
    if dd <= -kill:
        flags.append(f"KILL SWITCH: drawdown {dd:.1f}% against {kill}% limit")

    month = date.today().strftime("%Y-%m")
    trips = len([r for r in closed if (r.get("closed") or "").startswith(month)])

    out = [f"# Paper portfolio, {date.today().isoformat()}",
           f"_generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by cron, read only_", "",
           f"Closed **{len(closed)} trades in {_book['total']:+.2f}R** ({_book['mean']:+.2f}R a trade, "
           f"{_book['win_pct']:.0f}% winners, best {_book['best']:+.2f}R, worst {_book['worst']:+.2f}R)  "
           f"|  open {len(open_rows)}  |  drawdown from the R peak {dd:+.1f}%", "",
           f"Open positions {len(open_rows)}  |  closed {len(closed)}  |  round trips this month {trips}"
           f"/{c.get('max_round_trips_per_month','-')}", "",
           "| id | strategy | instrument | side | entry | last | move | R | to stop | to liq | held |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    out += lines if lines else ["| - | - | no open positions | | | | | | | | |"]
    out += ["", "## By strategy", ""]
    for k, s in sorted(per_strat.items()):
        avg = sum(s["mv"]) / len(s["mv"]) if s["mv"] else 0
        rv = s.get("rv") or [0.0]
        out.append(f"- **{k}**: {s['n']} open, average move {avg:+.2f}%, unrealised "
                   f"{sum(rv) / len(rv):+.2f}R on average")
    sw = c.get("sweep") or {}
    if sw.get("enabled"):
        due = max(0.0, realised) * sw.get("pct_of_realised", 0) / 100.0
        out += ["", "## Reserve sweep", "",
                f"- {sw.get('pct_of_realised')}% of realised gains at month end: **{due:,.0f} due** "
                f"(realised {realised:+,.0f}). Stated in the ledger's own unit, not in an account balance: "
                f"there is no account, only a notional."]
    try:
        import audit
        rs_, w_ = audit.rows(), audit.wl()
        out += ["", "## Sleeves", "", audit.render(audit.attribution(rs_, w_))]
        probs = audit.integrity(rs_, w_)
        if probs:
            out += ["", "### Integrity problems"] + [f"- {p}" for p in probs]
    except Exception as e:
        out += ["", f"_(sleeve attribution unavailable: {e})_"]
    out += ["", "## Flags", ""]
    out += [f"- {f}" for f in flags] if flags else ["- none"]
    out += ["", "## Process", "",
            "No action is taken by this report. Position changes only happen through a reviewed decision,",
            "and only after the venue facts in whitelist.csv are verified."]

    os.makedirs(REP, exist_ok=True)
    text = "\n".join(out) + "\n"
    open(os.path.join(REP, f"{date.today().isoformat()}.md"), "w").write(text)
    open(os.path.join(REP, "latest.md"), "w").write(text)
    new = not os.path.exists(eq_hist)
    with open(eq_hist, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "equity_dkk", "unrealised_dkk", "realised_dkk", "open_positions", "flags"])
        w.writerow([date.today().isoformat(), f"{equity:.2f}", f"{total_unreal:.2f}",
                    f"{realised:.2f}", len(open_rows), len(flags)])
    print(text)


if __name__ == "__main__":
    main()
