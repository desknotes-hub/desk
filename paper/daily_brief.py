#!/usr/bin/env python3
"""Short daily market brief. Deterministic, no model, no tokens.

Writes reports/brief-YYYY-MM-DD.md and reports/brief-latest.md, and posts the same text to
Discord if a webhook is configured. Every line is arithmetic on prices we fetched, so the
brief cannot flatter us or invent a narrative.

Usage: ./daily_brief.py [--dry]
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(BASE, "reports")
WATCH = {"S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "C25": "^OMXC25", "VIX": "^VIX",
         "BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD", "NEAR": "NEAR-USD",
         "US 10y": "^TNX", "USD/DKK": "DKK=X"}
DRY = "--dry" in sys.argv


def series(sym, rng="3mo"):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    bars = [(h, l, c) for h, l, c in zip(q["high"], q["low"], q["close"]) if h and l and c]
    return bars


def rsi(cl, n=14):
    if len(cl) < n + 2:
        return None
    g = sum(max(cl[i] - cl[i - 1], 0) for i in range(1, n + 1)) / n
    l = sum(max(cl[i - 1] - cl[i], 0) for i in range(1, n + 1)) / n
    for i in range(n + 1, len(cl)):
        ch = cl[i] - cl[i - 1]
        g = (g * (n - 1) + max(ch, 0)) / n
        l = (l * (n - 1) + max(-ch, 0)) / n
    return 100 - 100 / (1 + g / l) if l else 100.0


def stats(sym):
    b = series(sym)
    if len(b) < 25:
        return None
    cl = [x[2] for x in b]
    return dict(px=cl[-1], d1=(cl[-1] / cl[-2] - 1) * 100,
                d5=(cl[-1] / cl[-6] - 1) * 100, rsi=rsi(cl[-60:]))


def word(pct):
    """Signed percent, or 'flat' when it is noise. No arrows, no double words."""
    if abs(pct) < 0.15:
        return "flat"
    return f"{pct:+.1f}%"


def mood(vix, vix_d1):
    if vix is None:
        return "no read"
    if vix >= 30:
        return f"panic territory (VIX {vix:.0f})"
    if vix >= 25:
        return f"scared (VIX {vix:.0f})"
    if vix >= 20:
        return f"jumpy (VIX {vix:.0f}, {word(vix_d1)} today)"
    if vix >= 15:
        return f"calm (VIX {vix:.0f})"
    return f"sleepy (VIX {vix:.0f})"


def book():
    """One line on the paper book, in the plainest words available."""
    import csv
    try:
        rows = list(csv.DictReader(open(os.path.join(BASE, "trades.csv"))))
    except Exception:
        return "Your book: unreadable"
    open_t = [r for r in rows if r["status"] == "open"]
    closed = [r for r in rows if r["status"] == "closed"]
    realised = sum(float(r["pnl_dkk"] or 0) for r in closed)
    try:
        hist = list(csv.DictReader(open(os.path.join(BASE, "reports", "history.csv"))))
        eq = float(hist[-1]["equity_dkk"])
    except Exception:
        eq = float(cfg.get("equity_dkk", 500)) + realised
    try:
        import units
        book = units.book_r(rows)
        bits = [f"Your book: {book['n']} closed trades, {book['total']:+.2f}R in total, "
                f"{book['mean']:+.2f}R a trade, {book['win_pct']:.0f}% winners"]
    except Exception:
        bits = [f"Your book: {len(closed)} closed trades"]
    if not open_t:
        bits.append("nothing open right now")
    for r in open_t:
        pnl = float(r["pnl_dkk"] or 0)
        where = ""
        if r["stop"]:
            where = f", stop {float(r['stop']):,.0f}"
        bits.append(f"Open: {r['instrument']} {r['side']} at {float(r['entry']):,.0f}{where}")
    return ". ".join(bits) + "."


def main():
    today = date.today().isoformat()
    day = date.today().strftime("%a %d %b")
    st = {}
    for name, sym in WATCH.items():
        try:
            st[name] = stats(sym)
        except Exception as e:
            st[name] = None
            print(f"skip {name}: {e}")

    def row(label, name, extra=""):
        d = st.get(name)
        if not d:
            return f"{label:<10} no data"
        return (f"{label:<10} {d['px']:>9,.0f}   today {word(d['d1']):>7}   "
                f"week {word(d['d5']):>7}{extra}")

    simple = [f"**Market, {day}**", ""]
    simple.append("**Stocks**")
    for label, name in (("US large", "S&P 500"), ("US tech", "Nasdaq 100"), ("Denmark", "C25")):
        simple.append(row(label, name))
    simple += ["", "**Crypto**"]
    for label, name in (("Bitcoin", "BTC"), ("Ethereum", "ETH"), ("Solana", "SOL"), ("Near", "NEAR")):
        d = st.get(name)
        note = ""
        if d and d["rsi"] is not None and d["rsi"] < 25:
            note = "  (very oversold)"
        if d and d["rsi"] is not None and d["rsi"] > 75:
            note = "  (very overbought)"
        simple.append(row(label, name, note))
    v = st.get("VIX")
    simple += ["", f"**Mood**  {mood(v['px'], v['d1']) if v else 'no read'}"]
    t10, fx = st.get("US 10y"), st.get("USD/DKK")
    money = []
    if t10:
        money.append(f"US 10y {t10['px']:.2f}%")
    if fx:
        money.append(f"dollar {fx['px']:.2f} kr")
    if money:
        simple.append("**Money**  " + ", ".join(money))
    try:
        import positioning
        simple.append(positioning.line())
    except Exception as e:
        print(f"skip crowding: {e}")
    try:
        import context
        simple.append(context.line())
    except Exception as e:
        print(f"skip context: {e}")
    simple += ["", book(), ""]
    text = "\n".join(simple)

    detail = [f"# Market brief, {today}", "", text, "", "## Numbers behind it", "",
              "| market | last | 1 day | 5 days | RSI |", "|---|---|---|---|---|"]
    for name in WATCH:
        d = st.get(name)
        if d:
            detail.append(f"| {name} | {d['px']:,.2f} | {d['d1']:+.2f}% | {d['d5']:+.2f}% | "
                          f"{d['rsi']:.0f} |" if d["rsi"] is not None else
                          f"| {name} | {d['px']:,.2f} | {d['d1']:+.2f}% | {d['d5']:+.2f}% | - |")

    png = os.path.join(REP, "latest.png")
    venv = os.path.expanduser("~/.venv-chart/bin/python")
    if os.path.exists(venv):
        try:
            subprocess.run([venv, os.path.join(BASE, "chart.py"), "--out", png],
                           capture_output=True, timeout=120)
        except Exception as e:
            print(f"(chart failed: {e})")
    os.makedirs(REP, exist_ok=True)
    for p in (os.path.join(REP, f"brief-{today}.md"), os.path.join(REP, "brief-latest.md")):
        if not DRY:
            open(p, "w").write("\n".join(detail) + "\n")
    print(text)
    try:
        import positioning
        if not DRY:
            positioning.append_snapshot()
    except Exception as e:
        print(f"(no crowding snapshot: {e})")
    try:
        from alert import send, send_file
        send(text, key="brief")
        if os.path.exists(png):
            send_file(png, key="chart:" + today)
    except Exception as e:
        print(f"(not posted: {e})")


if __name__ == "__main__":
    main()
