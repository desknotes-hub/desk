#!/usr/bin/env python3
"""The one message the main Discord channel gets: news that matters, plus where the market sits.

the human 2026-12-26: "the newssweeps are good and a short simple summary on how we expect the market to
move the next few days based on data and news". So: the sweep headlines (if any cleared the filter),
then three numbers per major coin, then a stated lean and the exact level that would flip it.

Every input is printed next to the conclusion so a wrong call is visible rather than mysterious. No
caveat lines in the message itself: the human 2026-12-26, "stop adding stuff like Arithmetic, not a
prediction... it doesnt matter only 2 people see these for now".

Usage: ./outlook.py [--dry]
"""
import json
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(BASE, "reports")
DRY = "--dry" in sys.argv
COINS = ("BTC", "ETH", "SOL")
UA = {"Content-Type": "application/json", "User-Agent": "curl/8.5.0"}
INFO = "https://api.hyperliquid.xyz/info"
# Scheduled releases, with an impact rating the calendar provider assigns, not one I invented. Forex
# Factory publishes these two files openly; measured 2026-12-26, both answered 200 with no key.
# Only the current week is published as JSON (nextweek.json is a 404, measured 2026-12-26), which is
# why the post says "next 3 days" rather than guessing at next week.
CAL_URLS = ("https://nfs.faireconomy.media/ff_calendar_thisweek.json",)
CAL_CCY = {"USD", "EUR", "GBP", "JPY", "CNY"}   # the currencies that move what the desk holds
CAL_HOURS = float(os.environ.get("OUTLOOK_CAL_HOURS", 72))
# funding is charged every 8 hours, so a year is 3 * 365 periods
PERIODS_PER_YEAR = 3 * 365
CROWDED_LONG = 30.0          # annualised funding above this: longs are paying to stay long
CROWDED_SHORT = -5.0         # below this: shorts are paying, squeeze risk


def info(payload):
    req = urllib.request.Request(INFO, data=json.dumps(payload).encode(), headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def market():
    """Mark, 24h change, funding and open interest for the majors, in one request."""
    meta, ctxs = info({"type": "metaAndAssetCtxs"})[:2]
    at = {a["name"]: i for i, a in enumerate(meta["universe"])}
    out = {}
    for c in COINS:
        if c not in at:
            continue
        x = ctxs[at[c]]
        mark, prev = float(x["markPx"]), float(x["prevDayPx"])
        oi = float(x["openInterest"]) * mark
        out[c] = {"mark": mark, "chg24": (mark / prev - 1) * 100 if prev else 0.0,
                  "fund_yr": float(x["funding"]) * PERIODS_PER_YEAR * 100, "oi_usd": oi}
    return out


def trend(coin, days=30):
    """Daily closes back `days` days, so the 7d average and the 7d return are measured, not remembered."""
    start = int((time.time() - (days + 2) * 86400) * 1000)
    cd = info({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1d", "startTime": start}})
    closes = [float(c["c"]) for c in cd if c.get("c")]
    if len(closes) < 8:
        return None
    ma7 = sum(closes[-7:]) / 7
    ma30 = sum(closes[-days:]) / min(len(closes), days)
    return {"ma7": ma7, "ma30": ma30, "ret7": (closes[-1] / closes[-8] - 1) * 100}


def lean(mk, tr):
    """Count the signals that point the same way. Three per coin, printed so the count is checkable."""
    score, out = 0, []
    for c in COINS:
        if c not in mk or not tr.get(c):
            continue
        t = tr[c]
        tests = (("above its 7d average", "not above its 7d average", mk[c]["mark"] > t["ma7"]),
                 ("above its 30d average", "not above its 30d average", mk[c]["mark"] > t["ma30"]),
                 ("up over 7 days", "down over 7 days", t["ret7"] > 0))
        for up_label, down_label, up in tests:
            score += 1 if up else -1
            out.append(f"{c} {up_label if up else down_label}")
    return score, out


def calendar():
    """High-impact releases due in the next three days, in local time, deduped across the two files."""
    out, seen, now = [], set(), datetime.now(timezone.utc)
    for url in CAL_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.load(r)
        except Exception as e:
            print(f"calendar: {url.rsplit('/', 1)[-1]} failed ({e})")
            continue
        for ev in (data if isinstance(data, list) else []):
            if ev.get("impact") != "High" or ev.get("country") not in CAL_CCY:
                continue
            try:
                when = datetime.fromisoformat(ev["date"])
            except Exception:
                continue
            if not -4 * 3600 <= (when - now).total_seconds() <= CAL_HOURS * 3600:
                continue
            key = (ev.get("title"), ev["date"])
            if key in seen:
                continue
            seen.add(key)
            out.append((when, ev.get("country"), ev.get("title") or "",
                        ev.get("forecast") or "", ev.get("previous") or ""))
    out.sort()
    return out[:5]


def cal_lines(cal):
    """The calendar section as text. Split out so it can be exercised with fake events: on a Saturday
    there is nothing inside the window, which is exactly when a broken section would not be noticed."""
    if not cal:
        return []
    out = ["", "**High impact, next 3 days**"]
    for when, ccy, title, fc, prev in cal:
        tail = ""
        if fc:
            tail = f" (forecast {fc}" + (f", was {prev})" if prev else ")")
        out.append(f"- {when.astimezone().strftime('%a %d %b %H:%M')} · {ccy} · {title}{tail}")
    return out


def news():
    """Today's headlines from the sweep that already ran at 07:25, so the two do not search twice."""
    p = os.path.join(REP, f"news-{date.today()}.md")
    if not os.path.exists(p):
        return []
    body = open(p).read()
    if "Nothing new that clears" in body:
        return []
    return [ln.strip()[2:] for ln in body.splitlines() if ln.strip().startswith("- ")][:4]


def _pct(v):
    """-0.4% rendered as "-0%" reads like a bug, so anything that rounds to zero is written as 0%."""
    return f"{0.0 if abs(v) < 0.5 else v:+.0f}%"


def compose():
    mk, tr = market(), {}
    for c in COINS:
        try:
            tr[c] = trend(c)
        except Exception as e:
            print(f"{c}: trend failed ({e})")
    if not mk:
        return None

    lines = [f"**Market, next few days · {date.today()}**", "```"]
    for c in COINS:
        if c not in mk:
            continue
        t = tr.get(c) or {}
        px = mk[c]["mark"]
        shown = f"{px:,.0f}" if px >= 1000 else f"{px:,.2f}"
        lines.append(f"{c:<4} ${shown}".ljust(22)
                     + f"24h {mk[c]['chg24']:+.1f}%".ljust(12)
                     + (f"7d {t['ret7']:+.1f}%".ljust(11) if t else "")
                     + f"funding {_pct(mk[c]['fund_yr'])}/yr".ljust(20)
                     + f"OI ${mk[c]['oi_usd'] / 1e9:,.1f}bn")
    lines.append("```")

    score, _ = lean(mk, tr)
    n = sum(3 for c in COINS if c in mk and tr.get(c)) or 1
    if score >= 2:
        word = "mildly up"
    elif score <= -2:
        word = "mildly down"
    else:
        word = "two-sided, no edge in the trend"
    lines.append(f"lean: **{word}** ({score:+d} of {n} trend signals)")
    marks = ", ".join(f"{c} {''.join('+' if u else '-' for _, _, u in (
        ('', '', mk[c]['mark'] > tr[c]['ma7']),
        ('', '', mk[c]['mark'] > tr[c]['ma30']),
        ('', '', tr[c]['ret7'] > 0)))}" for c in COINS if c in mk and tr.get(c))
    lines.append(f"signals, in order 7d average / 30d average / 7d return: {marks}")

    crowded = [f"{c} longs pay {mk[c]['fund_yr']:+.0f}%/yr" for c in COINS
               if c in mk and mk[c]["fund_yr"] > CROWDED_LONG]
    squeezed = [f"{c} shorts pay {mk[c]['fund_yr']:+.0f}%/yr" for c in COINS
                if c in mk and mk[c]["fund_yr"] < CROWDED_SHORT]
    if crowded or squeezed:
        lines.append("crowding: " + "; ".join(crowded + squeezed) + ".")

    try:
        cal = calendar()
    except Exception as e:
        print(f"calendar failed ({e})")
        cal = []
    lines += cal_lines(cal)

    items = news()
    if items:
        lines += ["", "**In the news**"] + [f"- {i}" for i in items]
    else:
        lines += ["", "In the news: nothing that cleared the filter this morning."]

    flip = []
    if "BTC" in mk and tr.get("BTC"):
        flip.append(f"BTC closing {(tr['BTC']['ma7'] / mk['BTC']['mark'] - 1) * 100:+.1f}% "
                    f"from here puts it back on its 7d average (${tr['BTC']['ma7']:,.0f})")
    flip.append(f"funding over {CROWDED_LONG:.0f}%/yr on any of them means longs are crowded")
    lines += ["", "what flips it: " + "; ".join(flip) + "."]
    return "\n".join(lines)


def main():
    text = compose()
    if not text:
        print("outlook: no prices, nothing posted")
        return 1
    print(text)
    if DRY:
        return 0
    os.makedirs(REP, exist_ok=True)
    open(os.path.join(REP, f"outlook-{date.today()}.md"), "w").write(text + "\n")
    try:
        from alert import send
        send(text, key="outlook:" + date.today().isoformat())
    except Exception as e:
        print(f"(not posted: {e})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
