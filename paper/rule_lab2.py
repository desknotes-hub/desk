#!/usr/bin/env python3
"""A second bench: the rule shapes the first bench did not test, on the same 47 coins and bars.

The first bench (rule_lab.py) tested filters, exits, cross-sectional momentum and pullback entries on the
existing long rule. Everything here is a different rule shape, not another dial on the same one:

  ./rule_lab2.py --fade       short the failed breakout: a 20-day high that closes back below the level
  ./rule_lab2.py --xsrev      the mirror: long the three weakest by 60-day return, and short the strongest
  ./rule_lab2.py --pairs      market neutral: long the top three, short the bottom three, weekly
  ./rule_lab2.py --extension  does the trade care how far past the broken level it entered?
  ./rule_lab2.py --weekday    the rule's edge by weekday of the signal bar
  ./rule_lab2.py --curve      size by the equity curve: half risk while the desk is under water
  ./rule_lab2.py --all

Scoring as before: anything chosen by looking at data is chosen on 2022-2024 and reported untouched on
2025-2026. A negative result is a result; nothing here is tuned to come out positive.
"""
import json
import os
import statistics as st
import sys
from datetime import date, datetime, timezone

from breakout_test import FEE_BPS
from reconstruct import day, ms
from rule_lab import FIT, HOLD, START, base_trades, idx_at, load, simulate_exit, stats

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "reports", "rule_lab2.json")
STOP = 0.10
COST_R = (2 * FEE_BPS / 10000.0) / STOP
MAX_DAYS = 20


def short_exit(kl, entry_i, entry_px, exit_n=10, max_days=MAX_DAYS):
    """Short at entry_px: 10% stop above, cover when a close rises above the prior n-day high, day cap."""
    stop = entry_px * (1 + STOP)
    for n in range(entry_i, len(kl)):
        b = kl[n]
        hi, close = float(b[2]), float(b[4])
        if hi >= stop:
            return (-1.0 - COST_R, n - entry_i + 1, "stop")
        held = n - entry_i + 1
        if held >= exit_n:
            prior_high = max(float(x[2]) for x in kl[max(0, n - exit_n + 1): n + 1])
            if close > prior_high:
                return ((entry_px / close - 1) / STOP - COST_R, held, f"exit{exit_n}")
        if held >= max_days:
            return ((entry_px / close - 1) / STOP - COST_R, held, "cap")
    return None


def _win(rows):
    return {"all": stats(rows),
            "fit": stats([r for r in rows if r["entry"][:4] in FIT]),
            "holdout": stats([r for r in rows if r["entry"][:4] in HOLD])}


def test_fade(data):
    """The failed breakout: a 20-day high, then a close back below the level inside three bars. Short it.

    The retest test said the pullback selects failures. If that is true, the failures should be worth
    shorting, and if they are not, the retest loss came from something other than the failures.
    """
    rows = []
    for sym, kl in data.items():
        for i in range(22, len(kl) - 2):
            if kl[i][0] < ms(START):
                continue
            level = max(float(x[2]) for x in kl[i - 20:i])
            if float(kl[i][2]) <= level:
                continue                          # bar i did not break the level
            fail = next((k for k in range(i + 1, min(i + 4, len(kl) - 1))
                         if float(kl[k][4]) < level), None)
            if fail is None or fail + 1 >= len(kl):
                continue
            res = short_exit(kl, fail + 1, float(kl[fail + 1][1]))
            if res:
                rows.append({"sym": sym, "entry": day(kl[fail + 1][0]), "R": round(res[0], 3),
                             "days": res[1], "why": res[2]})
    return {**_win(rows), "trades_per_year": round(len(rows) / 4.9)}


def weekly_legs(data, top_n=3):
    """Every Monday: the cross-section ranked by 60-day return, then each end traded long and short."""
    cal = [b[0] for b in data["BTCUSDT"]]
    legs = {"long_top": [], "long_bottom": [], "short_top": [], "short_bottom": []}
    for k in range(80, len(cal) - 1, 7):
        when = cal[k]
        if when < ms(START):
            continue
        ranked = []
        for sym, kl in data.items():
            i = idx_at(kl, when)
            if i is None or i < 61 or i + 1 >= len(kl):
                continue
            past = float(kl[i - 60][4])
            if past <= 0:
                continue
            ranked.append((float(kl[i][4]) / past - 1, sym, kl, i))
        if len(ranked) < 10:
            continue
        ranked.sort(reverse=True)
        for key, group, fn in (("long_top", ranked[:top_n], "long"),
                               ("long_bottom", ranked[-top_n:], "long"),
                               ("short_top", ranked[:top_n], "short"),
                               ("short_bottom", ranked[-top_n:], "short")):
            for mom, sym, kl, i in group:
                px = float(kl[i + 1][1])
                res = (simulate_exit(kl, i + 1, px, {"exit_n": 10, "max_days": MAX_DAYS})
                       if fn == "long" else short_exit(kl, i + 1, px))
                if res:
                    legs[key].append({"sym": sym, "entry": day(kl[i + 1][0]), "R": round(res[0], 3),
                                      "days": res[1], "why": res[2]})
    return legs


def test_xsrev(data):
    """Long the three weakest, short the three strongest: if the ranking carries information, this loses."""
    legs = weekly_legs(data, 3)
    return {k: _win(v) for k, v in legs.items()}


def test_pairs(data):
    """Market neutral: long the top three, short the bottom three, same stop on each leg."""
    legs = weekly_legs(data, 3)
    both = legs["long_top"] + legs["short_bottom"]
    return {"long_top3": _win(legs["long_top"]),
            "short_bottom3": _win(legs["short_bottom"]),
            "combined_per_leg": _win(both),
            "legs_per_year": round(len(both) / 4.9)}


def test_extension(data, base):
    """Split the long trades by how far past the 20-day high the fill sat. Cut chosen on fit years only."""
    rows = []
    for r in base:
        kl = data.get(r["sym"])
        if not kl:
            continue
        i = idx_at(kl, ms(r["entry"]))
        if i is None or i < 22:
            continue
        level = max(float(x[2]) for x in kl[i - 21:i - 1])
        rows.append({**r, "ext": round((float(kl[i][1]) / level - 1) * 100, 2)})
    cut = st.median(r["ext"] for r in rows if r["entry"][:4] in FIT)
    tight = [r for r in rows if r["ext"] <= cut]
    wide = [r for r in rows if r["ext"] > cut]
    return {"median_cut_pct": round(cut, 2),
            "tight": {"all": stats(tight), "holdout": stats([r for r in tight if r["entry"][:4] in HOLD])},
            "wide": {"all": stats(wide), "holdout": stats([r for r in wide if r["entry"][:4] in HOLD])}}


def test_weekday(base):
    """Mean R by weekday of the signal bar. Nothing is fit here, so the holdout column is honest."""
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    out = {}
    for n, name in enumerate(names):
        rows = [r for r in base if datetime.strptime(r["entry"], "%Y-%m-%d").weekday() == n]
        out[name] = {"n": len(rows), "all": stats(rows),
                     "holdout": stats([r for r in rows if r["entry"][:4] in HOLD])}
    return out


def test_curve(base):
    """A portfolio rule rather than a signal: half risk while the picked curve is under its 20-trade high.

    Trades are taken in the order they happened, so this is the curve a desk would have seen, and the
    drawdown reported is the drawdown of that realised sequence rather than of a re-sorted one.
    """
    seq = sorted([r for r in base if r["R"] is not None], key=lambda r: r["entry"])
    out = {}
    for name, throttle in (("constant", False), ("halve under water", True)):
        cum = peak = dd = 0.0
        rows = []
        for n, r in enumerate(seq):
            mult = 0.5 if (throttle and n > 0 and cum < peak) else 1.0
            cum += r["R"] * mult
            rows.append({"entry": r["entry"], "R": round(r["R"] * mult, 3)})
            peak = max(peak, cum)
            dd = min(dd, cum - peak)
        out[name] = {"all": stats(rows),
                     "holdout": stats([x for x in rows if x["entry"][:4] in HOLD]),
                     "total_R": round(cum, 1), "max_dd_R": round(dd, 1)}
    return out


def main():
    want = set(a.strip("-") for a in sys.argv[1:]) or {"all"}
    data = load()
    base = base_trades(data)
    out = {"generated": str(datetime.now(timezone.utc))[:19], "coins": len(data),
           "window": [START, date.today().isoformat()],
           "baseline": {"all": stats(base),
                        "fit": stats([r for r in base if r["entry"][:4] in FIT]),
                        "holdout": stats([r for r in base if r["entry"][:4] in HOLD])}}
    print(f"baseline {out['baseline']}")
    if want & {"all", "fade"}:
        out["fade"] = test_fade(data)
        f = out["fade"]
        print(f"\nfade the failed breakout (short): all {f['all']} fit {f['fit']}"
              f" holdout {f['holdout']} ({f['trades_per_year']}/yr)")
    if want & {"all", "xsrev"}:
        out["xsrev"] = test_xsrev(data)
        print("\ncross-section, mirrored:")
        for k, v in out["xsrev"].items():
            print(f"  {k:<14} all {v['all']} holdout {v['holdout']}")
    if want & {"all", "pairs"}:
        out["pairs"] = test_pairs(data)
        print("\nmarket neutral (long top3 / short bottom3):")
        for k, v in out["pairs"].items():
            print(f"  {k:<18} {v}")
    if want & {"all", "extension"}:
        out["extension"] = test_extension(data, base)
        e = out["extension"]
        print(f"\nextension past the level, split at {e['median_cut_pct']}%:")
        for k in ("tight", "wide"):
            print(f"  {k:<6} all {e[k]['all']} holdout {e[k]['holdout']}")
    if want & {"all", "weekday"}:
        out["weekday"] = test_weekday(base)
        print("\nweekday of the signal:")
        for k, v in out["weekday"].items():
            print(f"  {k:<4} n {v['n']:>4}  all {v['all'].get('mean')}  holdout {v['holdout'].get('mean')}")
    if want & {"all", "curve"}:
        out["curve"] = test_curve(base)
        print("\nsize by the curve:")
        for k, v in out["curve"].items():
            print(f"  {k:<18} {v}")
    json.dump(out, open(OUT, "w"), indent=1)
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
