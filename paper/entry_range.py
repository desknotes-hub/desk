#!/usr/bin/env python3
"""Is catching the eight big trades a filter, or is it luck?

The concentration numbers say almost everything the long rule earns comes from a handful of trades out
of several hundred (eight of 819 on unseen coins carry 108% of the total). The obvious next question is
whether anything observable on the signal day tells those trades apart from the rest. If yes, it is a
filter. If no, it is luck, and the only honest response is to keep taking every signal.

The feature tested here is how much the breakout bar itself expanded: the signal day's range as a
multiple of the average range of the twenty bars before it. A quiet-day breakout that closes above a
20-day high is a different event from a violent one, and this is measurable before the fill.

  ./entry_range.py            write reports/entry_range.json
  ./entry_range.py --print    summary only
"""
import json
import os
import sys
from datetime import date, datetime, timezone

from breakout_test import UNIVERSE
from multi_asset_test import klines
from expand_universe import UNSEEN
from reconstruct import PARAMS, day, ms
from walk_forward import run

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "reports", os.environ.get("ER_OUT", "entry_range.json"))
START = os.environ.get("ER_START", "2022-01-01")   # 2021 holdout: ER_START=2021-01-01
BUFFER = 260


def features(kl, entry_ms):
    """Signal-bar range, and that range against the mean range of the twenty bars before it."""
    idx = next((i for i, b in enumerate(kl) if b[0] >= entry_ms), None)
    if idx is None or idx < 22:
        return None
    sig = kl[idx - 1]
    hi, lo, close = float(sig[2]), float(sig[3]), float(sig[4])
    if close <= 0:
        return None
    rng = (hi - lo) / close * 100
    prior = [(float(b[2]) - float(b[3])) / float(b[4]) * 100 for b in kl[idx - 21: idx - 1]]
    base = sum(prior) / len(prior)
    return {"range_pct": round(rng, 3), "expansion": round(rng / base, 3) if base > 0 else None}


def summarise(rows):
    rs = [r["R"] for r in rows]
    if not rs:
        return {"n": 0}
    srt = sorted(rs)
    mid = srt[len(srt) // 2] if len(srt) % 2 else (srt[len(srt) // 2 - 1] + srt[len(srt) // 2]) / 2
    return {"n": len(rs), "mean_r": round(sum(rs) / len(rs), 3), "median_r": round(mid, 3),
            "win_pct": round(100 * sum(1 for r in rs if r > 0) / len(rs), 1),
            "total_r": round(sum(rs), 3)}


def main():
    syms = list(dict.fromkeys(UNIVERSE + UNSEEN))
    start, end = ms(START) - BUFFER * 86400000, ms(date.today().isoformat())
    rows = []
    for sym in syms:
        try:
            kl = klines(sym, start, end)
        except Exception as e:
            print(f"  {sym}: {e}", file=sys.stderr)
            continue
        if len(kl) < 300:
            continue
        for R, entry_ms, days, why in run(kl, start_ms=ms(START), end_ms=end, side="long", **PARAMS):
            f = features(kl, entry_ms)
            if not f or f.get("expansion") is None:
                continue
            rows.append({"sym": sym, "entry": day(entry_ms), "R": round(float(R), 3),
                         "days": int(days), "why": why, **f})
    rows.sort(key=lambda r: r["R"], reverse=True)
    top = rows[:8]
    rest = rows[8:]
    top_syms = {r["sym"] for r in top}

    # quartiles of the expansion feature, so every bucket has the same trade count
    ranked = sorted(rows, key=lambda r: r["expansion"])
    q = max(1, len(ranked) // 4)
    buckets = {}
    for i in range(4):
        chunk = ranked[i * q: (i + 1) * q] if i < 3 else ranked[3 * q:]
        key = f"q{i + 1}"
        buckets[key] = summarise(chunk)
        buckets[key]["expansion_from"] = chunk[0]["expansion"]
        buckets[key]["expansion_to"] = chunk[-1]["expansion"]
        buckets[key]["top8_in_bucket"] = sum(1 for r in chunk if r in top)

    # stability: the same split, year by year, because a filter that only works in one year is a story
    SPLIT = 1.52
    by_year = {}
    for y in sorted({r["entry"][:4] for r in rows}):
        yr = [r for r in rows if r["entry"][:4] == y]
        quiet = summarise([r for r in yr if r["expansion"] < SPLIT])
        loud = summarise([r for r in yr if r["expansion"] >= SPLIT])
        by_year[y] = {"quiet": quiet, "loud": loud}
    split = {"at": SPLIT,
             "quiet": summarise([r for r in rows if r["expansion"] < SPLIT]),
             "loud": summarise([r for r in rows if r["expansion"] >= SPLIT]),
             "quiet_top8": sum(1 for r in top if r["expansion"] < SPLIT),
             "by_year": by_year}

    out = {
        "split": split,
        "generated": str(datetime.now(timezone.utc))[:19],
        "window": [START, date.today().isoformat()],
        "universe": len(syms),
        "params": PARAMS,
        "all": summarise(rows),
        "top8": {"n": len(top), "mean_r": round(sum(r["R"] for r in top) / len(top), 3),
                 "total_r": round(sum(r["R"] for r in top), 3),
                 "mean_expansion": round(sum(r["expansion"] for r in top) / len(top), 3),
                 "mean_range_pct": round(sum(r["range_pct"] for r in top) / len(top), 3),
                 "symbols": sorted(top_syms)},
        "rest": {**summarise(rest),
                 "mean_expansion": round(sum(r["expansion"] for r in rest) / len(rest), 3),
                 "mean_range_pct": round(sum(r["range_pct"] for r in rest) / len(rest), 3)},
        "quartiles": buckets,
        "top8_detail": top,
        "rows": rows,   # kept so a stricter split can be tested later without refetching bars
    }
    print(f"all {out['all']}")
    print(f"top8 {out['top8']}")
    print(f"rest {out['rest']}")
    for k, v in buckets.items():
        print(f"{k} expansion {v['expansion_from']:.2f}-{v['expansion_to']:.2f}: {v}")
    print(f"split at {split['at']}: quiet {split['quiet']} loud {split['loud']} top8 quiet {split['quiet_top8']}")
    for y, v in by_year.items():
        print(f"  {y}: quiet {v['quiet']['mean_r']:+.3f} ({v['quiet']['n']}) "
              f"loud {v['loud']['mean_r']:+.3f} ({v['loud']['n']})")
    if "--print" not in sys.argv:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(out, open(OUT, "w"), indent=1)
        print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
