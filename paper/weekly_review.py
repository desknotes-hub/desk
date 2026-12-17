#!/usr/bin/env python3
"""Friday review: gather the week's facts, then let a small model interpret them.

The model never sees the open web and never picks prices. It gets a fixed pack of numbers
from our own ledger and from Yahoo, and one job: say what the week did to the book and what
the rules should change. Everything it writes is saved under 30-analysis/weekly/ so the
interpretation is reviewable next week against what actually happened.

Usage: ./weekly_review.py [--dry] [--no-model]
"""
import csv
import json
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
LIB = "/srv/library"
OUTDIR = os.path.join(LIB, "30-analysis", "weekly")
SECRETS = os.path.expanduser("~/.config/goose/secrets.yaml")
MODEL = os.environ.get("WEEKLY_MODEL", "mistralai/mistral-nemo")
FALLBACK = os.environ.get("WEEKLY_MODEL_FALLBACK", "openai/gpt-oss-120b")
WATCH = {"S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "C25": "^OMXC25", "VIX": "^VIX",
         "BTC": "BTC-USD", "ETH": "ETH-USD", "US 10y": "^TNX", "USD/DKK": "DKK=X"}
DRY = "--dry" in sys.argv
NO_MODEL = "--no-model" in sys.argv

SYSTEM = """You write a short weekly note about markets and our small paper book.

Rules that are not negotiable:
- The "facts" list is the only source of numbers. Do not recalculate or add anything.
- No invented prices, dates, events or news. If it is not in the pack, it does not exist.
- One sentence on the market that must contain the S&P 500, C25, BTC and VIX numbers, two
  sentences on the book, one on what you are watching.
- The book paragraph must give the number of trades closed, their combined net R, and the
  open position with its entry, its current level and its stop if it has one.
- 110 words maximum. If you are near the limit, cut market detail, not the book. Plain sentences, no bullet lists, no headings beyond two or three words.
- Do not discuss our internal risk rules, position limits or configuration. Nobody asked.
- No em dashes, no motivational filler.
- Do not characterise a move with words like rally, selloff, crash or trend. State the numbers
  and stop.
- The pack contains no calendar. Never mention upcoming events, earnings, or data releases.

Structure: "Market", "Book", "Watching"."""



def yaml_key(name):
    for ln in open(SECRETS):
        if ln.startswith(name + ":"):
            return ln.split(":", 1)[1].strip().strip("\"'")
    return None


REVIEW_WATCH = ("S&P 500", "Nasdaq 100", "C25", "VIX", "BTC", "SOL")


def prices():
    out = {}
    for name, sym in WATCH.items():
        if name not in REVIEW_WATCH:
            continue
        try:
            u = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
                 "?range=2mo&interval=1d")
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.load(r)["chart"]["result"][0]
            cl = [c for c in d["indicators"]["quote"][0]["close"] if c]
            if len(cl) < 25:
                continue
            out[name] = dict(last=round(cl[-1], 2),
                             w1=round((cl[-1] / cl[-6] - 1) * 100, 2),
                             m1=round((cl[-1] / cl[-21] - 1) * 100, 2),
                             high=round(max(cl[-5:]), 2), low=round(min(cl[-5:]), 2))
        except Exception:
            continue
    return out


def book():
    rows = list(csv.DictReader(open(os.path.join(BASE, "trades.csv"))))
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    opened = [r for r in rows if r["status"] == "open"]
    closed = [r for r in rows if r["status"] == "closed"]
    this_week = [r for r in closed if (r.get("closed") or "") >= week_ago]
    realised = sum(float(r["pnl_dkk"] or 0) for r in closed)
    fees = sum(float(r["fees_dkk"] or 0) for r in closed)
    return dict(
        open=[dict(id=r["id"], inst=r["instrument"], side=r["side"], qty=r["qty"],
                   entry=r["entry"], stop=r["stop"] or None, target=r["target"] or None,
                   strategy=r["strategy"], trail=r["trail_pct"] or None,
                   thesis=(r["thesis"] or "")[:160]) for r in opened],
        queued=[dict(id=r["id"], inst=r["instrument"], side=r["side"], entry=r["entry"],
                     trigger=r["trigger"] or None, strategy=r["strategy"]) for r in rows
                if r["status"] == "queued"],
        closed_this_week=[dict(id=r["id"], inst=r["instrument"], side=r["side"],
                               entry=r["entry"], exit=r["exit"], pnl=r["pnl_dkk"],
                               reason=r.get("exit_reason") or "") for r in this_week],
        realised_total=round(realised, 2), fees_total=round(fees, 2),
        n_closed=len(closed), n_open=len(opened))


def tails(paths, n, filt=None):
    out = []
    for p in paths:
        if os.path.exists(p):
            lines = [ln.strip() for ln in open(p).read().splitlines() if ln.strip()]
            if filt:
                lines = [ln for ln in lines if filt in ln]
            out += lines[-n:]
    return out[-n:]


def facts(p):
    """Everything the review is allowed to treat as given, computed here rather than by the model."""
    out = []
    for name, d in p["prices"].items():
        out.append(f"{name} last {d['last']}, 5d {d['w1']}%, 20d {d['m1']}%, 5d range {d['low']}-{d['high']}")
    b = p["book"]
    out.append(f"{b['n_closed']} closed trades on record. No currency totals: sizing is a percentage "
               f"of a virtual notional, so the only comparable unit is R and the daily report carries it")
    for t in b["open"]:
        line = f"open #{t['id']} {t['inst']} {t['side']} qty {t['qty']} entry {t['entry']}"
        if t["stop"]:
            e, st = float(t["entry"]), float(t["stop"])
            dist = (st - e) / e * 100
            line += f", stop {t['stop']} which is {dist:+.2f}% from entry"
        if t["trail"]:
            line += f", trailing {t['trail']}%"
        out.append(line)
    for t in b["closed_this_week"]:
        try:
            import units
            r_txt = units.fmt_r(units.trade_r(t) or 0.0)
        except Exception:
            r_txt = "R unavailable"
        out.append(f"closed this week #{t['id']} {t['inst']} {t['side']} {t['entry']} to {t['exit']} "
                   f"net {r_txt}, reason {t['reason'] or 'unrecorded'}")
    for q in b["queued"]:
        out.append(f"queued #{q['id']} {q['inst']} {q['side']} at {q['entry']}, trigger {q['trigger']}")
    if b["closed_this_week"]:
        try:
            import units
            tot = sum(units.trade_r(t) or 0.0 for t in b["closed_this_week"])
            out.append(f"closed this week {len(b['closed_this_week'])} trades for {units.fmt_r(tot)}")
        except Exception:
            pass
    return out


def pack():
    hist = os.path.join(BASE, "reports", "history.csv")
    hist_rows = []
    if os.path.exists(hist):
        hist_rows = list(csv.DictReader(open(hist)))[-10:]
    p = dict(
        week_ending=date.today().isoformat(),
        prices=prices(),
        book=book(),
        equity_history=hist_rows,
        monitor_events=tails([os.path.join(BASE, "reports", "events.log")], 25),
        alerts_fired=tails([os.path.join(BASE, "reports", "alerts.log")], 6),
    )
    p["facts"] = facts(p)
    return p


def call(model, key, p):
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": "Pack:\n" + json.dumps(p, indent=1)}],
        "max_tokens": 1200,
        "temperature": 0.3,
    }).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.load(r)
    text = (d["choices"][0]["message"].get("content") or "").strip()
    if not text:
        raise RuntimeError(f"empty content, finish_reason {d['choices'][0].get('finish_reason')}")
    return text, d.get("usage", {})


def interpret(p):
    """Try the preferred model, then one fallback. Reasoning models sometimes return nothing."""
    key = yaml_key("OPENROUTER_API_KEY")
    if not key:
        return None
    last = None
    for m in (MODEL, FALLBACK):
        try:
            return call(m, key, p)
        except Exception as e:
            last = e
            print(f"model {m} failed: {e}")
    raise RuntimeError(f"all models failed: {last}")


def main():
    # never spend the last of the credit on a review
    if subprocess.run(["/home/agent/bin/budget", "--min", "0.75"],
                      capture_output=True).returncode != 0:
        print("weekly review skipped: credit below $0.75")
        return
    p = pack()
    text, usage = None, None
    if not NO_MODEL:
        try:
            text, usage = interpret(p)
        except Exception as e:
            print(f"model call failed: {e}")
    stamp = date.today().isocalendar()
    name = f"{stamp.year}-W{stamp.week:02d}.md"
    body = [f"# Week {stamp.week}, {stamp.year} review", "",
            f"_generated {datetime.now():%Y-%m-%d %H:%M}, model {MODEL if text else 'none'}_", ""]
    body.append("_Written by a small model from a fixed pack of our own numbers. First draft, "
                "not a decision. Every FACT line should be checkable against the pack below._")
    body.append("")
    body.append(text.strip() if text else "_Model unavailable. Numbers only, see the pack below._")
    body += ["", "## Pack the review was written from", "", "```json",
             json.dumps(p, indent=1), "```", ""]
    if not DRY:
        os.makedirs(OUTDIR, exist_ok=True)
        open(os.path.join(OUTDIR, name), "w").write("\n".join(body))
    print("\n".join(body[:12]))
    if usage:
        print(f"tokens: {usage.get('prompt_tokens')} in / {usage.get('completion_tokens')} out")
    try:
        from alert import send
        send("**Weekly review, week " + str(stamp.week) + "** (machine-written first draft)\n\n"
             + (text.strip() if text else "model unavailable, numbers only. Saved in the Library."),
             key=f"weekly:{name}")
    except Exception as e:
        print(f"(not posted: {e})")


if __name__ == "__main__":
    main()
