#!/usr/bin/env python3
"""Crowding check for the crypto perps: Hyperliquid funding, open interest, volume.

Funding is the one cost/income that never shows up in a fee line. On a perp, whoever
is on the crowded side pays the other side every hour. For our book that decides
whether a short is being paid to wait or bled while waiting, and for the human's own
larger BTC short it decides whether the trade has a tailwind.

Deterministic, public Hyperliquid data only, no key, no tokens.

Usage:
  ./positioning.py            human-readable block
  ./positioning.py --line     one line, for the daily brief
  ./positioning.py --snapshot append today's numbers to reports/positioning.csv
"""
import csv
import json
import os
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(BASE, "reports")
OUT = os.path.join(REP, "positioning.csv")
API = "https://api.hyperliquid.xyz/info"
COINS = ("BTC", "ETH")
FIELDS = ["date", "coin", "mark_usd", "funding_hr_pct", "funding_24h_pct", "funding_apr_pct",
          "oi_usd", "vol_24h_usd", "premium_pct"]


def post(body):
    req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def snapshot(coin):
    """One tick of everything Hyperliquid publishes for a coin."""
    d = post({"type": "metaAndAssetCtxs"})
    names = [a["name"] for a in d[0]["universe"]]
    ctx = d[1][names.index(coin)]
    mark = float(ctx["markPx"])
    return {
        "coin": coin,
        "mark": mark,
        "funding_hr": float(ctx["funding"]),
        "oi_usd": float(ctx["openInterest"]) * mark,
        "vol_24h_usd": float(ctx["dayNtlVlm"]),
        "premium": float(ctx["premium"]),
        "prev_day": float(ctx["prevDayPx"]),
    }


def funding_series(coin, days=8):
    """Hourly funding rates from the last N days, oldest first."""
    now = int(time.time() * 1000)
    f = post({"type": "fundingHistory", "coin": coin,
              "startTime": now - days * 86400 * 1000})
    return [float(x["fundingRate"]) for x in f if x.get("fundingRate") not in (None, "")]


def read(coin):
    s = snapshot(coin)
    rates = funding_series(coin)
    last24 = rates[-24:] if rates else [s["funding_hr"]]
    s["funding_24h"] = sum(last24)          # fraction paid over 24h
    s["funding_7d"] = sum(rates) / len(rates) if rates else s["funding_hr"]
    s["funding_apr"] = s["funding_7d"] * 24 * 365 * 100
    s["n_hist"] = len(rates)
    return s


def usd(x):
    for unit, div in (("bn", 1e9), ("m", 1e6), ("k", 1e3)):
        if abs(x) >= div:
            return f"{x / div:,.2f} {unit}"
    return f"{x:,.0f}"


def pct(x, places=3):
    """Rate as a percentage with an explicit sign, small numbers kept readable."""
    return f"{x * 100:+.{places}f}%"


def verdict(s):
    """Plain words for who is paying whom, and whether it is extreme."""
    f24 = s["funding_24h"]
    if abs(f24) < 0.0005:
        who = "funding is flat, so neither side is paying much"
    elif f24 > 0:
        who = f"longs pay shorts {pct(f24, 2)} a day"
    else:
        who = f"shorts pay longs {pct(-f24, 2)} a day"
    if f24 > 0.0015:
        tag = "crowded long"
    elif f24 < -0.0015:
        tag = "crowded short"
    else:
        tag = "not crowded either way"
    return who, tag


def own_legs(s):
    """What funding does to the open paper positions in this coin, in kroner."""
    try:
        rows = list(csv.DictReader(open(os.path.join(BASE, "trades.csv"))))
    except Exception:
        return []
    out = []
    for r in rows:
        if r["status"] != "open" or r["instrument"] != f"{s['coin']}-PERP":
            continue
        try:
            notional = float(r["notional_dkk"])
        except (TypeError, ValueError):
            continue
        side = 1 if r["side"] == "long" else -1
        # positive funding means longs pay shorts, so a long bleeds and a short earns. Stated as a share of
        # notional and in R, because the desk has no account to charge it to any more.
        pct = -s["funding_24h"] * side
        out.append(f"#{r['id']} {r['side']} funding {pct * 100:+.3f}% of notional a day "
                   f"({pct / 0.10:+.3f}R a day)")
    return out


def block():
    lines = ["**Crowding**"]
    for coin in COINS:
        try:
            s = read(coin)
        except Exception as e:
            lines.append(f"{coin}: no read ({e})")
            continue
        who, tag = verdict(s)
        lines.append(f"{coin} {s['mark']:,.0f} usd, {who} ({tag})")
        lines.append(f"  open interest {usd(s['oi_usd'])}, traded {usd(s['vol_24h_usd'])} in 24h, "
                     f"premium {pct(s['premium'], 3)} vs index")
        if s["n_hist"]:
            lines.append(f"  7-day average {pct(s['funding_7d'], 4)}/hr = {s['funding_apr']:+.1f}% a year")
        for leg in own_legs(s):
            lines.append(f"  our leg {leg}")
    return "\n".join(lines)


def line():
    """Compact enough for the daily brief: one line per coin, no tables."""
    bits = []
    for coin in COINS:
        try:
            s = read(coin)
        except Exception:
            continue
        who, tag = verdict(s)
        leg = ""
        mine = own_legs(s)
        if mine:
            leg = "; " + mine[0].split("=> ")[1]
        bits.append(f"{coin} funding {pct(s['funding_24h'], 2)}/day, {tag}{leg}")
    return "**Crowding**  " + "; ".join(bits) if bits else "**Crowding**  no data"


def append_snapshot():
    os.makedirs(REP, exist_ok=True)
    today = time.strftime("%Y-%m-%d")
    rows = []
    for coin in COINS:
        try:
            s = read(coin)
        except Exception:
            continue
        rows.append({"date": today, "coin": coin, "mark_usd": round(s["mark"], 2),
                     "funding_hr_pct": round(s["funding_hr"] * 100, 5),
                     "funding_24h_pct": round(s["funding_24h"] * 100, 5),
                     "funding_apr_pct": round(s["funding_apr"], 2),
                     "oi_usd": round(s["oi_usd"]),
                     "vol_24h_usd": round(s["vol_24h_usd"]),
                     "premium_pct": round(s["premium"] * 100, 5)})
    exists = os.path.exists(OUT)
    old = []
    if exists:
        old = [r for r in csv.DictReader(open(OUT)) if r["date"] != today]
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in old + rows:
            w.writerow(r)
    print(f"appended {len(rows)} rows for {today} -> {OUT}")


if __name__ == "__main__":
    if "--line" in sys.argv:
        print(line())
    elif "--snapshot" in sys.argv:
        append_snapshot()
    else:
        print(block())
