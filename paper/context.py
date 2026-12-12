#!/usr/bin/env python3
"""One panel that puts the numbers and the news in the same place before a trade is proposed.

The measured filters are in here, and so is the thing no backtest can see. It is deliberately
descriptive: every line is arithmetic on something we fetched, and it says which filter is
evidence-backed and which is just a rule of thumb, so it cannot quietly become a guru.

  ./context.py            the panel
  ./context.py --line     one line for the daily brief
"""
import json
import os
import sys
from datetime import date

BASE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(BASE, "reports")


def book():
    import csv
    try:
        rows = list(csv.DictReader(open(os.path.join(BASE, "trades.csv"))))
    except Exception:
        return "book unreadable", []
    open_t = [r for r in rows if r["status"] == "open"]
    try:
        hist = list(csv.DictReader(open(os.path.join(REP, "history.csv"))))
        eq = float(hist[-1]["equity_dkk"])
    except Exception:
        eq = 500.0
    return eq, open_t


def market(sym):
    """Price, distance from the 20-day high and low, and RSI, from the daily brief's own fetch."""
    import daily_brief as db
    d = db.stats(sym)
    if not d:
        return None
    bars = db.series(sym, "3mo")
    highs = [b[0] for b in bars][-20:]
    lows = [b[1] for b in bars][-20:]
    px = d["px"]
    return {
        "px": px,
        "d1": d["d1"],
        "rsi": d["rsi"],
        "below20h": (px / max(highs) - 1) * 100,
        "above20l": (px / min(lows) - 1) * 100,
    }


def funding(coin):
    try:
        import positioning
        s = positioning.read(coin)
        return s["funding_24h"] * 100, s["funding_apr"]
    except Exception:
        return None, None


def regime():
    """Where the market sits against its own 200-day average, which is what the regime split used."""
    import daily_brief as db
    try:
        bars = db.series("BTC-USD", "1y")
        closes = [b[2] for b in bars]
        if len(closes) < 200:
            return None
        ma = sum(closes[-200:]) / 200
        return {"ma200": ma, "px": closes[-1], "below": closes[-1] < ma,
                "gap": (closes[-1] / ma - 1) * 100}
    except Exception:
        return None


def news():
    p = os.path.join(REP, f"news-{date.today()}.md")
    if not os.path.exists(p):
        return None, []
    lines = [l.strip() for l in open(p).read().splitlines() if l.strip().startswith(("-", "*"))]
    return len(lines), lines[:3]


def posture(m, f24, n_hot):
    """Plain words. Each verdict names the evidence it stands on, or says there is none."""
    bits = []
    if f24 is None:
        bits.append("funding unreadable, so no read on crowding")
    elif f24 > 0:
        bits.append(f"longs are paying funding ({f24:+.3f}%/day), which is the half of the tested "
                    "sample where shorts did least badly (+0.40R against -0.34R)")
    else:
        bits.append(f"shorts are paying funding ({f24:+.3f}%/day), which is the half where the short "
                    "rule measured -0.34R. Stand aside from new shorts")
    if m:
        if -12 <= m["below20h"] <= -7:
            bits.append(f"price is {m['below20h']:.1f}% below its 20-day high, inside the best tested "
                        "band (7-12% below). +0.52R in that quintile against +0.08 for all days")
        elif m["below20h"] < -12:
            bits.append(f"price is {m['below20h']:.1f}% below its 20-day high, deeper than the best "
                        "band. The extreme bucket was weaker (+0.14R), so this is not a free shot")
        elif m["below20h"] > -3:
            bits.append(f"price is only {m['below20h']:.1f}% below its 20-day high, the worst tested "
                        "band. Do not short a bounce into the high")
        else:
            bits.append(f"price is {m['below20h']:.1f}% below its 20-day high, a middle band with no "
                        "measured edge either way")
    if n_hot is None:
        bits.append("no news sweep saved today")
    elif n_hot >= 3:
        bits.append(f"{n_hot} hot headlines this morning: size down or wait, because none of the "
                    "statistics above knows what is in them")
    else:
        bits.append(f"{n_hot} hot headlines, nothing that overrides the numbers")
    return bits


def panel():
    eq, open_t = book()
    lines = [f"**Context, {date.today():%a %d %b}**", ""]
    for coin, sym in (("BTC", "BTC-USD"), ("ETH", "ETH-USD")):
        m = market(sym)
        f24, fapr = funding(coin)
        if not m:
            lines.append(f"{coin}: no price read")
            continue
        fund_txt = "funding unknown" if f24 is None else f"funding {f24:+.3f}%/day ({fapr:+.0f}%/yr)"
        rsi_txt = f"RSI {m['rsi']:.0f}" if m["rsi"] is not None else "RSI n/a"
        lines.append(f"{coin} {m['px']:,.0f} ({m['d1']:+.1f}% today), {rsi_txt}, "
                     f"{m['below20h']:+.1f}% from 20d high, {fund_txt}")
    r = regime()
    if r:
        lines.append("")
        lines.append(f"Regime: BTC is {abs(r['gap']):.1f}% {'below' if r['below'] else 'above'} its "
                     f"200-day average ({r['ma200']:,.0f}). Breakout longs averaged +0.47R in every "
                     "regime cell tested, including market below the average; breakout shorts only "
                     "paid when the coin was above its own average while the market was below (+0.86R, "
                     "but only 18 trades, so treat it as a hint)")
    n_hot, heads = news()
    lines.append("")
    lines.append(f"News: {'no sweep today' if n_hot is None else str(n_hot) + ' hot items'}")
    for h in heads:
        lines.append(f"  {h[:110]}")
    lines += ["", "**Posture**"]
    for b in posture(market("BTC-USD"), funding("BTC")[0], n_hot):
        lines.append(f"- {b}")
    lines.append("")
    if open_t:
        for r in open_t:
            lines.append(f"Book: #{r['id']} {r['side']} {r['instrument']} at {float(r['entry']):,.0f}, "
                         f"stop {r['stop'] or 'none'}, equity {eq:,.0f} DKK")
    else:
        lines.append(f"Book: flat, equity {eq:,.0f} DKK")
    lines.append("")
    lines.append("Filters marked from the tested sample are evidence; anything else here is a rule "
                 "of thumb and says so.")
    return "\n".join(lines)


def line():
    m = market("BTC-USD")
    f24, _ = funding("BTC")
    n_hot, _ = news()
    if not m:
        return "**Context**  no read"
    f = "funding ?" if f24 is None else f"funding {f24:+.2f}%/day"
    r = regime()
    reg = "" if not r else f", {'below' if r['below'] else 'above'} 200dma {abs(r['gap']):.1f}%"
    return (f"**Context**  BTC {m['below20h']:+.0f}% from 20d high, {f}{reg}, "
            f"{'no news file' if n_hot is None else str(n_hot) + ' hot headlines'}")


if __name__ == "__main__":
    print(line() if "--line" in sys.argv else panel())
