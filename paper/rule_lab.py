#!/usr/bin/env python3
"""A lab bench for rule variants, one pass over the cached bars, four questions at a time.

Every test here uses the same 47 coins and the same fee assumption as the reconstruction, so the numbers
are comparable to the +0.230R that the plain 20-day breakout earns on 2022-2026. Each test is scored the
way the desk has decided it will score things: a threshold or variant chosen on 2022-2024, then reported
untouched on 2025-2026.

  ./rule_lab.py --filter     expansion and trend alignment, stacked, out of sample
  ./rule_lab.py --exits      exit variants on identical entries
  ./rule_lab.py --xsmom      cross-sectional momentum: top N by 60-day return, weekly
  ./rule_lab.py --retest     wait for the pullback to the broken level instead of buying the break
  ./rule_lab.py --all
"""
import json
import os
import statistics as st
import sys
from datetime import date, datetime, timedelta, timezone

from breakout_test import FEE_BPS, UNIVERSE
from expand_universe import UNSEEN
from multi_asset_test import klines
from reconstruct import PARAMS, day, ms
from walk_forward import run

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "reports", "rule_lab.json")
START = "2022-01-01"
FIT = ("2022", "2023", "2024")
HOLD = ("2025", "2026")
STOP = 0.10
COST_R = (2 * FEE_BPS / 10000.0) / STOP      # round-trip cost in R


def load():
    start, end = ms(START), ms(date.today().isoformat())
    buf = start - 260 * 86400000
    data = {}
    for sym in dict.fromkeys(UNIVERSE + UNSEEN):
        try:
            kl = klines(sym, buf, end)
        except Exception:
            continue
        if len(kl) >= 300:
            data[sym] = kl
    return data


def idx_at(kl, when_ms):
    return next((i for i, b in enumerate(kl) if b[0] >= when_ms), None)


def features(kl, i):
    if i is None or i < 110:
        return None
    sig = kl[i - 1]
    c = float(sig[4])
    rng = (float(sig[2]) - float(sig[3])) / c * 100
    r20 = sum((float(x[2]) - float(x[3])) / float(x[4]) * 100 for x in kl[i - 21:i - 1]) / 20
    closes = [float(x[4]) for x in kl[max(0, i - 201):i]]
    sma200 = sum(closes) / len(closes)
    return {"expansion": round(rng / r20, 3) if r20 else None,
            "above200": round((c / sma200 - 1) * 100, 2) if sma200 else None}


def base_trades(data):
    """The rule as it stands: entry, exit, R, plus the two features measured at the signal bar."""
    start, end = ms(START), ms(date.today().isoformat())
    rows = []
    for sym, kl in data.items():
        for R, e, days, why in run(kl, start_ms=start, end_ms=end, side="long", **PARAMS):
            f = features(kl, idx_at(kl, e)) or {}
            rows.append({"sym": sym, "entry": day(e), "R": round(float(R), 3),
                         "days": int(days), "why": why, **f})
    return rows


def stats(rows):
    v = [r["R"] for r in rows]
    if not v:
        return {"n": 0}
    return {"n": len(v), "mean": round(sum(v) / len(v), 3), "median": round(st.median(v), 3),
            "win_pct": round(100 * sum(1 for x in v if x > 0) / len(v), 1),
            "total": round(sum(v), 1)}


def by_window(rows):
    fit = [r for r in rows if r["entry"][:4] in FIT]
    hold = [r for r in rows if r["entry"][:4] in HOLD]
    return {"fit": stats(fit), "holdout": stats(hold),
            "delta_holdout": round(stats(hold).get("mean", 0) - stats([r for r in base_trades_global
                                                                     if r["entry"][:4] in HOLD]
                                                                    ).get("mean", 0), 3)
            if base_trades_global else None}


base_trades_global = None


def test_filter(base):
    """Expansion, then trend alignment, both thresholds chosen on 2022-2024 only."""
    out = {"note": "thresholds chosen on 2022-2024, applied to 2025-2026 untouched"}
    fit = [r for r in base if r["entry"][:4] in FIT]
    # expansion threshold: best fit mean keeping at least a third of the trades
    best = None
    for cut in sorted({r["expansion"] for r in fit if r.get("expansion")})[::5]:
        keep = [r for r in fit if r.get("expansion") and r["expansion"] >= cut]
        if len(keep) < len(fit) / 3:
            break
        m = sum(r["R"] for r in keep) / len(keep)
        if best is None or m > best[1]:
            best = (cut, m, len(keep))
    exp_cut = best[0]
    out["expansion_cut"] = round(exp_cut, 3)
    loud = [r for r in fit if r.get("expansion") and r["expansion"] >= exp_cut]
    # alignment threshold inside the expanded half, again on fit years only
    best2 = None
    for cut in sorted({r["above200"] for r in loud if r.get("above200") is not None})[::3]:
        keep = [r for r in loud if r.get("above200") is not None and r["above200"] >= cut]
        if len(keep) < len(loud) / 3:
            break
        m = sum(r["R"] for r in keep) / len(keep)
        if best2 is None or m > best2[1]:
            best2 = (cut, m, len(keep))
    above_cut = best2[0]
    out["above200_cut"] = round(above_cut, 2)

    def apply(rows):
        a = [r for r in rows if r.get("expansion") and r["expansion"] >= exp_cut]
        b = [r for r in a if r.get("above200") is not None and r["above200"] >= above_cut]
        return a, b

    a_hold, b_hold = apply([r for r in base if r["entry"][:4] in HOLD])
    a_fit, b_fit = apply(fit)
    out["expansion_only"] = {"fit": stats(a_fit), "holdout": stats(a_hold)}
    out["expansion_plus_alignment"] = {"fit": stats(b_fit), "holdout": stats(b_hold)}
    out["everything_holdout"] = stats([r for r in base if r["entry"][:4] in HOLD])
    out["captured_share"] = {
        "trades_kept_pct_holdout": round(100 * len(b_hold) / max(1, len(
            [r for r in base if r["entry"][:4] in HOLD])), 1),
        "top8_kept": sum(1 for r in sorted([r for r in base if r["entry"][:4] in HOLD],
                                           key=lambda x: -x["R"])[:8] if r in b_hold)}
    return out


def simulate_exit(kl, entry_i, entry_px, variant):
    """Walk forward from the fill bar and apply one exit policy. Returns (R, days, why)."""
    stop = entry_px * (1 - STOP)
    best = entry_px
    for n in range(entry_i, len(kl)):
        b = kl[n]
        hi, lo, close = float(b[2]), float(b[3]), float(b[4])
        if lo <= stop:
            return (-1.0 - COST_R, n - entry_i + 1, "stop")
        best = max(best, hi)
        held = n - entry_i + 1
        if variant.get("tp") and hi >= entry_px * (1 + variant["tp"] / 100):
            # filled at the target, not at the bar high: taking the high is how a backtest invents money
            return (variant["tp"] / 100 / STOP - COST_R, held, f"tp{int(variant['tp'])}")
        if variant.get("trail"):
            # trail from the high water mark, never back above the entry by more than the trail
            trail = best * (1 - variant["trail"] / 100)
            if lo <= trail and trail > entry_px:
                return ((trail / entry_px - 1) / STOP - COST_R, held, f"trail{int(variant['trail'])}")
        ex = variant.get("exit_n", 10)
        if held >= ex:
            prior_low = min(float(x[3]) for x in kl[max(0, n - ex + 1): n + 1])
            if close < prior_low:
                return ((close / entry_px - 1) / STOP - COST_R, held, f"exit{ex}")
        if held >= variant.get("max_days", 60):
            return ((close / entry_px - 1) / STOP - COST_R, held, "cap")
    return None


def test_exits(data, base):
    """Same entries, different exits. The entries are the plain rule's, so this isolates the exit."""
    variants = {"base 10d": {"exit_n": 10}, "exit 20d": {"exit_n": 20, "max_days": 90},
                "exit 5d": {"exit_n": 5}, "tp +3R": {"tp": STOP * 100 * 3},
                "tp +2R": {"tp": STOP * 100 * 2},
                "trail 20%": {"trail": 20.0, "max_days": 90},
                "exit 10d, cap 120": {"exit_n": 10, "max_days": 120}}
    out = {}
    for name, v in variants.items():
        rows = []
        for r in base:
            kl = data.get(r["sym"])
            if not kl:
                continue
            i = idx_at(kl, ms(r["entry"]))
            if i is None or i + 1 >= len(kl):
                continue
            res = simulate_exit(kl, i, float(kl[i][1]), v)
            if not res:
                continue
            R, days, why = res
            rows.append({"entry": r["entry"], "R": round(R, 3), "days": days, "why": why})
        out[name] = {"all": stats(rows),
                     "holdout": stats([x for x in rows if x["entry"][:4] in HOLD])}
    return out


def test_xsmom(data):
    """Cross-sectional momentum: every Monday, long the top N coins by 60-day return."""
    out = {}
    without = {}
    for top_n in (2, 3, 5):
        rows = []
        for sym, kl in data.items():
            without[sym] = kl
        # build a weekly calendar from BTC's bars
        cal = [b[0] for b in data["BTCUSDT"]]
        for k in range(80, len(cal) - 1, 7):
            when = cal[k]
            if when < ms(START):
                continue
            ranked = []
            for sym, kl in data.items():
                i = idx_at(kl, when)
                if i is None or i < 61 or i + 1 >= len(kl):
                    continue
                c, past = float(kl[i][4]), float(kl[i - 60][4])
                if past <= 0:
                    continue
                ranked.append((c / past - 1, sym, kl, i))
            ranked.sort(reverse=True)
            for mom, sym, kl, i in ranked[:top_n]:
                if mom <= 0:
                    continue
                if i + 1 >= len(kl):
                    continue
                # fill at the next open: the ranking uses this bar's close, so this bar's open is a price
                # from before the signal existed, and filling there is how a momentum backtest invents money
                res = simulate_exit(kl, i + 1, float(kl[i + 1][1]), {"exit_n": 10, "max_days": 20})
                if res:
                    R, days, why = res
                    rows.append({"sym": sym, "entry": day(kl[i + 1][0]), "R": round(R, 3),
                                 "days": days, "why": why, "mom": round(mom, 3)})
        out[f"top{top_n}"] = {"all": stats(rows),
                              "holdout": stats([x for x in rows if x["entry"][:4] in HOLD]),
                              "trades_per_year": round(len(rows) / 4.9, 0)}
    return out


def test_retest(data, base):
    """A limit order at the broken level, filled only if price comes back to it inside five days.

    The broken level is the prior 20-day high, not the previous close, and the pullback has to happen
    after the breakout bar: checking the breakout bar's own low would fill almost every trade at a price
    nobody could have got, which is exactly the sort of backtest that invents money.
    """
    rows, skipped = [], 0
    for r in base:
        kl = data.get(r["sym"])
        if not kl:
            continue
        i = idx_at(kl, ms(r["entry"]))
        if i is None or i + 7 >= len(kl):
            continue
        level = max(float(x[2]) for x in kl[i - 21:i - 1])   # the prior 20-day high that was broken
        filled = None
        for k in range(i + 1, i + 6):
            if float(kl[k][3]) <= level:
                filled = k
                break
        if not filled:
            skipped += 1
            continue
        res = simulate_exit(kl, filled, level, {"exit_n": 10, "max_days": 60})
        if res:
            R, days, why = res
            rows.append({"sym": r["sym"], "entry": day(kl[filled][0]), "R": round(R, 3),
                         "days": days, "why": why})
    filled_n = len(rows)
    return {"all": stats(rows),
            "holdout": stats([x for x in rows if x["entry"][:4] in HOLD]),
            "fill_rate_pct": round(100 * filled_n / max(1, len(base)), 1),
            "unfilled": skipped}


def main():
    global base_trades_global
    want = set(a.strip("-") for a in sys.argv[1:]) or {"all"}
    data = load()
    base = base_trades(data)
    base_trades_global = base
    out = {"generated": str(datetime.now(timezone.utc))[:19], "coins": len(data),
           "window": [START, date.today().isoformat()], "baseline": {"all": stats(base),
                                                                    "fit": stats([r for r in base if r["entry"][:4] in FIT]),
                                                                    "holdout": stats([r for r in base if r["entry"][:4] in HOLD])}}
    print(f"baseline: {out['baseline']['all']}")
    print(f"  fit {out['baseline']['fit']}\n  holdout {out['baseline']['holdout']}")
    if want & {"all", "filter"}:
        out["filter"] = test_filter(base)
        f = out["filter"]
        print(f"\nfilter: expansion cut {f['expansion_cut']}x, alignment cut {f['above200_cut']}%")
        print(f"  expansion only   holdout {f['expansion_only']['holdout']}")
        print(f"  + alignment      holdout {f['expansion_plus_alignment']['holdout']}")
        print(f"  everything       holdout {f['everything_holdout']}")
        print(f"  kept {f['captured_share']}")
    if want & {"all", "exits"}:
        out["exits"] = test_exits(data, base)
        print("\nexits (same entries):")
        for k, v in out["exits"].items():
            print(f"  {k:<18} all {v['all']} holdout {v['holdout']}")
    if want & {"all", "xsmom"}:
        out["xsmom"] = test_xsmom(data)
        print("\ncross-sectional momentum:")
        for k, v in out["xsmom"].items():
            print(f"  {k:<6} all {v['all']} holdout {v['holdout']} ({v['trades_per_year']}/yr)")
    if want & {"all", "retest"}:
        out["retest"] = test_retest(data, base)
        print(f"\nretest entry: fill rate {out['retest']['fill_rate_pct']}% all {out['retest']['all']}"
              f" holdout {out['retest']['holdout']}")
    json.dump(out, open(OUT, "w"), indent=1)
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
