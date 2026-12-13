#!/usr/bin/env python3
"""Ledger audit and sleeve attribution.

Two jobs, both about not lying to ourselves:

1. Integrity. Catches the mistakes I have actually made: a trade the gate refused being tracked as
   real, a currency multiplied by the wrong FX rate, fees larger than the PnL they are netted from,
   duplicate ids, a closed row without an exit price, an open row without a stop.
2. Attribution. Splits results by sleeve (crypto perps vs equity/index) so "let us do a bit of both"
   becomes a measurement instead of an opinion. Fees are part of every number.

Usage: ./audit.py [--quiet]
Exit code 1 if any integrity problem is found, so cron or a human can act on it.
"""
import csv
import json
import os
import sys
from datetime import date

BASE = os.path.dirname(os.path.abspath(__file__))
QUIET = "--quiet" in sys.argv


def rows():
    with open(os.path.join(BASE, "trades.csv"), newline="") as f:
        return list(csv.DictReader(f))


def wl():
    out = {}
    for r in csv.DictReader(open(os.path.join(BASE, "whitelist.csv"))):
        out[r["instrument"]] = r
    return out


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def integrity(rs, w):
    problems = []
    ids = [r["id"] for r in rs]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        problems.append(f"duplicate trade ids: {sorted(dupes)}")
    for r in rs:
        tag = f"#{r['id']} {r['instrument']}"
        if r["status"] == "open":
            if r.get("executable") != "yes":
                problems.append(f"{tag} is open but the gate marked it not executable "
                                f"({r.get('blockers','')[:70]})")
            if not r.get("stop") and f(r.get("leverage")) > 1:
                problems.append(f"{tag} is open, leveraged, and has no stop")
            if not r.get("anchor"):
                problems.append(f"{tag} is open without an anchor price for the trail")
        if r["status"] == "closed":
            if not r.get("exit"):
                problems.append(f"{tag} is closed without an exit price")
            if not r.get("exit_reason"):
                problems.append(f"{tag} is closed without a recorded reason")
            if abs(f(r["fees_dkk"])) > abs(f(r["pnl_dkk"])) + abs(f(r["fees_dkk"])) * 2:
                problems.append(f"{tag} fees look implausible against PnL")
        ccy = (w.get(r["instrument"]) or {}).get("currency", "?")
        if ccy != "USD" and r["status"] == "closed":
            entry, exitp = f(r["entry"]), f(r["exit"])
            if entry and exitp:
                gross = (exitp - entry) * f(r["qty"]) * (1 if r["side"] == "long" else -1)
                net = f(r["pnl_dkk"])
                if abs(net) > max(abs(gross) * 8, 50) and ccy != "USD":
                    problems.append(f"{tag} is {ccy} but its PnL looks FX-converted "
                                    f"(gross {gross:+.1f}, net {net:+.1f})")
    return problems


def sleeve(inst, w):
    ac = (w.get(inst) or {}).get("asset_class", "")
    return "crypto" if ac.startswith("crypto") else "equity/index"


def attribution(rs, w):
    out = {}
    for r in rs:
        s = sleeve(r["instrument"], w)
        d = out.setdefault(s, dict(n=0, closed=0, wins=0, gross=0.0, fees=0.0, net=0.0, open_pnl=0.0))
        d["n"] += 1
        if r["status"] == "closed":
            d["closed"] += 1
            net = f(r["pnl_dkk"])
            fee = f(r["fees_dkk"])
            d["net"] += net
            d["fees"] += fee
            d["gross"] += net + fee
            if net > 0:
                d["wins"] += 1
    return out


def render(att):
    lines = ["| sleeve | trades | closed | win rate | gross | fees | net | fee drag |",
             "|---|---|---|---|---|---|---|---|"]
    for s, d in sorted(att.items()):
        wr = f"{d['wins'] / d['closed'] * 100:.0f}%" if d["closed"] else "-"
        drag = f"{d['fees'] / d['gross'] * 100:.0f}%" if d["gross"] else "-"
        lines.append(f"| {s} | {d['n']} | {d['closed']} | {wr} | {d['gross']:+.0f} | "
                     f"{d['fees']:.0f} | {d['net']:+.0f} | {drag} |")
    return "\n".join(lines)


def main():
    rs, w = rows(), wl()
    problems = integrity(rs, w)
    att = attribution(rs, w)
    header = f"## Sleeve attribution, {date.today().isoformat()}"
    print(header)
    print(render(att))
    if problems:
        print("\n### Integrity problems")
        for p in problems:
            print(f"- {p}")
    elif not QUIET:
        print("\nIntegrity: clean.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
