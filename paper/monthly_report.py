#!/usr/bin/env python3
"""Month-end report for the paper desk. Deterministic, no model, no tokens.

Answers the questions that actually matter after a month: did we make money, did the fees eat it,
did either sleeve work, and did we beat simply holding the index or the coin?

Writes /srv/library/30-analysis/monthly/YYYY-MM.md and posts a short version to Discord.
Usage: ./monthly_report.py [--dry]
"""
import csv
import json
import os
import sys
import urllib.request
from datetime import date

BASE = os.path.dirname(os.path.abspath(__file__))
LIB = "/srv/library"
OUT = os.path.join(LIB, "30-analysis", "monthly")
DRY = "--dry" in sys.argv
BENCH = {"C25 (Denmark)": "^OMXC25", "S&P 500": "^GSPC", "Bitcoin": "BTC-USD"}


def rows():
    return list(csv.DictReader(open(os.path.join(BASE, "trades.csv"))))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def month_bounds(d=None):
    d = d or date.today()
    first = d.replace(day=1)
    return first.isoformat(), d.isoformat()


def bench_return(sym, first, last):
    """Move between the first trading day of the month and the last print."""
    try:
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d"
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)["chart"]["result"][0]
        q = d["indicators"]["quote"][0]
        ts = d["timestamp"]
        pts = [(date.fromtimestamp(t).isoformat(), c) for t, c in zip(ts, q["close"]) if c]
        in_month = [p for p in pts if first <= p[0] <= last]
        if len(in_month) < 2:
            return None
        return (in_month[-1][1] / in_month[0][1] - 1) * 100
    except Exception:
        return None


def main():
    first, last = month_bounds()
    rs = rows()
    wl = {r["instrument"]: r for r in csv.DictReader(open(os.path.join(BASE, "whitelist.csv")))}
    closed = [r for r in rs if r["status"] == "closed" and first <= (r.get("closed") or "") <= last]
    opened = [r for r in rs if first <= (r.get("opened") or "") <= last]
    gross = sum(num(r["pnl_dkk"]) + num(r["fees_dkk"]) for r in closed)
    fees = sum(num(r["fees_dkk"]) for r in closed)
    net = sum(num(r["pnl_dkk"]) for r in closed)
    wins = [r for r in closed if num(r["pnl_dkk"]) > 0]

    sleeves = {}
    for r in closed:
        ac = (wl.get(r["instrument"]) or {}).get("asset_class", "")
        s = "crypto" if ac.startswith("crypto") else "equity/index"
        d = sleeves.setdefault(s, dict(n=0, w=0, net=0.0, fees=0.0))
        d["n"] += 1
        d["w"] += 1 if num(r["pnl_dkk"]) > 0 else 0
        d["net"] += num(r["pnl_dkk"])
        d["fees"] += num(r["fees_dkk"])

    try:
        import units as _units
        _b = _units.book_r(closed)
    except Exception:
        _b = {"n": 0, "total": 0.0, "mean": 0.0, "win_pct": 0.0, "best": 0.0, "worst": 0.0}
    try:
        hist = list(csv.DictReader(open(os.path.join(BASE, "reports", "history.csv"))))
        eq_now = num(hist[-1]["equity_dkk"])
        peak = max(num(h["equity_dkk"]) for h in hist)
        dd = (eq_now / peak - 1) * 100
    except Exception:
        eq_now, dd = float(cfg.get("equity_dkk", 500)) + net, 0.0
    cfg = json.load(open(os.path.join(BASE, "config.json")))

    lines = [f"# {first[:7]} in review", "",
             f"_{len(closed)} trades closed, {len(opened)} opened, "
             f"{cfg.get('max_round_trips_per_month','-')} round trips allowed per month_", "",
             "## Money", "",
             f"- Closed **{_b['n']} trades, {_b['total']:+.2f}R** "
             f"({_b['mean']:+.2f}R a trade, {_b['win_pct']:.0f}% winners)",
             f"- Best trade **{_b['best']:+.2f}R**, worst **{_b['worst']:+.2f}R**",
             f"- Fees paid inside those trades are already charged in R, at 9 bps a side",
             f"- Hit rate **{(len(wins) / len(closed) * 100) if closed else 0:.0f}%** "
             f"({len(wins)} of {len(closed)})", ""]
    lines += ["## Sleeves", "", "| sleeve | closed | win rate | fees | net |", "|---|---|---|---|---|"]
    for s, d in sorted(sleeves.items()):
        lines.append(f"| {s} | {d['n']} | {d['w'] / d['n'] * 100:.0f}% | {d['fees']:.0f} | {d['net']:+.0f} |")
    book_ret = (net / (eq_now - net) * 100) if (eq_now - net) else 0.0
    lines += ["", "## Did we beat holding it", "",
              f"- Our book returned **{book_ret:+.1f}%** on the money at risk (realised only)", ""]
    for name, sym in BENCH.items():
        r = bench_return(sym, first, last)
        if r is not None:
            verdict = "beat it" if book_ret > r else "did not"
            lines.append(f"- {name} moved {r:+.1f}%, so we {verdict}")
    lines += ["", "## Every closed trade", ""]
    for r in closed:
        lines.append(f"- #{r['id']} {r['instrument']} {r['side']} {r['entry']} to {r['exit']}: "
                     f"{num(r['pnl_dkk']):+.0f} DKK net, {(r.get('exit_reason') or 'unrecorded')}")
    if not closed:
        lines.append("- none closed this month")
    text = "\n".join(lines) + "\n"

    if not DRY:
        os.makedirs(OUT, exist_ok=True)
        open(os.path.join(OUT, f"{first[:7]}.md"), "w").write(text)
    print(text)
    try:
        from alert import send
        short = (f"**{first[:7]} in review.** {len(closed)} trades closed for **{_b['total']:+.2f}R** "
                 f"({_b['mean']:+.2f}R a trade, {_b['win_pct']:.0f}% winners), fees charged inside "
                 f"those Rs at 9 bps a side. "
                 f"Full breakdown in the Library.")
        send(short, key=f"monthly:{first[:7]}")
    except Exception as e:
        print(f"(not posted: {e})")


if __name__ == "__main__":
    main()
