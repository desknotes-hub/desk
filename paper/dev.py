#!/usr/bin/env python3
"""Do launches by the same dev behave differently? The test, not the opinion.

Every pump.fun create is signed by the wallet that paid for it, so the create transaction already names
the dev. sniper.py now stores that as `creator` on the rows it resolves; this script backfills the older
resolved rows and then groups the sampled launches by dev so the desk can see whether any dev's coins
run further than the average one.

Outcome per launch is the maximum price reached divided by the first price we managed to quote, taken
from the sniper's own ladder. That is the same tail the giga screen measures, so the two tables are
comparable. No trades are placed here.

  ./dev.py backfill 120   resolve the creator for up to 120 older rows (one RPC each)
  ./dev.py report         per-dev table for whatever creators are known
"""
import json
import os
import sys
import time
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import pump as P
import sniper as S

CREATES = S.CREATES
QUOTES = S.QUOTES
MIN_LAUNCHES = 3


def backfill(limit=100, gap=1.0):
    """Creator lookup for rows resolved before sniper.py stored it.

    The public RPC 429s on a burst, so this is deliberately paced: one call a second, and it stops on
    the first refusal rather than burning the shared budget the live sampler needs.
    """
    priced = set(mfe_by_mint())
    rows = P.load(CREATES)
    want = [r for r in rows if r.get("mint") and not r.get("creator")]
    # rows whose mint already has a price series first: those are the ones that can be graded
    want.sort(key=lambda r: (r.get("mint") not in priced, r.get("seen_at") or ""), reverse=False)
    done, refused = {}, 0
    for r in want[:limit]:
        if refused >= 3:
            print("  three refusals in a row, stopping to leave the budget alone")
            break
        try:
            tx = S.rpc("getTransaction", [r["sig"], {"maxSupportedTransactionVersion": 1,
                                                     "encoding": "jsonParsed",
                                                     "commitment": "confirmed"}])
        except Exception as e:
            refused += 1
            time.sleep(2.0 * refused)
            continue
        if not tx:
            continue
        c = S.creator_from_tx(tx)
        if c:
            done[r["sig"]] = c
        refused = 0
        time.sleep(gap)
    for r in rows:
        if r["sig"] in done:
            r["creator"] = done[r["sig"]]
    if done:
        with open(CREATES, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    known = sum(1 for r in rows if r.get("creator"))
    print(f"creators: {len(done)} resolved this run, {known} of {len(rows)} rows known, "
          f"{len(want) - len(done)} still open")
    return 0


def mfe_by_mint():
    """Max price over the ladder divided by the first quoted price, per mint."""
    first, top = {}, {}
    for q in P.load(QUOTES):
        m, px = q.get("mint"), q.get("price_sol")
        if not m or not px or px <= 0:
            continue
        try:
            t = datetime.fromisoformat(q["at"].replace("Z", "+00:00")).timestamp()
        except Exception:
            continue
        if m not in first or t < first[m][0]:
            first[m] = (t, px)
        top[m] = max(top.get(m, 0.0), px)
    return {m: top[m] / first[m][1] - 1 for m in first if first[m][1] > 0}


def report():
    mfe = mfe_by_mint()
    per = {}
    rows = P.load(CREATES)
    for r in rows:
        c, m = r.get("creator"), r.get("mint")
        if not c:
            continue
        d = per.setdefault(c, {"launches": 0, "priced": 0, "mfe": []})
        d["launches"] += 1
        if m in mfe:
            d["priced"] += 1
            d["mfe"].append(mfe[m])
    print(f"{len(per)} creators known, {len(rows)} launches logged, {len(mfe)} mints with a price series")
    if not per:
        print("nothing to group yet: run ./dev.py backfill 120 first")
        return 0
    allv = [v for d in per.values() for v in d["mfe"]]
    if allv:
        print(f"baseline: {len(allv)} priced launches, median mfe {sorted(allv)[len(allv) // 2]:+.1%}, "
              f"giga {100 * sum(1 for v in allv if v >= 2.0) / len(allv):.1f}%")
    multi = [(c, d) for c, d in per.items() if d["priced"] >= MIN_LAUNCHES]
    multi.sort(key=lambda x: -sum(x[1]["mfe"]) / len(x[1]["mfe"]))
    print(f"\ncreators with >={MIN_LAUNCHES} priced launches: {len(multi)}")
    for c, d in multi[:12]:
        v = sorted(d["mfe"])
        print(f"  {c[:12]} launches {d['launches']:3d} priced {d['priced']:3d} "
              f"median {v[len(v) // 2]:+7.1%} mean {sum(v) / len(v):+7.1%} "
              f"best {v[-1]:+8.1%} giga {sum(1 for x in v if x >= 2.0)}")
    return 0


if __name__ == "__main__":
    if "backfill" in sys.argv:
        i = sys.argv.index("backfill")
        n = int(sys.argv[i + 1]) if len(sys.argv) > i + 1 else 100
        sys.exit(backfill(n))
    sys.exit(report())
