#!/usr/bin/env python3
"""Record prior-day funding at every short entry, so the pre-registered test can run on real trades.

`notes/2026-12-13-funding-inside-the-rule.md` decided not to filter the short rule on funding, because
the live cell had four observations on the negative side. Instead it registered this: log funding at
entry for every short, and after 15 closed trades compare the forward sample against six years of
pooled data.

This is the logging. It changes nothing about how a trade is taken. It reads `trades.csv`, finds shorts
that are not yet logged, looks up the symbol's funding for the day before entry, and appends one row.
Ran daily from cron, so an entry never waits for someone to remember.

  ./funding_log.py            log anything new
  ./funding_log.py --dry      show what would be logged
"""
import argparse
import csv
import os
import sys
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from multi_asset_test import funding  # noqa: E402

TRADES = os.path.join(BASE, "trades.csv")
LOG = os.path.join(BASE, "short_funding_log.csv")
SYMBOLS = {"BTC-PERP": "BTCUSDT", "ETH-PERP": "ETHUSDT", "SOL-PERP": "SOLUSDT"}


def day_ms(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp() * 1000)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--dry", action="store_true")
    p = a.parse_args()

    if not os.path.exists(TRADES):
        sys.exit(f"no ledger at {TRADES}")

    done = set()
    if os.path.exists(LOG):
        with open(LOG) as f:
            done = {r["id"] for r in csv.DictReader(f)}

    todo = []
    with open(TRADES) as f:
        for r in csv.DictReader(f):
            if r.get("side") != "short" or not r.get("opened") or r["id"] in done:
                continue
            sym = SYMBOLS.get(r.get("instrument", "").strip())
            if not sym:
                print(f"trade {r['id']}: {r['instrument']} has no funding symbol mapped, skipped")
                continue
            todo.append((r["id"], r["opened"], sym))

    if not todo:
        print("funding log: nothing new to log")
        return

    rows = []
    for tid, opened, sym in todo:
        s_ms = day_ms(opened) - 3 * 86400000
        e_ms = day_ms(opened) + 86400000
        try:
            f = funding(sym, s_ms, e_ms)
        except Exception as e:
            print(f"trade {tid}: funding fetch failed ({e}), skipped")
            continue
        d = day_ms(opened) // 86400000
        prior = f.get(d - 1)
        entry = f.get(d)
        if prior is None:
            print(f"trade {tid}: no funding for the day before {opened}, skipped")
            continue
        rows.append({"id": tid, "opened": opened, "symbol": sym,
                     "funding_prior_day_pct": round(prior * 100, 4),
                     "funding_entry_day_pct": round(entry * 100, 4) if entry is not None else "",
                     "logged": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        print(f"trade {tid} {opened} {sym}: prior-day funding {prior * 100:+.4f}%")

    if p.dry:
        print(f"dry: {len(rows)} row(s) not written")
        return
    if not rows:
        return
    header = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if header:
            w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} row(s) to {LOG}")


if __name__ == "__main__":
    main()
