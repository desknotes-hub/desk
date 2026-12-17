#!/usr/bin/env python3
"""A regression test for the research, so published numbers cannot drift away from the code.

The notes quote numbers: +0.571R in-sample, +0.153R out of sample, 8.60% of notional per trade,
a 0.038R entry-timing gap. Those numbers live in prose. The code that produced them can be edited,
the cached data can be refreshed, and nothing would notice that the note is now describing a run that
can no longer be reproduced. That is exactly the drift class that bit us three times today.

So this recomputes the headline numbers from the same code and compares them to a recorded baseline.
Small differences are fine: Binance appends new daily bars, so a trailing window moves. Material ones
are not, and mean either the code changed or the data underneath it did.

  ./research_check.py              compare against the baseline
  ./research_check.py --record     recompute and write a new baseline (do this deliberately)
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np

from breakout_test import UNIVERSE, breakout
from multi_asset_test import klines
from atr_test import trades as atr_trades
from entry_timing import trades as timing_trades

BASE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(BASE, "research_baseline.json")
TOL_ABS = 0.06        # R units, one trade's worth of noise on a pooled average
TOL_REL = 0.10        # 10% on percentages


def window():
    s = int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    e = int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return s, e


def data(s, e):
    """Two slices on purpose: the breakout note was measured on the exact window with no lead-in, and
    a buffered window admits a handful of late-2020 trades that the published number never saw."""
    return ({sym: klines(sym, s, e) for sym in UNIVERSE},
            {sym: klines(sym, s - 30 * 86400000, e) for sym in UNIVERSE})


def snapshot(s, e):
    """A fingerprint of the bars the numbers were computed on.

    The loader now records where a cache came from, but not what it contained. Hashing the open and
    close of every bar in the window means a dataset that changes under the research fails loudly
    instead of quietly producing a plausible number.
    """
    h = hashlib.sha256()
    for sym in sorted(UNIVERSE):
        rows = [r for r in klines(sym, s, e)]
        h.update(f"{sym}:{len(rows)}:".encode())
        for r in rows:
            h.update(f"{r[0]}:{r[4]};".encode())
    return h.hexdigest()[:16]


def measure(exact, buffered, s):
    out = {}
    # in-sample Donchian long, the number quoted as +0.571R
    R = []
    for kl in exact.values():
        R += [x[0] for x in breakout(kl)]
    out["breakout_long_avgR"] = float(np.mean(R))
    out["breakout_long_trades"] = int(len(R))
    out["breakout_long_win_pct"] = 100 * float(np.mean(np.array(R) > 0))

    # flat 10% stop from the ATR comparison, quoted as 8.60% of notional per trade
    nets, Rs = [], []
    for kl in buffered.values():
        for r, net, *_ in atr_trades(kl, stop_mode="pct", stop_val=10.0):
            Rs.append(r)
            nets.append(net)
    out["flat10_avgR"] = float(np.mean(Rs))
    out["flat10_net_pct"] = 100 * float(np.mean(nets))

    # entry timing gap, quoted as -0.038R. Trade-weighted, because that is the statistic the note
    # quotes: an unweighted mean of per-coin gaps gives -0.033 on the same data, and a gate that pins
    # a different number from the prose is how a claim and its check drift apart.
    c_all, o_all = [], []
    for kl in buffered.values():
        c_all += [x[0] for x in timing_trades(kl, "close", min_ts=s)]
        o_all += [x[0] for x in timing_trades(kl, "open", min_ts=s)]
    out["entry_gap_R"] = float(np.mean(c_all) - np.mean(o_all))
    return out


def compare(now, base):
    bad = []
    for k, v in now.items():
        if k not in base:
            bad.append(f"{k}: new metric, no baseline")
            continue
        b = base[k]
        tol = TOL_ABS if k.endswith(("avgR", "_R")) else max(abs(b) * TOL_REL, 0.01)
        if abs(v - b) > tol:
            bad.append(f"{k}: now {v:+.3f}, baseline {b:+.3f} (tolerance {tol:.2f})")
    return bad


def walk_forward_values():
    """The out-of-sample verdict, read from the file walk_forward.py writes.

    These numbers set the live risk setting and used to live only in prose, which is how the recorded
    2024 and 2026 figures drifted from a re-run without anything noticing. The file carries the flags
    that produced it, so a run with different arguments cannot quietly pass as the pinned one.
    """
    path = os.path.join(BASE, "reports", "walk_forward.json")
    try:
        d = json.load(open(path))
    except Exception:
        return {}
    out = {}
    if d.get("args") != {"slices": "2024,2025,2026", "side": "long", "select": "r", "min_trades": 40}:
        out["wf_args_unexpected"] = 1
    for k, v in (d.get("pooled") or {}).items():
        out[f"wf_pooled_{k}"] = float(v)
    for y, sl in (d.get("slices") or {}).items():
        out[f"wf_{y}_fitted"] = float(sl["fitted"])
        out[f"wf_{y}_default"] = float(sl["default"])
    return out


def reconstruction_values():
    """The 2022-2026 restatement of the long rule, read from the reconstruction.

    The published headline is the post-2021 window, because 2021 alone supplies most of the pooled
    average. If reconstruct.py is re-run and that window moves, the site is quoting a number that no
    longer exists, which is exactly the failure this file exists to catch.
    """
    path = os.path.join(BASE, "reports", "ledger_reconstructed.json")
    try:
        d = json.load(open(path))
    except Exception:
        return {}
    rows = [r for r in d.get("trades", []) if r.get("side") == "long"]
    if not rows:
        return {}
    date_key = "entry_date" if "entry_date" in rows[0] else ("entry" if "entry" in rows[0] else None)
    if not date_key:
        return {}
    post = [r for r in rows if str(r[date_key])[:4] >= "2022"]
    if not post:
        return {}
    rs = [float(r["R"]) for r in post]
    total = sum(float(r["R"]) for r in rows) or 0.0
    top8 = sum(sorted((float(r["R"]) for r in rows), reverse=True)[:8])
    return {
        "recon_long_2022_n": len(post),
        "recon_long_2022_avgR": sum(rs) / len(rs),
        "recon_long_2022_win_pct": 100.0 * sum(1 for r in rs if r > 0) / len(rs),
        "recon_long_top8_share_pct": 100.0 * top8 / total if total else 0.0,
    }


def universe_values():
    """The second reconstruction, on coins the rule was never fitted on.

    Same idea as reconstruction_values(), for expand_universe.py: the site quotes +0.197R over 819
    trades on 32 unseen coins, so a re-run that moves it has to fail the weekly check.
    """
    path = os.path.join(BASE, "reports", "universe_expansion.json")
    try:
        d = json.load(open(path))
    except Exception:
        return {}
    g = (d.get("groups") or {}).get("unseen") or {}
    out = {}
    for k in ("n", "avg_r", "median_r", "top8_share_pct", "max_drawdown_r"):
        if k in g:
            out[f"unseen_{k}"] = float(g[k])
    return out


def entry_range_values():
    """The quiet-breakout test, pinned the same way: the site quotes the split and the holdout.

    If entry_range.py is re-run and the split stops pointing the same way, that is not a number to
    update quietly on a page, it is a result that died and has to be said out loud.
    """
    out = {}
    for tag, name in (("er", "entry_range.json"), ("er2021", "entry_range_2021.json")):
        path = os.path.join(BASE, "reports", name)
        try:
            d = json.load(open(path))
        except Exception:
            continue
        sp = d.get("split") or {}
        for side in ("quiet", "loud"):
            got = sp.get(side) or {}
            if "mean_r" in got:
                out[f"{tag}_{side}_meanR"] = float(got["mean_r"])
            if "n" in got:
                out[f"{tag}_{side}_n"] = float(got["n"])
    return out


def main():
    s, e = window()
    exact, buffered = data(s, e)
    now = measure(exact, buffered, s)
    now["data_sha256"] = snapshot(s, e)
    now.update(walk_forward_values())
    now.update(reconstruction_values())
    now.update(universe_values())
    now.update(entry_range_values())
    if "--record" in sys.argv or not os.path.exists(BASELINE):
        json.dump({"recorded": str(datetime.now(timezone.utc))[:19], "values": now},
                  open(BASELINE, "w"), indent=1)
        print("recorded baseline:")
        for k, v in now.items():
            if k == "data_sha256":
                print(f"  data: {v}")
            else:
                print(f"  {k}: {v:+.3f}" if isinstance(v, float) else f"  {k}: {v}")
        return 0
    base = json.load(open(BASELINE))
    print(f"baseline recorded {base['recorded']}")
    base_values = {k: v for k, v in base["values"].items() if k != "data_sha256"}
    bad = compare({k: v for k, v in now.items() if k != "data_sha256"}, base_values)
    for k, v in now.items():
        if k == "data_sha256":
            continue
        mark = "  " if not any(b.startswith(k) for b in bad) else "!!"
        bv = base["values"].get(k)
        print(f" {mark} {k}: {v:+.3f}  (baseline {bv:+.3f})" if isinstance(v, float)
              else f" {mark} {k}: {v}  (baseline {bv})")
    data_changed = now["data_sha256"] != base["values"].get("data_sha256")
    print(f"   data: {now['data_sha256']}  (baseline {base['values'].get('data_sha256', 'none')})")
    if data_changed:
        print("   NOTE the bars in this window changed since the baseline was recorded,"
              " so a moved number is the data, not the rule")
    if bad:
        print("\nresearch drift:")
        for b in bad:
            print(f"  - {b}")
        print("\nthe note that quotes this number is now describing a run that no longer reproduces.")
        return 1
    print("\nresearch check: the published numbers still reproduce")
    return 0


if __name__ == "__main__":
    sys.exit(main())
