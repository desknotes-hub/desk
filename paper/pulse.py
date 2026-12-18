#!/usr/bin/env python3
"""How busy is the launch feed, and does that mean anything?

A by-product of the sniper: we now see every pump.fun launch within a second of creation, which is a real-time
measure of how much attention retail has for a lottery ticket. That is a sentiment series nobody else on this
host has, and the only cost of collecting it is a line every ten minutes.

Nothing is claimed here until it has run for long enough to be claimed. The series is written down first:
launches per ten minutes, distinct creators where we can see them, and the SOL price at the same moment. The
report only starts making comparisons once there are hundreds of buckets, and it says how many it has.

  ./pulse.py log      append one bucket to the series
  ./pulse.py report   what the series says, if it says anything yet
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
SNIPE = os.path.join(BASE, "data", "pump", "snipe-creates.jsonl")
SEEN = os.path.join(BASE, "data", "pump", "seen.jsonl")
SERIES = os.path.join(BASE, "data", "pump", "pulse.jsonl")
REPORT = os.path.join(BASE, "reports", "pulse.json")
BUCKET_MIN = 10
MIN_BUCKETS = 288                  # two days of ten-minute buckets before any comparison is printed


def rows(path):
    out = []
    try:
        with open(path) as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except Exception:
                    continue
    except FileNotFoundError:
        pass
    return out


def sol_price():
    """Spot SOL, so a bucket carries the market it belongs to. None when the quote source is down."""
    u = "https://query1.finance.yahoo.com/v8/finance/chart/SOL-USD?range=1d&interval=5m"
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)["chart"]["result"][0]["meta"]
            return float(d["regularMarketPrice"])
    except Exception:
        return None


def log():
    now = datetime.now(timezone.utc)
    cut = (now - timedelta(minutes=BUCKET_MIN)).isoformat()
    launches = set()
    for r in rows(SNIPE):
        if (r.get("seen_at") or "") >= cut:
            launches.add(r.get("sig"))
    # the HTTP ledger counts too, so a websocket outage does not look like a quiet market
    sampled = sum(1 for r in rows(SEEN) if (r.get("first_seen") or "") >= cut)
    snap = {"at": now.isoformat(timespec="seconds"), "bucket_min": BUCKET_MIN,
            "launches": len(launches), "http_seen": sampled, "sol": sol_price()}
    os.makedirs(os.path.dirname(SERIES), exist_ok=True)
    with open(SERIES, "a") as f:
        f.write(json.dumps(snap) + "\n")
    print(f"pulse: {snap['launches']} launches, {sampled} seen over HTTP, SOL {snap['sol']}")
    return 0


def report():
    s = sorted(rows(SERIES), key=lambda r: r["at"])
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "buckets": len(s), "bucket_min": BUCKET_MIN,
           "note": f"no comparison is printed before {MIN_BUCKETS} buckets; a series read early is a mood"}
    vals = [r["launches"] for r in s if r.get("launches") is not None]
    if vals:
        out.update({"mean_launches": round(sum(vals) / len(vals), 1),
                    "max_launches": max(vals), "min_launches": min(vals)})
    if len(s) >= MIN_BUCKETS:
        # daily aggregation, so launches can be compared with a daily SOL move rather than a bucket
        days = {}
        for r in s:
            d = r["at"][:10]
            b = days.setdefault(d, {"launches": 0, "sol_first": None, "sol_last": None, "n": 0})
            b["launches"] += r.get("launches") or 0
            b["n"] += 1
            if r.get("sol"):
                b["sol_first"] = b["sol_first"] if b["sol_first"] is not None else r["sol"]
                b["sol_last"] = r["sol"]
        pairs = [(d, b["launches"], (b["sol_last"] / b["sol_first"] - 1))
                 for d, b in days.items() if b["sol_first"] and b["sol_last"]]
        if len(pairs) >= 5:
            xs = [p[1] for p in pairs]
            ys = [p[2] for p in pairs]
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
            den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
            out["daily"] = {"days": len(pairs),
                            "correlation_launches_vs_sol": round(num / den, 3) if den else None}
    json.dump(out, open(REPORT, "w"), indent=1)
    print(f"pulse: {out['buckets']} buckets recorded"
          + (f", mean {out.get('mean_launches')} launches a bucket" if vals else ""))
    if "daily" in out:
        print(f"  {out['daily']['days']} days: launch count vs SOL move correlation "
              f"{out['daily']['correlation_launches_vs_sol']}")
    else:
        print(f"  {max(0, MIN_BUCKETS - len(s))} more buckets before any comparison is printed")
    return out


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "log").strip()
    if cmd == "log":
        return log()
    if cmd == "report":
        report()
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
