#!/usr/bin/env python3
"""The graduated cohort, measured on history instead of on patience.

`pump.py` can only see a token while it sits on the launch curve, so a graduated token used to leave the
dataset at the moment it became interesting. Waiting for the follower to accumulate a series would take weeks.

This takes the other route. GeckoTerminal publishes OHLCV for any pool, so a token that graduated last week can
be measured today, from its own candles, with no forward wait at all. The cost is that everything here is
retrospective, so this file is for finding whether a rule is worth a forward test, never for the forward test
itself.

  ./grad.py discover   ask DexScreener which curve mints now have a real pool (30 a call)
  ./grad.py seed       resolve graduated tokens we already know to their post-graduation pool
  ./grad.py candles    download 5-minute candles from the pool's first candle
  ./grad.py test       run the declared rules over the candles and split the result

Why discover instead of seed: the observer only ever saw the launch curve, and the candle endpoint returns the
most recent 500 bars, so a token that graduated three days ago has nothing left of its first hour. Pool
creation is the one timestamp we can always get hold of, so the cohort is built from new pools and the candles
are paged backwards until they reach the pool's first bar.

The rules are fixed before the data and reported whether or not they work. All of them pay 3% a side.

  A migration minute  first 5m close, -30% stop, 60 minute clock
  B wait 15           close at T+15m, hold 24h, no stop
  C wait 60           close at T+60m, hold 24h, no stop
  D hold from first   first 5m close, hold 24h, no stop
  E the dip           wait for a low at 70% of the first close, buy there, hold to the end of the data
  F first leg         first 5m close, +50% target, -30% stop, 24h clock
"""
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data", "pump")
SEED = os.path.join(DATA, "grad-seed.jsonl")
CANDLES = os.path.join(DATA, "grad-candles.jsonl")
HOLDERS = os.path.join(DATA, "grad-holders.jsonl")
OBS = os.path.join(DATA, "obs.jsonl")
MIGRATED = os.path.join(DATA, "migrated.jsonl")
REPORT = os.path.join(BASE, "reports", "grad.json")

API = "https://api.geckoterminal.com/api/v2"
UA = {"User-Agent": "desk-research/1.0", "Accept": "application/json"}


def _load_cg_key():
    """A keyless GeckoTerminal quota is per IP and shared with everyone else on that IP, which on
    2026-12-22 meant eight of ten sequential requests refused. A demo key makes the 100/minute quota
    ours. Absent the file, nothing changes."""
    try:
        with open(os.path.expanduser("~/.config/goose/coingecko.json")) as f:
            return (json.load(f) or {}).get("key")
    except Exception:
        return None


_CG_KEY = _load_cg_key()
if _CG_KEY:
    UA["x-cg-demo-api-key"] = _CG_KEY
CURVE_DEX = "pump-fun"
GRADUATION_FDV = 60000       # a token at this fdv is at or past the curve's end
API_DS = "https://api.dexscreener.com/tokens/v1/solana/"
MIN_CALL_GAP = 8.0           # measured: three OHLCV calls at four second spacing is already two 429s
SEEN = os.path.join(DATA, "seen.jsonl")
# pools that a pump.fun curve graduates into. Anything on another dex is somebody else's launch.
MIGRATION_DEXES = ("pumpswap", "raydium", "meteora", "orca", "raydium-cpmm")
PUMP_SUFFIX = "pump"         # pump.fun mints end in this, which is a free graduation signal
CANDLE_PAGES = 3             # 5 pages of 500 five-minute bars is 8.6 days back, enough to reach creation
COST_PER_SIDE = 0.03
STOP = -0.30
HOLD_MIN = 60


def load(path):
    out = []
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except Exception:
                    continue
    return out


def append(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(row) + "\n")


_last = [0.0]


def get(url, tries=4):
    """A JSON body, None for 404, FAILED for anything that did not answer. Slow by default and patient on 429."""
    for n in range(tries):
        gap = MIN_CALL_GAP - (time.time() - _last[0])
        if gap > 0:
            time.sleep(gap)
        _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code == 429:
                time.sleep(min(30, 6 * (n + 1)))
                continue
            time.sleep(3)
        except Exception:
            time.sleep(3)
    return FAILED


FAILED = object()


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def mints_to_seed():
    """Every mint we have reason to think graduated: the follower's rows, then any launch that printed a
    market cap at or past the end of the curve."""
    out = {}
    for m in load(MIGRATED):
        if m.get("to_pool"):
            out[m["mint"]] = {"mint": m["mint"], "name": m.get("name"), "pool": m["to_pool"],
                              "dex": m.get("dex"), "from": "follower"}
    peak = {}
    for o in load(OBS):
        m = o.get("mint")
        f = o.get("fdv") or 0
        if m and f > peak.get(m, 0):
            peak[m] = f
    for m, f in peak.items():
        if f >= GRADUATION_FDV and m not in out:
            out[m] = {"mint": m, "name": None, "pool": None, "dex": None, "from": "obs-peak",
                      "peak_fdv": f}
    return list(out.values())


def seen_mints():
    out = set()
    for r in load(SEEN):
        if r.get("mint"):
            out.add(r["mint"])
    return out


def candidates():
    """Mints worth asking about, most-likely-graduated first. The observer only saw the curve, so the ordering
    question is which of those went on to exist as a real pool; peak fdv is the only prior we have."""
    peak = {}
    for o in load(OBS):
        m, f = o.get("mint"), o.get("fdv") or 0
        if m and f > peak.get(m, 0):
            peak[m] = f
    known = {s["mint"] for s in load(SEED)}
    out = [m for m in peak if m not in known]
    out.sort(key=lambda m: -peak[m])
    return out


def discover(batches=40, size=30):
    """Ask DexScreener, thirty mints at a time, whether a token we watched on the curve now has a real pool.

    This is the part that makes a graduated cohort possible without waiting: the mint list is ours, the answer
    is a pool address and a creation time, and thirty answers cost one request. Graduation here means the mint
    was seen on the pump.fun curve by our own observer and now trades on a migration dex. No guessing from
    tickers, no new_pools lottery where nineteen of twenty rows are still on the curve.
    """
    todo = candidates()
    added = checked = empty = 0
    for i in range(0, min(len(todo), batches * size), size):
        batch = todo[i:i + size]
        d = get(API_DS + ",".join(batch))
        if d is FAILED:
            print("discover: feed refused, stopping")
            break
        checked += len(batch)
        hit = False
        for p in d or []:
            dex = p.get("dexId")
            base = (p.get("baseToken") or {}).get("address")
            if dex not in MIGRATION_DEXES or base not in batch:
                continue
            created = p.get("pairCreatedAt")
            append(SEED, {"mint": base, "name": ((p.get("baseToken") or {}).get("symbol") or "")[:20],
                          "pool": p.get("pairAddress"), "dex": dex,
                          "created_at": datetime.fromtimestamp(created / 1000, timezone.utc).strftime(
                              "%Y-%m-%dT%H:%M:%SZ") if created else None,
                          "fdv": num((p.get("fdv") or 0)), "liquidity": num((p.get("liquidity") or {}).get("usd")),
                          "volume_24h": num((p.get("volume") or {}).get("h24")), "from": "discover",
                          # the time the reserve was read: liquidity is ex-ante only if the lag from creation
                          # is known, so every future gate can be split into "read early" and "read late"
                          "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            added += 1
            hit = True
        if not hit:
            empty += 1
    print(f"discover: {checked} mints asked, {added} graduated pools found, {len(todo) - checked} still queued")
    return 0


def seed(max_new=40):
    """Resolve a mint to the pool it graduated into. One request a token, so this is the slow part."""
    have = {s["mint"] for s in load(SEED)}
    todo = [m for m in mints_to_seed() if m["mint"] not in have]
    todo.sort(key=lambda m: -(m.get("peak_fdv") or 0))
    added = refused = 0
    for c in todo[:max_new]:
        if c.get("pool"):
            append(SEED, {"mint": c["mint"], "name": c.get("name"), "pool": c["pool"], "dex": c.get("dex"),
                          "created_at": None, "from": c["from"]})
            added += 1
            continue
        d = get(f"{API}/networks/solana/tokens/{c['mint']}/pools?page=1")
        if d is FAILED:
            refused += 1
            if refused >= 3:
                print("seed: the feed keeps refusing, stopping here")
                break
            continue
        if not d or not d.get("data"):
            append(SEED, {"mint": c["mint"], "pool": None, "dex": None, "from": c["from"],
                          "note": "no pool listed"})
            continue
        best = None
        for p in d["data"]:
            a = p["attributes"]
            dx = p["relationships"]["dex"]["data"]["id"]
            if dx == CURVE_DEX:
                continue
            if best is None or (num(a.get("reserve_in_usd")) or 0) > (num(best["attributes"].get("reserve_in_usd")) or 0):
                best = p
        if best is None:
            append(SEED, {"mint": c["mint"], "pool": None, "dex": None, "from": c["from"],
                          "note": "still on the curve"})
            continue
        a = best["attributes"]
        append(SEED, {"mint": c["mint"], "name": (a.get("name") or "")[:40], "pool": a["address"],
                      "dex": best["relationships"]["dex"]["data"]["id"],
                      "created_at": a.get("pool_created_at"), "fdv": num(a.get("fdv_usd")),
                      "liquidity": num(a.get("reserve_in_usd")), "from": c["from"]})
        added += 1
    print(f"seed: {added} new, {len(todo)} were pending")
    return 0


def candles(max_new=25, aggregate=5, limit=500, min_liquidity=0):
    """5-minute candles from the pool's first bar, not just the last 41 hours.

    The endpoint returns the most recent page, so a pool opened days ago needs to be walked backwards with
    before_timestamp until a page reaches pool_created_at. Newest pools first, because a fresh graduation still
    has its whole life inside one page and is where the interesting question lives.
    """
    have = {c["pool"] for c in load(CANDLES)}
    todo = [s for s in load(SEED) if s.get("pool") and s["pool"] not in have
            and (s.get("liquidity") or 0) >= min_liquidity]
    # tradeable first: the quota is the scarce thing, so spend it on pools somebody could actually trade
    todo.sort(key=lambda s: -(s.get("liquidity") or 0))
    got = rows_total = 0
    for s in todo[:max_new]:
        created = None
        if s.get("created_at"):
            try:
                created = datetime.strptime(s["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc).timestamp()
            except ValueError:
                created = None
        rows, before, complete = [], None, False
        for _ in range(CANDLE_PAGES):
            url = (f"{API}/networks/solana/pools/{s['pool']}/ohlcv/minute?aggregate={aggregate}"
                   f"&limit={limit}&currency=usd")
            if before:
                url += f"&before_timestamp={int(before)}"
            d = get(url)
            if d is FAILED:
                break
            chunk = ((d or {}).get("data") or {}).get("attributes", {}).get("ohlcv_list") or []
            if not chunk:
                break
            rows = chunk + rows
            oldest = min(r[0] for r in chunk)
            if created is None or oldest <= created + aggregate * 60 or len(chunk) < limit:
                complete = True
                break
            before = oldest - 1
        if not rows:
            print(f"candles: no bars for {s['pool']}")
            continue
        for ts, o, h, l, c, v in rows:
            append(CANDLES, {"mint": s["mint"], "pool": s["pool"], "t": ts,
                             "o": o, "h": h, "l": l, "c": c, "v": v,
                             "from_creation": complete})
        got += 1
        rows_total += len(rows)
    print(f"candles: {got} pools, {rows_total} bars, {len(have)} already had data"
          f" (gate ${min_liquidity:,} liquidity, {max(0, len(todo) - max_new)} pools still queued)")
    return 0


def holders(max_new=40, max_seconds=600):
    """Who owns the token, from the one endpoint that answers it for free.

    The candle hunt concluded that a graduated coin's whole outcome is one event, the pool draining, and that no
    price or volume feature predicted it. Holder concentration is the obvious next suspect and it is available
    at the moment of the decision: top-ten share, total holder count, whether the mint authority is still live,
    and whether GeckoTerminal already thinks it is a honeypot. One call a mint, appended, never overwritten, so
    the snapshot keeps the time it was taken.
    """
    have = {h["mint"] for h in load(HOLDERS)}
    todo = [s for s in load(SEED) if s.get("mint") and s["mint"] not in have]
    # a deadline, because a job that hammers a throttled endpoint holds the shared lock and starves the very
    # follower whose samples matter more. One harvest of mine did exactly that for half an hour.
    deadline = time.time() + max_seconds
    # pools that already have candles first: a holder snapshot is only worth a scarce call if it joins to a
    # series we can score
    scored = {c["mint"] for c in load(CANDLES)}
    todo.sort(key=lambda s: (s.get("mint") in scored, s.get("liquidity") or 0), reverse=True)
    got = refused = 0
    for s in todo[:max_new]:
        if time.time() > deadline:
            print(f"holders: deadline hit after {got} snapshots, handing the lock back")
            break
        d = get(f"{API}/networks/solana/tokens/{s['mint']}/info")
        if d is FAILED:
            refused += 1
            if refused >= 3:
                print("holders: feed refusing, stopping")
                break
            continue
        a = ((d or {}).get("data") or {}).get("attributes") or {}
        h = a.get("holders") or {}
        dist = h.get("distribution_percentage") or {}
        append(HOLDERS, {"mint": s["mint"], "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "count": h.get("count"), "top10": num(dist.get("top_10")),
                         "p11_20": num(dist.get("11_20")), "p21_40": num(dist.get("21_40")),
                         "rest": num(dist.get("rest")), "mint_authority": a.get("mint_authority"),
                         "freeze_authority": a.get("freeze_authority"), "honeypot": a.get("is_honeypot"),
                         "gt_score": num(a.get("gt_score")),
                         "pool_created_at": s.get("created_at"), "liquidity": s.get("liquidity")})
        got += 1
    print(f"holders: {got} snapshots taken, {len(have)} already had one, "
          f"{max(0, len(todo) - max_new)} queued")
    return 0


def bars_by_pool():
    """One series a pool, one bar a timestamp.

    Two runs of this file that ignore the shared lock will fetch the same pool at the same time and append every
    bar twice, which doubles volume screens and bar counts. That happened once; the loader now refuses to
    believe it rather than trusting the writer.
    """
    out, seen = {}, set()
    for r in load(CANDLES):
        key = (r["pool"], r["t"])
        if key in seen:
            continue
        seen.add(key)
        out.setdefault(r["pool"], []).append(r)
    for p in out:
        out[p].sort(key=lambda r: r["t"])
    return out


def stats(vals):
    if not vals:
        return {}
    v = sorted(vals)
    return {"n": len(v), "median": round(statistics.median(v), 1), "mean": round(statistics.fmean(v), 1),
            "win_pct": round(100 * sum(1 for x in v if x > 0) / len(v), 1),
            "best": round(max(v), 1), "worst": round(min(v), 1)}


def net(gross, cost=COST_PER_SIDE):
    return (1 + gross) * (1 - cost) ** 2 - 1


def index_at(series, minutes):
    """The first bar at or after `minutes` into the pool's life."""
    start = series[0]["t"]
    for i, b in enumerate(series):
        if (b["t"] - start) / 60 >= minutes:
            return i
    return None


def walk(series, i, hold_min, stop, target=None):
    """Hold from bar i, leave on the stop, the target, the clock, or the last bar."""
    if i is None or i >= len(series) or not series[i]["c"]:
        return None
    entry = series[i]["c"]
    stop_px = entry * (1 + stop) if stop is not None else None
    tgt_px = entry * (1 + target) if target is not None else None
    exit_px, why, minutes = series[-1]["c"], "end", (series[-1]["t"] - series[i]["t"]) / 60
    for b in series[i + 1:]:
        held = (b["t"] - series[i]["t"]) / 60
        if stop_px is not None and b["l"] and b["l"] <= stop_px:
            exit_px, why, minutes = stop_px, "stop", held
            break
        if tgt_px is not None and b["h"] and b["h"] >= tgt_px:
            exit_px, why, minutes = tgt_px, "target", held
            break
        if held >= hold_min:
            exit_px, why, minutes = b["c"], "clock", held
            break
    return {"net_pct": round(net(exit_px / entry - 1) * 100, 1), "why": why,
            "minutes": round(minutes, 1), "entry": entry}


def dip_entry(series, drop=0.30, within=1440):
    """The dip rule needs a fill, not a hope: the first low that touches 70% of the first close."""
    if not series or not series[0]["c"]:
        return None
    start, level = series[0]["t"], series[0]["c"] * (1 - drop)
    for i, b in enumerate(series[1:], 1):
        if (b["t"] - start) / 60 > within:
            return None
        if b["l"] and b["l"] <= level:
            return i
    return None


def evaluate(gates=(0, 5000, 25000)):
    """Every declared rule over every series that has candles, split by time so a fitted rule has nowhere to
    hide, and repeated under liquidity gates.

    The gate is the point. Most pumpswap pools that a graduation opens carry around $1,200 of reserve, which is
    a price series in the sense that a number exists and a market in no sense at all: a single $40 trade prints
    a 100x high. Reporting the ungated cohort on its own would be reporting dust.
    """
    bars = bars_by_pool()
    seeds = {s["pool"]: s for s in load(SEED) if s.get("pool")}
    holders_by_mint = {h["mint"]: h for h in load(HOLDERS)}
    tickets = []
    for pool, series in bars.items():
        if len(series) < 2:
            continue
        s = seeds.get(pool, {})
        first = series[0]
        early = [b for b in series if (b["t"] - first["t"]) <= 900]
        vol_early = sum((b.get("v") or 0) for b in early)
        h = holders_by_mint.get(s.get("mint")) or {}
        row = {"pool": pool, "mint": s.get("mint"), "dex": s.get("dex"), "start": first["t"],
               "holders_n": h.get("count"), "top10": h.get("top10"), "honeypot": h.get("honeypot"),
               "mint_auth": h.get("mint_authority"),
               "bars": len(series), "hours": round((series[-1]["t"] - first["t"]) / 3600, 1),
               "fdv": s.get("fdv"), "liquidity": s.get("liquidity"),
               "vol_15m": round(vol_early, 1),
               # depth, as seen from the entry candle and nothing else: a pool with real reserve cannot print a
               # 400% intrabar range on its first five minutes, and one with a thousand dollars cannot avoid it
               "range_5m": round((first["h"] - first["l"]) / first["c"], 3) if first["c"] else None,
               "held_90pct": 1 if early and min(b["l"] or 0 for b in early) > first["c"] * 0.9 else 0,
               "from_creation": bool(series[0].get("from_creation")), "rules": {}}
        # A: the migration minute, as pre-registered in the earlier note
        a = walk(series, 0, HOLD_MIN, STOP)
        if a:
            row["rules"]["A_migration_minute"] = a
        # B and C: wait out the migration chaos, then hold a day
        for label, mins in (("B_wait_15", 15), ("C_wait_60", 60)):
            t = walk(series, index_at(series, mins), 1440, None)
            if t:
                row["rules"][label] = t
        # D: straight in at the first close, hold a day, no stop
        d = walk(series, 0, 1440, None)
        if d:
            row["rules"]["D_hold_from_first"] = d
        # E: buy the 30% dip if it comes within a day, then hold to the end of the data
        i = dip_entry(series)
        if i is not None:
            e = walk(series, i, 10 ** 6, None)
            if e:
                row["rules"]["E_the_dip"] = e
        # F: first leg with a target
        f = walk(series, 0, 1440, -0.30, target=0.50)
        if f:
            row["rules"]["F_first_leg"] = f
        tickets.append(row)

    tickets.sort(key=lambda r: r["start"])
    names = ("A_migration_minute", "B_wait_15", "C_wait_60", "D_hold_from_first", "E_the_dip",
             "F_first_leg")
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "cost_per_side_pct": COST_PER_SIDE * 100, "pools_with_candles": len(bars), "gates": {}}
    for gate in gates:
        keep = [r for r in tickets if (r.get("liquidity") or 0) >= gate]
        out["gates"][f"liquidity_{gate}"] = summary(keep, names)
    json.dump(out, open(REPORT, "w"), indent=1)
    with open(os.path.join(BASE, "reports", "grad-tickets.jsonl"), "w") as f:
        for r in tickets:
            f.write(json.dumps(r) + "\n")
    for gate, d in out["gates"].items():
        print(f"{gate}: {d['tickets']} pools, {d['pools_from_creation']} with a full history")
        for name in names:
            s = d["rules"][name]["all"]
            if s:
                print(f"  {name:<20} n={s['n']:<3} median {s['median']:>7}%  mean {s['mean']:>7}%  "
                      f"win {s['win_pct']:>5}%  exits {d['rules'][name]['exits']}")
        for label, x in d["screens"].items():
            if x["yes"] and x["no"]:
                print(f"  screen {label}: yes n={x['yes']['n']} mean {x['yes']['mean']}% | "
                      f"no n={x['no']['n']} mean {x['no']['mean']}%")
    return 0


def summary(tickets, names):
    half = len(tickets) // 2
    out = {"tickets": len(tickets),
           "pools_from_creation": sum(1 for r in tickets if r["from_creation"]),
           "rules": {}, "by_exit": {}, "screens": {}, "naive": {}}
    for name in names:
        got = [r for r in tickets if name in r["rules"]]
        vals = [r["rules"][name]["net_pct"] for r in got]
        h = len(got) // 2
        out["rules"][name] = {
            "taken": len(got),
            "all": stats(vals),
            "first_half": stats([r["rules"][name]["net_pct"] for r in got[:h]]),
            "second_half": stats([r["rules"][name]["net_pct"] for r in got[h:]]),
            "median_minutes": round(statistics.median([r["rules"][name]["minutes"] for r in got]), 0)
            if got else None,
            "exits": {w: sum(1 for r in got if r["rules"][name]["why"] == w)
                      for w in ("stop", "target", "clock", "end")},
        }
    # what a holder of every graduation would have made, i.e. the market's own drift
    out["naive"] = {
        "median_hours_of_data": round(statistics.median([r["hours"] for r in tickets]), 1) if tickets else None,
        "pct_up_after_first_hour": round(100 * sum(1 for r in tickets if r["held_90pct"]) / len(tickets), 1)
        if tickets else None,
    }
    # the basket question: rule A's shape is a bad median with one enormous winner, so the honest unit of
    # account is a block of equal-sized positions, not a ticket.
    out["cohorts"] = {}
    for name in names:
        got = [r["rules"][name]["net_pct"] for r in tickets if name in r["rules"]]
        blocks = [got[i:i + 10] for i in range(0, len(got), 10)]
        out["cohorts"][name] = [{"n": len(b), "mean": round(statistics.fmean(b), 1),
                                 "median": round(statistics.median(b), 1),
                                 "positive": sum(1 for x in b if x > 0)} for b in blocks if b]

    med_vol = statistics.median([r["vol_15m"] for r in tickets]) if tickets else 0
    # A screen may only be scored against a rule whose entry happens after the screen is knowable. Scoring
    # "held for fifteen minutes" against an entry at the first close is look-ahead and inflates it badly:
    # the first version of this table did exactly that and reported +12.7% where the honest number is -2.0%.
    for label, pred, key in (
            ("held above 90% of the first close in the first 15m", lambda r: r["held_90pct"] == 1, "B_wait_15"),
            ("first-15m volume above the median", lambda r: r["vol_15m"] >= med_vol, "B_wait_15"),
            ("still trading after an hour", lambda r: r["hours"] >= 1, "C_wait_60"),
            # a missing snapshot is not a "no": it must drop out of both arms or the screen measures coverage
            ("top ten holders under 90% of supply",
             lambda r: None if r.get("top10") is None else r["top10"] < 90, "B_wait_15"),
            ("more than 500 holders",
             lambda r: None if r.get("holders_n") is None else r["holders_n"] > 500, "B_wait_15")):
        yes = [r["rules"][key]["net_pct"] for r in tickets
               if pred(r) is True and key in r["rules"]]
        no = [r["rules"][key]["net_pct"] for r in tickets
              if pred(r) is False and key in r["rules"]]
        out["screens"][label] = {"yes": stats(yes), "no": stats(no)}
    return out


def test():
    return evaluate()


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "test").strip()
    if cmd == "seed":
        return seed(int(sys.argv[2]) if len(sys.argv) > 2 else 40)
    if cmd == "candles":
        return candles(int(sys.argv[2]) if len(sys.argv) > 2 else 25,
                       min_liquidity=float(sys.argv[3]) if len(sys.argv) > 3 else 0)
    if cmd == "holders":
        return holders(int(sys.argv[2]) if len(sys.argv) > 2 else 40)
    if cmd == "discover":
        return discover(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    if cmd == "test":
        return evaluate()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
