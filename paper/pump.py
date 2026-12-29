#!/usr/bin/env python3
"""A forward-only experiment on pump.fun launches, polled often enough to enter early and leave early.

The question is whether a rule can buy brand-new Solana tokens and sell them at a profit quickly. Two
things make most answers to it worthless, and both are handled here structurally:

  1. Dead tokens vanish from every index, so a dataset of tokens with a price history is a dataset of
     survivors. Nothing here is reconstructed: every launch is logged before an outcome exists, and a token
     whose pool disappears is a total loss, not a missing row.
  2. Fine-grained exits need fine-grained prices. A 15-minute poll cannot see a +60% spike that lasted four
     minutes, so this polls every few minutes and records every observation it takes. The observations are
     the only price data the experiment is allowed to use; nothing is interpolated.

Events, not positions:

  seen.jsonl   one row per launch at first sight (the denominator, fixed at launch time)
  obs.jsonl    one row per observation (age, price, FDV, liquidity, 5m trade counts, vanished flag)

`report` replays a set of pre-registered variants over those observations. Nothing is stored as a position,
so the report is deterministic from the ledger and a variant can be replayed later without rewriting
history. Every variant is reported, including the ones that lose, because the whole value of a forward test
is that nobody gets to pick the winner afterwards.

  ./pump.py detect      the cheap pass, meant for every minute: two feed pages, new launches only
  ./pump.py scan        a wider snapshot of the launch feed, appending launches never seen before
  ./pump.py observe     price every token whose next scheduled observation is due
  ./pump.py report      replay the variants over everything recorded so far
  ./pump.py filters     do the detection-time features separate a launcher from a rug?
  ./pump.py sleeve      the lottery sleeve: one ticket per launch, sized for the tail not showing up
  ./pump.py tune        the filter screen re-run as the sample grows, with a two-halves stability split
  ./pump.py themes      does the ticker text, a proxy for what the coin rides, separate deaths from runners?
  ./pump.py follow      follow a launch across graduation onto its post-migration pool
  ./pump.py migrated    does the graduated cohort beat the tokens that never graduated?
  ./pump.py health      is the pipeline still detecting launches? alerts if it is not
  ./pump.py status      what is due next and how much is pending
"""
import bisect
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data", "pump")
SEEN = os.path.join(DATA, "seen.jsonl")
OBS = os.path.join(DATA, "obs.jsonl")
REPORT = os.path.join(BASE, "reports", "pump.json")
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

# Observation schedule, in minutes of token age. Dense at the start because that is where an early entry and
# an early exit live, then sparse: a token that is still worth watching after a day is worth watching daily.
SCHEDULE_MIN = (1, 3, 6, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1440, 2880)
# A launch a rule would actually have bought gets a dense schedule instead, because that is where the money
# would have been made or lost: every three minutes for the first half hour, then the usual points. The
# sparse schedule above answers "did it die", which needs a handful of prices; this one answers "what did it
# reach", which needs to be looking when it gets there.
DENSE_SCHEDULE = (1, 2, 3, 4, 5, 7, 9, 11, 13, 15, 17, 20, 23, 26, 30, 40, 50, 60, 90, 120, 180, 360, 1440)

# Pre-registered variants. Each is a full rule: entry gate, take profit, stop, time limit. They were written
# before the first launch was logged and they are all published together, winners and losers alike. Adding a
# variant later is allowed, but it is reported with the date it was added and scored only on what came after.
VARIANTS = {
    "early": {  # buy the ones that are already moving, five minutes in, and be gone in an hour
        "entry_min_age": 5, "fdv_min": 5_000, "fdv_max": 100_000,
        "buyers_5m_min": 5, "ratio_min": 1.5, "volume_5m_min": 100,
        "tp": 0.60, "stop": -0.60, "max_hold_min": 60,
    },
    "early_no_tp": {  # the same entry, no take profit: does leaving early actually help?
        "entry_min_age": 5, "fdv_min": 5_000, "fdv_max": 100_000,
        "buyers_5m_min": 5, "ratio_min": 1.5, "volume_5m_min": 100,
        "tp": None, "stop": -0.60, "max_hold_min": 60,
    },
    "mid": {  # fifteen minutes in, a bigger move allowed, three hours to work
        "entry_min_age": 15, "fdv_min": 10_000, "fdv_max": 200_000,
        "buyers_5m_min": 10, "ratio_min": 2.0, "volume_5m_min": 300,
        "tp": 1.00, "stop": -0.60, "max_hold_min": 180,
    },
    "first": {  # added 16:40, after the data said the move is over before five minutes: buy at first sight
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": 0.50, "stop": -0.50, "max_hold_min": 30,
        "forward_only_since": "2026-12-18T15:40:00+00:00",
    },
    "first_no_tp": {  # the same, no target: does taking half at +50% beat letting it run half an hour
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": None, "stop": -0.50, "max_hold_min": 30,
        "forward_only_since": "2026-12-18T15:40:00+00:00",
    },
    "quick": {  # fast in, fast out on time alone: fifteen minutes, a tight stop, no target
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": None, "stop": -0.30, "max_hold_min": 15,
        "forward_only_since": "2026-12-18T16:00:00+00:00",
    },
    "quick_tp": {  # the same entry with a +40% target: does a small quick target pay where +50% did not
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": 0.40, "stop": -0.30, "max_hold_min": 15,
        "forward_only_since": "2026-12-18T16:00:00+00:00",
    },
    "guarded": {  # added 17:10 on the first 28 launch sample: liquidity behind the price, and buyers who
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,   # are not one wallet talking to itself
        "buyers_5m_min": 3, "ratio_min": 1.0, "volume_5m_min": 20,
        "liq_over_fdv_min": 0.35, "trades_per_buyer_max": 6.0,
        "tp": 0.40, "stop": -0.30, "max_hold_min": 15,
        "forward_only_since": "2026-12-18T16:10:00+00:00",
    },
    "guarded_no_tp": {  # the same guard, no target: the desk's default suspicion of truncating tails
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 3, "ratio_min": 1.0, "volume_5m_min": 20,
        "liq_over_fdv_min": 0.35, "trades_per_buyer_max": 6.0,
        "tp": None, "stop": -0.30, "max_hold_min": 15,
        "forward_only_since": "2026-12-18T16:10:00+00:00",
    },
    "rest15k": {  # added 17:40 on the user's own observation from trading this market: even launches that
        # end badly often come to rest above fifteen thousand of market cap, so the exit is a market cap
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": None, "tp_fdv": 15_000, "stop": -0.60, "max_hold_min": 60,
        "forward_only_since": "2026-12-18T16:40:00+00:00",
    },
    "rest15k_low": {  # the same market-cap exit, but only on launches still far below it: buying at fifteen
        # thousand and selling at fifteen thousand is not a trade, it is a fee, and the first version did that
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 8_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": None, "tp_fdv": 15_000, "stop": -0.60, "max_hold_min": 60,
        "forward_only_since": "2026-12-18T16:40:00+00:00",
    },
    "quick10": {  # added 17:45 on the user's read of this market: the run is inside the first ten minutes,
        # so the exit is a price point inside ten minutes, not a clock running to fifteen
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": 0.50, "stop": -0.30, "max_hold_min": 10,
        "forward_only_since": "2026-12-18T16:45:00+00:00",
    },
    "quick10_15k": {  # the same ten minutes, but the chosen price point is a market cap: sell at FDV 15k
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 8_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "tp": None, "tp_fdv": 15_000, "stop": -0.30, "max_hold_min": 10,
        "forward_only_since": "2026-12-18T16:45:00+00:00",
    },
    "forming": {  # added 17:50. The obvious negative result so far is that buying at detection buys coins that
        # never move: 32 of 37 well-observed entries never left 3k. So this waits for the first move instead,
        # buys the first observation at 5-15k FDV with real buyers, and sells at 30k or in fifteen minutes
        "entry_min_age": 0, "fdv_min": 5_000, "fdv_max": 15_000,
        "buyers_5m_min": 5, "ratio_min": 1.2, "volume_5m_min": 50,
        "tp": None, "tp_fdv": 30_000, "stop": -0.30, "max_hold_min": 15,
        "forward_only_since": "2026-12-18T16:45:00+00:00",
    },
    "quiet_forming": {  # added 17:55 after launches_10m scored AUC 0.845 for death in the latest half, which
        # is one half only: a flood of launches in the ten minutes before entry is the strongest death signal
        # this screen has produced. Registered forward-only because the number was seen before the rule existed
        "entry_min_age": 0, "fdv_min": 5_000, "fdv_max": 15_000,
        "buyers_5m_min": 5, "ratio_min": 1.2, "volume_5m_min": 50,
        "launches_10m_max": 160,
        "tp": None, "tp_fdv": 30_000, "stop": -0.30, "max_hold_min": 15,
        "forward_only_since": "2026-12-18T16:55:00+00:00",
    },
    "low_vol": {  # added 21:55 after vol_per_trade was the only feature stable in both halves at n=567
        # (AUC 0.337 for ran, low bucket 9.9% ran vs 3.5% high). Registered forward-only because the
        # threshold was read off the same data; only launches after this timestamp count.
        "entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000,
        "buyers_5m_min": 1, "ratio_min": 1.0, "volume_5m_min": 20,
        "vol_per_trade_max": 22.2,
        "tp": 0.50, "stop": -0.30, "max_hold_min": 10,
        "forward_only_since": "2026-12-18T20:55:00+00:00",
    },
    "late": {  # the original checkpoint: thirty minutes, doubled target, a day to get there
        "entry_min_age": 30, "fdv_min": 10_000, "fdv_max": 200_000,
        "buyers_5m_min": 25, "ratio_min": 2.0, "volume_5m_min": 500,
        "tp": 1.00, "stop": -0.60, "max_hold_min": 1440,
    },
}
VARIANT_ADDED = {k: ("2026-12-18T15:40:00+00:00" if v.get("forward_only_since") else "2026-12-18T12:00:00+00:00")
                 for k, v in VARIANTS.items()}
COST_PER_SIDE = 0.02            # pump.fun's 1% curve fee plus slippage, base case
RATE_SLEEP = 2.6                # GeckoTerminal free tier is thirty requests a minute, and it says so with 429s
MAX_FAILURES_PER_RUN = 3        # after three failed requests in a row the run stops instead of guessing
SCAN_PAGES = 4                  # ~4 pages covers the couple of minutes since the last scan
SAMPLE_ONE_IN = 3               # follows one launch in three, chosen by hash of the mint, not by hand
# Changed from 1-in-6 at 17:15 on 2026-12-18: the rug analysis needed follow-ups, and observe had capacity
# to spare. The sample is still chosen by hash, but the rate change is a real change in the sample, so
# anything scored across it is dated in the report.
OBSERVE_CAP = 20                # superseded by MULTI_PER_RUN/FALLBACK_PER_RUN; kept so old notes still read
OBSERVE_DEADLINE_S = 100        # hard stop so a slow run cannot hold the ledger past the next cron tick


FAILED = object()     # a request that did not answer is not the same thing as a pool that is gone


def get(url, tries=2):
    """A real answer, FAILED, or None for a 404. The distinction matters: an earlier version of this file
    treated a rate-limited request as a dead token and wrote a -100% row for it, which turned other people's
    rate limits into the experiment's central finding."""
    backoff = RATE_SLEEP
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            wait = backoff
            if e.code == 429:
                # retrying harder into someone else's rate limit just extends the outage: a minute later cron
                # runs again regardless, so wait a bounded time and give the slot back
                ra = e.headers.get("Retry-After")
                try:
                    if ra is not None:
                        wait = min(10.0, max(backoff, float(ra)))
                except ValueError:
                    pass
                backoff *= 1.5
            time.sleep(wait)
        except Exception:
            time.sleep(backoff)
    return FAILED


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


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


def now_utc():
    return datetime.now(timezone.utc)


def age_min(row):
    """Age of the token at the observation, measured from the pool's creation time when the feed gave us one."""
    if row.get("age_min") is not None:
        return row["age_min"]
    try:
        created = datetime.fromisoformat(row["created"].replace("Z", "+00:00"))
        seen = datetime.fromisoformat(row["first_seen"])
        return round((created - seen).total_seconds() / 60, 1)
    except Exception:
        return None


def scan(pages=SCAN_PAGES):
    """Log every pump-fun pool the feed shows, qualified or not. The unqualified ones are the denominator."""
    known = {(r["mint"], r["pool"]) for r in load(SEEN)}
    now = now_utc()
    added = 0
    for page in range(1, pages + 1):
        d = get(f"{API}/networks/solana/new_pools?page={page}")
        if d is FAILED or not d or not d.get("data"):
            continue
        for p in d["data"]:
            dex = p["relationships"]["dex"]["data"]["id"]
            if dex != "pump-fun":
                # A migration, seen for free: the feed carries every dex, so a pumpswap or raydium pool whose
                # mint we already logged as a launch is a graduation with a timestamp and a price attached.
                # This is the cheap half of `follow`; the expensive half probes mints that graduated before
                # the feed was watching them.
                if dex in MIGRATION_DEXES:
                    seen_mints = {r["mint"] for r in load(SEEN)}
                    mint = p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
                    a = p["attributes"]
                    if mint in seen_mints and mint not in {m["mint"] for m in migrations()}:
                        append(MIGRATED, {"mint": mint, "name": a.get("name"),
                                          "from_pool": None, "to_pool": a["address"], "dex": dex,
                                          "at": (a.get("pool_created_at") or now.isoformat(timespec="seconds")),
                                          "peak_fdv": None, "state": "migrated",
                                          "price": num(a.get("base_token_price_usd")),
                                          "fdv": num(a.get("fdv_usd")),
                                          "liquidity": num(a.get("reserve_in_usd")),
                                          "detection": "feed"})
                        holder_snapshot(mint, a["address"], "feed")
                continue
            a = p["attributes"]
            mint = p["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            if (mint, a["address"]) in known:
                continue
            created = a.get("pool_created_at")
            age = None
            if created:
                try:
                    age = round((now - datetime.fromisoformat(created.replace("Z", "+00:00")))
                                .total_seconds() / 60, 1)
                except Exception:
                    age = None
            t5 = (a.get("transactions") or {}).get("m5") or {}
            launcher = {"first_seen": now.isoformat(timespec="seconds"), "created": created,
                          "age_min_at_seen": age, "mint": mint, "pool": a["address"],
                          "name": a.get("name"),
                          "price": num(a.get("base_token_price_usd")),
                          "fdv": num(a.get("fdv_usd")),
                          "liquidity": num(a.get("reserve_in_usd")),
                          "buyers_5m": t5.get("buyers"), "buys_5m": t5.get("buys"),
                          "sells_5m": t5.get("sells"),
                          "volume_5m": num((a.get("volume_usd") or {}).get("m5"))}
            append(SEEN, launcher)
            # the feed row already carries a price and the trade counts, so the launch's first observation
            # costs nothing extra: it is the price a rule would have paid at detection, not a minute later
            if launcher["price"]:
                append(OBS, {"at": now.isoformat(timespec="seconds"), "mint": mint, "pool": a["address"],
                             "age_min": age, "price": launcher["price"], "fdv": launcher["fdv"],
                             "liquidity": launcher["liquidity"], "dex": "pump-fun", "pools": 1,
                             "buyers_5m": launcher["buyers_5m"], "buys_5m": launcher["buys_5m"],
                             "sells_5m": launcher["sells_5m"], "volume_5m": launcher["volume_5m"],
                             "vanished": False, "src": "feed"})
            known.add((mint, a["address"]))
            added += 1
        if added == 0 and page >= 2:
            break                     # feed has not moved past what we already have
        time.sleep(RATE_SLEEP)
    if added:
        ages = [r["age_min_at_seen"] for r in load(SEEN)[-added:] if r.get("age_min_at_seen") is not None]
        print(f"scan: {added} new launches logged, median age at detection "
              f"{sorted(ages)[len(ages) // 2]:.1f}m" if ages else f"scan: {added} new launches logged")
    else:
        print("scan: nothing new")
    return added


def pool_snapshot(mint, pool):
    """Price and trade counts for one token, best pool first. None means the token has no pool left."""
    d = get(f"{API}/networks/solana/tokens/{mint}/pools?page=1")
    if d is FAILED:
        return FAILED
    if not d or not d.get("data"):
        return None
    best = None
    for p in d["data"]:
        a = p["attributes"]
        t5 = (a.get("transactions") or {}).get("m5") or {}
        cand = {"pool": a["address"], "price": num(a.get("base_token_price_usd")),
                "fdv": num(a.get("fdv_usd")), "liquidity": num(a.get("reserve_in_usd")),
                "dex": p["relationships"]["dex"]["data"]["id"], "pools": len(d["data"]),
                "buyers_5m": t5.get("buyers"), "buys_5m": t5.get("buys"), "sells_5m": t5.get("sells"),
                "volume_5m": num((a.get("volume_usd") or {}).get("m5"))}
        if best is None or (cand["liquidity"] or 0) > (best["liquidity"] or 0):
            best = cand
    return best


def holder_snapshot(mint, to_pool=None, detection=None):
    """Who owns the token at the moment we first see it off the curve.

    The retrospective cohort study (`grad.py`) ended on a negative: price and volume at the entrance do not
    predict whether a graduated pool keeps its reserve or drains to nothing, and the drain is the whole loss.
    Holder structure is the one thing left that is measurable at the decision, so it is captured here, once per
    migration, as close to the graduation as the follower gets. One request, never fatal: a migration record
    matters more than its annotation.
    """
    try:
        if any(h.get("mint") == mint for h in load(HOLDERS)):
            return None
    except Exception:
        return None
    d = get(f"{API}/networks/solana/tokens/{mint}/info")
    if d is FAILED or not d:
        return None
    a = ((d.get("data") or {}).get("attributes") or {})
    h = a.get("holders") or {}
    dist = h.get("distribution_percentage") or {}
    row = {"mint": mint, "at": now_utc().isoformat(timespec="seconds"), "to_pool": to_pool,
           "detection": detection, "count": h.get("count"), "top10": num(dist.get("top_10")),
           "p11_20": num(dist.get("11_20")), "p21_40": num(dist.get("21_40")), "rest": num(dist.get("rest")),
           "mint_authority": a.get("mint_authority"), "freeze_authority": a.get("freeze_authority"),
           "honeypot": a.get("is_honeypot"), "gt_score": num(a.get("gt_score")),
           "liquidity": None}
    append(HOLDERS, row)
    return row


def followed(s):
    """Is this launch in the observed sample? Chosen by a hash of the mint, so the sample is random with
    respect to outcomes and the other two thirds still count in the denominator."""
    return int(hashlib.sha256(s["mint"].encode()).hexdigest(), 16) % SAMPLE_ONE_IN == 0


def observed_ages(mint, pool):
    return [o["age_min"] for o in load(OBS) if o["mint"] == mint and o["pool"] == pool]


def due(limits=None):
    """Launches whose next scheduled observation has come around, oldest first.

    The next observation is the first age on the schedule that we have not recorded yet and that is at
    least two minutes behind the token's actual age, so a scan that just logged a token at one minute old
    does not immediately re-price it.
    """
    now = now_utc()
    out = []
    obs = load(OBS)
    seen_ages = {}
    for o in obs:
        seen_ages.setdefault((o["mint"], o["pool"]), []).append(o["age_min"])
    first_obs, last_obs, n_obs = {}, {}, {}
    for o in obs:
        k = (o["mint"], o["pool"])
        n_obs[k] = n_obs.get(k, 0) + 1
        if k not in first_obs or (o.get("age_min") or 0) < (first_obs[k].get("age_min") or 0):
            first_obs[k] = o
        if k not in last_obs or (o.get("age_min") or 0) > (last_obs[k].get("age_min") or 0):
            last_obs[k] = o
    for s in load(SEEN):
        if not followed(s):
            continue
        key = (s["mint"], s["pool"])
        done = seen_ages.get(key, [])
        # Pruning: a launch whose first sighting would not have been bought can never become a trade, so the
        # only reason to keep pricing it is to measure how long it lived. Past an hour that stops being
        # informative and the schedule points are better spent on tokens a rule would actually hold.
        buyable = key not in first_obs or gate(ENTRY_GATE, first_obs[key])
        try:
            born = datetime.fromisoformat(s["first_seen"]) - timedelta(minutes=s.get("age_min_at_seen") or 0)
        except Exception:
            continue
        age_now = (now - born).total_seconds() / 60
        # the most recent schedule point that is due and unrecorded: if a token was only picked up an hour
        # late, asking for its one-minute observation now would be a lie about the timing
        horizon = DENSE_SCHEDULE if buyable else tuple(a for a in SCHEDULE_MIN if a <= PRUNE_AFTER_MIN)
        cands = [a for a in horizon if a not in done and a <= age_now]
        if not cands:
            continue
        nxt = max(cands)
        out.append((age_now - nxt, s, nxt))
    # youngest schedule points first: an early observation is worth more than a stale one, and a token that
    # has already lived past half its schedule will never give us a fair early reading anyway
    # Not all pending observations are worth the same. In order: a token with too few prices to be scored at
    # all, then a token sitting in the band where a trade could actually exist, then everything else. Without
    # this, the queue is served youngest-first and the interesting tokens are the ones that wait.
    def tier(k):
        if n_obs.get(k, 0) < 3:
            return 0
        lo = last_obs.get(k) or {}
        in_band = FORMING_MIN_FDV <= (lo.get("fdv") or 0) <= FORMING_MAX_FDV and (lo.get("buyers_5m") or 0) >= 5
        return 1 if in_band else 2
    out.sort(key=lambda t: (tier((t[1]["mint"], t[1]["pool"])), t[2], t[1]["first_seen"]))
    return out[:limits] if limits else out


MULTI_MAX = 25                 # GeckoTerminal serves up to thirty addresses in one pools/multi request
MULTI_PER_RUN = 3              # three requests, seventy-five observations, and the rest next minute
FALLBACK_PER_RUN = 4           # individual lookups, for pools the multi route did not answer for


def birth_of(s):
    """When the token was actually created, as far as the ledger can tell: the feed's own creation time when
    it gave us one, otherwise the first sighting minus the age it was at then."""
    if s.get("created"):
        try:
            return datetime.fromisoformat(s["created"].replace("Z", "+00:00"))
        except Exception:
            pass
    return datetime.fromisoformat(s["first_seen"]) - timedelta(minutes=s.get("age_min_at_seen") or 0)


def multi_snapshot(pools):
    """Price and trade counts for up to thirty pools in one request.

    This is the difference between a working experiment and a stalled one. Asking for each token by name
    costs one request per observation, and on this host roughly two requests in three come back as 429, so
    `observe` used to spend its whole deadline buying a single price and most launches ended up with exactly
    one observation in their entire life. The batched route buys twenty-five at once."""
    if not pools:
        return {}
    d = get(f"{API}/networks/solana/pools/multi/{','.join(pools)}")
    # FAILED has to mean failed. This returned None here while every caller tested `is FAILED`, so a rate
    # limited batch looked exactly like "no data for these pools" and the post-migration pass recorded nothing
    # for hours without saying so.
    if d is FAILED or not d:
        return FAILED
    out = {}
    for p in d.get("data") or []:
        try:
            a = p["attributes"]
            address = a.get("address") or p["id"].split("_", 1)[1]
            t5 = (a.get("transactions") or {}).get("m5") or {}
            out[address] = {"price": num(a.get("base_token_price_usd")), "fdv": num(a.get("fdv_usd")),
                            "liquidity": num(a.get("reserve_in_usd")), "dex": "pump-fun", "pools": 1,
                            "buyers_5m": t5.get("buyers"), "buys_5m": t5.get("buys"),
                            "sells_5m": t5.get("sells"),
                            "volume_5m": num((a.get("volume_usd") or {}).get("m5"))}
        except (KeyError, TypeError):
            continue
    return out


def _rate_stamps():
    stamps = []
    for r in load(SEEN):
        try:
            stamps.append(datetime.fromisoformat(r.get("first_seen") or ""))
        except Exception:
            continue
    stamps.sort()
    return stamps


def launch_rate(stamps, when, minutes=10):
    """Launches in the feed in the trailing window, at a given moment. Zero when the clock is unreadable."""
    try:
        t = datetime.fromisoformat(when)
    except Exception:
        return None
    return sum(1 for ts in stamps if 0 <= (t - ts).total_seconds() <= minutes * 60)


def observe(limit=FALLBACK_PER_RUN):
    """Take every observation that is due, batched first, by name only where the batch did not answer."""
    pending = due()
    started = time.time()
    stamps = _rate_stamps()
    n = from_batch = vanished = failed = fallback = 0
    by_pool, taken = {}, set()
    for _, s, _ in pending:
        by_pool.setdefault(s["pool"], s)

    def record(s, snap, src):
        try:
            age = round((now_utc() - birth_of(s)).total_seconds() / 60, 1)
        except Exception:
            age = None
        if snap is None or not snap.get("price"):
            return False
        append(OBS, {"at": now_utc().isoformat(timespec="seconds"), "mint": s["mint"], "pool": s["pool"],
                     "age_min": age, "price": snap["price"], "fdv": snap["fdv"],
                     "liquidity": snap["liquidity"], "dex": snap.get("dex"), "pools": snap.get("pools"),
                     "buyers_5m": snap.get("buyers_5m"), "buys_5m": snap.get("buys_5m"),
                     "sells_5m": snap.get("sells_5m"), "volume_5m": snap.get("volume_5m"),
                     "vanished": False, "src": src,
                     "launches_10m": launch_rate(stamps, now_utc().isoformat())})
        return True

    # cheapest first: the batch, in chunks, while the deadline holds
    pools = list(by_pool)
    for i in range(0, len(pools), MULTI_MAX):
        if from_batch >= MULTI_PER_RUN * MULTI_MAX:
            break
        if time.time() - started > OBSERVE_DEADLINE_S:
            print("observe: deadline reached during the batched pass")
            break
        chunk = pools[i:i + MULTI_MAX]
        got = multi_snapshot(chunk)
        if got is None or got is FAILED:      # FAILED now means refused, not "these pools have no data"
            failed += 1
            if failed >= MAX_FAILURES_PER_RUN:
                print("observe: feed is refusing requests, stopping this run without recording anything")
                break
            continue
        for address, snap in got.items():
            if address in by_pool and record(by_pool[address], snap, "multi"):
                n += 1
                from_batch += 1
                taken.add(address)
        time.sleep(RATE_SLEEP)
    # anything the batch did not answer for is either too old for that route or genuinely gone, and only a
    # look-up by name can tell the difference, so it gets the per-run fallback budget
    for address in pools:
        if address in taken:
            continue
        if fallback >= limit:
            break
        if time.time() - started > OBSERVE_DEADLINE_S:
            print("observe: deadline reached, stopping this run early")
            break
        s = by_pool[address]
        fallback += 1
        snap = pool_snapshot(s["mint"], s["pool"])
        if snap is FAILED:
            failed += 1
            continue
        if snap is None:
            # a pool that is gone stays gone: ask again before writing a total loss, because the one thing
            # this experiment cannot afford is a death certificate issued by a rate limiter
            time.sleep(RATE_SLEEP)
            snap = pool_snapshot(s["mint"], s["pool"])
            if snap is FAILED:
                failed += 1
                continue
            if snap is None:
                vanished += 1
                try:
                    age = round((now_utc() - birth_of(s)).total_seconds() / 60, 1)
                except Exception:
                    age = None
                append(OBS, {"at": now_utc().isoformat(timespec="seconds"), "mint": s["mint"],
                             "pool": s["pool"], "age_min": age, "price": 0.0, "fdv": None,
                             "liquidity": 0.0, "dex": None, "vanished": True, "src": "lookup"})
                n += 1
                continue
        if record(s, snap, "lookup"):
            n += 1
        time.sleep(RATE_SLEEP)
    print(f"observe: {n} observations taken ({from_batch} batched, {fallback} looked up by name), "
          f"{vanished} found no pool, {failed} requests failed, {len(pending)} were due")
    return n


def gate(v, o):
    """Does this observation meet the variant's entry gate? Every row is evaluated on its own merits."""
    if o.get("vanished") or not o.get("price"):
        return False
    if o.get("age_min") is None or o["age_min"] < v["entry_min_age"]:
        return False
    if o.get("fdv") is None or not (v["fdv_min"] <= o["fdv"] <= v["fdv_max"]):
        return False
    if (o.get("buyers_5m") or 0) < v["buyers_5m_min"]:
        return False
    buys, sells = o.get("buys_5m"), o.get("sells_5m")
    if buys is None or sells is None:
        return False
    if sells > 0 and buys / sells < v["ratio_min"]:
        return False
    if (o.get("volume_5m") or 0) < v["volume_5m_min"]:
        return False
    if v.get("liq_over_fdv_min") is not None:
        f = features_at_entry(o)
        if f["liq_over_fdv"] is None or f["liq_over_fdv"] < v["liq_over_fdv_min"]:
            return False
    if v.get("launches_10m_max") is not None:
        if o.get("launches_10m") is None or o["launches_10m"] > v["launches_10m_max"]:
            return False
    if v.get("trades_per_buyer_max") is not None:
        f = features_at_entry(o)
        if f["trades_per_buyer"] is None or f["trades_per_buyer"] > v["trades_per_buyer_max"]:
            return False
    if v.get("vol_per_trade_max") is not None:
        f = features_at_entry(o)
        if f["vol_per_trade"] is None or f["vol_per_trade"] > v["vol_per_trade_max"]:
            return False
    return True


def replay(v, series, since=None):
    """With `since`, only entries at or after that timestamp count, which is how a variant added after the
    data was seen gets scored honestly: it can only be judged on what happened next."""
    """One trade per token per variant: enter at the first observation that passes, leave on the variant's own
    terms. A take profit fills at its level rather than at whatever the next poll happened to show, because a
    poll four minutes late would otherwise book a price nobody would have got; a stop fills at the observed
    price, because that is what a falling market does."""
    for o in series:
        if o.get("vanished") or not gate(v, o):
            continue          # a token that was already dead before the entry gate fired is not a trade
        if since and (o.get("at") or "") < since:
            continue
        entry_px, entry_age = o["price"], o["age_min"]
        # a target can be stated in market cap as well as in percent: on a launch feed the supply is fixed, so
        # "sell when FDV reaches fifteen thousand" is a price target that differs per entry
        tp = v.get("tp")
        if v.get("tp_fdv") and o.get("fdv"):
            tp = v["tp_fdv"] / o["fdv"] - 1
        best = 0.0
        for later in series:
            if later["age_min"] <= entry_age:
                continue
            if later.get("vanished"):
                return {"outcome": "vanished", "net": -1.0, "held_min": later["age_min"] - entry_age,
                        "mfe": best, "at": o.get("at"), "entry_age": entry_age}
            px = later.get("price")
            if not px:
                continue
            move = px / entry_px - 1
            best = max(best, move)
            held = later["age_min"] - entry_age
            if tp is not None and move >= tp:
                return {"outcome": "take_profit", "net": tp - 2 * COST_PER_SIDE,
                        "held_min": held, "mfe": best, "at": o.get("at"), "entry_age": entry_age}
            if move <= v["stop"]:
                return {"outcome": "stop", "net": move - 2 * COST_PER_SIDE, "held_min": held,
                        "mfe": best, "at": o.get("at"), "entry_age": entry_age}
            if held >= v["max_hold_min"]:
                return {"outcome": "time", "net": move - 2 * COST_PER_SIDE, "held_min": held,
                        "mfe": best, "at": o.get("at"), "entry_age": entry_age}
        # ran out of observations while still inside the holding window: mark to the last price, but only if
        # something was observed after the entry at all
        later = [x for x in series if x["age_min"] > entry_age and (x.get("price") or x.get("vanished"))]
        if not later:
            return None
        last = later[-1]
        px = 0.0 if last.get("vanished") else (last.get("price") or entry_px)
        return {"outcome": "open" if not last.get("vanished") else "vanished",
                "net": px / entry_px - 1 - 2 * COST_PER_SIDE,
                "held_min": last["age_min"] - entry_age, "mfe": best,
                "at": o.get("at"), "entry_age": entry_age}
    return None


def summarise(rows):
    if not rows:
        return {"n": 0}
    v = [r["net"] for r in rows]
    return {"n": len(rows),
            "mean_net": round(sum(v) / len(v), 4),
            "median_net": round(sorted(v)[len(v) // 2], 4),
            "win_pct": round(100 * sum(1 for x in v if x > 0) / len(v), 1),
            "best": round(max(v), 3), "worst": round(min(v), 3),
            "take_profit_pct": round(100 * sum(1 for r in rows if r["outcome"] == "take_profit") / len(rows), 1),
            "stop_pct": round(100 * sum(1 for r in rows if r["outcome"] == "stop") / len(rows), 1),
            "vanished_pct": round(100 * sum(1 for r in rows if r["outcome"] == "vanished") / len(rows), 1),
            "median_held_min": round(sorted(r["held_min"] for r in rows)[len(rows) // 2], 1),
            "median_mfe": round(sorted(r.get("mfe", 0) for r in rows)[len(rows) // 2], 3)}


def report():
    seen = load(SEEN)
    series = {}
    for o in load(OBS):
        series.setdefault((o["mint"], o["pool"]), []).append(o)
    for v in series.values():
        v.sort(key=lambda x: x["age_min"] if x["age_min"] is not None else 0)

    det = sorted(r["age_min_at_seen"] for r in seen if r.get("age_min_at_seen") is not None)
    out = {"generated": now_utc().isoformat(timespec="seconds"), "cost_per_side": COST_PER_SIDE,
           "median_age_at_detection_min": det[len(det) // 2] if det else None,
           "schedule_min": SCHEDULE_MIN, "launches_logged": len(seen),
           "tokens_observed": len(series),
           "observations": sum(len(v) for v in series.values()),
           "variant_added": VARIANT_ADDED, "variants": {}, "baseline": {}}

    trades = {}
    for name, v in VARIANTS.items():
        rows = [t for key, s in series.items() for t in [replay(v, s)] if t]
        trades[name] = rows
        entry = {**summarise(rows), "rule": v}
        if v.get("forward_only_since"):
            fwd = [t for key, s in series.items()
                   for t in [replay(v, s, since=v["forward_only_since"])] if t]
            entry["forward_only"] = summarise(fwd)
            entry["note"] = ("added after the data was seen, so the all-sample number is exploratory and only "
                             "the forward_only cohort counts as a test")
        out["variants"][name] = entry

    # The control that decides whether the filters do anything: the same exits, entered on the first
    # observation after the variant's own entry age, ignoring every other criterion.
    for name, v in VARIANTS.items():
        control = []
        for key, s in series.items():
            rows = [o for o in s if (o.get("age_min") or 0) >= v["entry_min_age"]]
            if rows:
                t = replay({"tp": v["tp"], "tp_fdv": v.get("tp_fdv"), "stop": v["stop"],
                            "max_hold_min": v["max_hold_min"],
                            "entry_min_age": 0, "fdv_min": -1, "fdv_max": 1e18, "buyers_5m_min": 0,
                            "ratio_min": 0, "volume_5m_min": 0}, rows)
                if t:
                    control.append(t)
        out["baseline"][name] = {**summarise(control), "note": "same exits, every token, no entry gate"}

    # Where the good ones actually went: the maximum favourable excursion of every token that traded at all
    # inside the tightest holding window. Reported as a diagnostic, never used to pick a target after the fact.
    mfe = [r.get("mfe", 0) for rows in trades.values() for r in rows]
    if mfe:
        mfe.sort()
        out["mfe_quartiles"] = {"p25": round(mfe[len(mfe) // 4], 3), "p50": round(mfe[len(mfe) // 2], 3),
                                "p75": round(mfe[3 * len(mfe) // 4], 3), "p95": round(mfe[int(0.95 * len(mfe))], 3)}
    # Coverage: how much of the observation schedule we actually managed to take. Without this the report
    # could look like a rule's result when it is really a statement about which polls happened.
    followed_n = [s for s in seen if followed(s)]
    depth = sorted(len(series.get((s["mint"], s["pool"]), [])) for s in followed_n)
    out["coverage"] = {
        "followed": len(followed_n),
        "median_observations_per_token": depth[len(depth) // 2] if depth else 0,
        "share_with_4_or_more_pct": round(100 * sum(1 for d in depth if d >= 4) / len(depth), 1) if depth else 0.0,
        "note": "a result read off one observation per token is a snapshot, not a trade"}
    json.dump(out, open(REPORT, "w"), indent=1)
    print(f"report: {out['launches_logged']} launches, {out['tokens_observed']} observed, "
          f"{out['observations']} observations")
    for name in VARIANTS:
        r, b = out["variants"][name], out["baseline"][name]
        if not r.get("n"):
            print(f"  {name:<12} no trades yet | control n {b.get('n')} mean {b.get('mean_net')}")
            continue
        print(f"  {name:<12} n {r['n']:>4} mean {r['mean_net']} tp% {r['take_profit_pct']} "
              f"stop% {r['stop_pct']} gone% {r['vanished_pct']} held {r['median_held_min']}m "
              f"| control n {b.get('n')} mean {b.get('mean_net')}")
    print(f"  MFE quartiles: {out.get('mfe_quartiles')}")
    print(f"wrote {REPORT}")
    return out


def watch(seconds=50, every=15):
    """Poll the first feed page inside one cron slot, so detection latency is the feed's indexing delay
    rather than our polling interval. Four requests a minute, which the free tier does not notice."""
    started = time.time()
    added = 0
    while time.time() - started < seconds:
        added += scan(pages=1)
        time.sleep(max(0, every - (time.time() - started) % every))
    print(f"watch: {added} launches logged across {int(time.time() - started)}s of polling")
    return 0


def features_at_entry(o):
    """Everything the feed knows at the moment of detection, plus the ratios that describe how a launch is
    being traded rather than how big it is. Rugs are usually not a price pattern, they are a liquidity and
    holder-crowding pattern, and these are the only proxies for that in this data."""
    trades = (o.get("buys_5m") or 0) + (o.get("sells_5m") or 0)
    buyers = o.get("buyers_5m") or 0
    fdv, liq, vol = o.get("fdv"), o.get("liquidity"), o.get("volume_5m")
    return {
        "fdv": fdv,
        "liq": liq,
        "liq_over_fdv": (liq / fdv) if (liq and fdv) else None,
        "buyers": buyers,
        "trades_per_buyer": (trades / buyers) if buyers else None,
        "vol_per_trade": (vol / trades) if trades else None,
        "turnover": (vol / liq) if (vol and liq) else None,
        "sell_share": ((o.get("sells_5m") or 0) / trades) if trades else None,
        "age": o.get("age_min"),
    }


# The lottery sleeve. One ticket per followed launch, and the sizing is the whole argument: at three
# hundredths of a percent of notional a ticket, forty losers in a row costs about a third of a percent,
# which is what "the tail never comes" looks like. Both thresholds below were written into this file before
# the sleeve bought its first ticket.
SLEEVE = {"hold_min": 15, "stop": -0.30, "tp": None, "cost_per_side": 0.03,
          "stake_pct": 0.03, "kill_drawdown_pct": 0.5, "review_tickets": 200,
          "added": "2026-12-18T16:12:00+00:00"}

# Features the screen is allowed to look at: everything the feed knows at detection, expressed as ratios
# where a ratio describes trading behaviour rather than size. Nothing here is fitted; the screen only asks
# whether a feature separates outcomes in both halves of the sample.
FEATURES = ("fdv", "liq", "liq_over_fdv", "buyers", "trades_per_buyer", "vol_per_trade",
            "turnover", "sell_share", "heat_15m", "heat_60m", "launches_10m")

GIGA_AT = 2.00                  # "giga": best favourable move from the entry price reaching +200%
STABLE_MARGIN = 0.10            # a feature has to sit this far from 0.5 in both halves, on the same side
MIN_CLASS = 3                   # an AUC is not computed with fewer than three of either outcome
DIED_BY_MIN = 30                # died = pool gone inside half an hour; ran = best move reached +50%
RAN_AT = 0.50
COLLAPSED_AT = 0.25             # a pool still listed but three quarters down, reported alongside deaths
MIN_OBS = 2                     # a single snapshot is a price, not a history
# The cohort the screen and the sleeve are scored on: a launch whose first sighting would actually have been
# bought. Without this the screen describes every launch in the feed, including the ones no rule would touch,
# and the sleeve is a different set of trades from the variant table it is supposed to corroborate.
FORMING_MIN_FDV = 5_000        # the band where a launch has already shown a first move, below graduating
FORMING_MAX_FDV = 15_000
PRUNE_AFTER_MIN = 60           # how far a launch that no rule would buy is still followed
ENTRY_GATE = {"entry_min_age": 0, "fdv_min": 300, "fdv_max": 20_000, "buyers_5m_min": 1,
              "ratio_min": 1.0, "volume_5m_min": 20}

# Every scheduled step carries its own budget, so a slow night ends in a stated partial answer instead of a
# kill. NOTES §1 and §2: `tune` once ran for 47 minutes holding /tmp/pump-observe.lock, and the first fix was
# an external timeout in cron, which stops the damage but throws the work away mid-run — the log then says
# nothing at all, which is indistinguishable from a step that never started. The budgets below sit inside
# the cron timeouts (observe 300, report 180, tune 240, themes 120, sleeve 180) with room to write the file.
# The environment overrides exist so the partial path can be exercised on purpose (a two-second budget) rather
# than discovered on a night when it matters.
TUNE_BUDGET_S = int(os.environ.get("QW_TUNE_BUDGET_S") or 200)
SLEEVE_BUDGET_S = int(os.environ.get("QW_SLEEVE_BUDGET_S") or 150)


class Budget:
    """A step's own clock: `left()` seconds remaining, `stop()` when there are none, `say()` to the log."""

    def __init__(self, seconds, what):
        self.what = what
        self.budget = float(seconds)
        self.t0 = time.monotonic()

    def spent(self):
        return time.monotonic() - self.t0

    def left(self):
        return self.budget - self.spent()

    def stop(self):
        # a couple of seconds of headroom, so the partial file is written before cron's knife
        return self.left() <= 2.0

    def say(self, msg):
        print(f"{self.what}: {msg} ({self.spent():.0f}s)", flush=True)

THEMES = {
    "animal": r"\b(cat|kitty|dog|doge|shib|inu|frog|pepe|monkey|ape|bear|bull|pig|duck|goat|fish|bird|"
              r"hamster|rat|sloth|panda|koala|wolf|fox|horse|cow|sheep|snail|worm|bee|ant|moose|seal|"
              r"shark|whale|crab|octopus|dino|tiger|lion|penguin|turkey|chicken)\b",
    "politics_news": r"\b(trump|biden|harris|obama|putin|zelensky|musk|elon|news|war|peace|election|vote|"
                     r"senate|congress|judge|court|israel|iran|ukraine|russia|china|nato|fed|powell|crash|"
                     r"halving|tariff|pardon|military|nuclear|protest|mayor|president)\b",
    "ai_tech": r"\b(ai|gpt|openai|llm|agent|robot|robotaxi|tesla|spacex|nasa|chip|gpu|quantum|neural|"
               r"model|deepseek|claude|gemini|bot|cyber|tech|code|dev|app|data|cloud|sora|grok)\b",
    "finance_money": r"\b(cash|money|bank|gold|silver|dollar|euro|btc|bitcoin|eth|sol|satoshi|vault|fund|"
                     r"stock|bond|yield|tax|rich|million|billion|profit|crypto|coin|token|pay|bankrupt)\b",
    "meme_food": r"\b(pizza|taco|burger|coffee|beer|wine|milk|cheese|bread|cake|candy|sugar|salt|banana|"
                 r"apple|orange|melon|noodle|ramen|sushi|donut|cream|hotdog|corn|potato|bean|chili|snack)\b",
    "absurd": r"(asdf|qwerty|test|untitled|noname|nothing|whatever|garbage|trash|butt|fart|poop|pee|420|"
              r"69|bruh|lol|lmao|meme|rndm|random|zzz|xxx|sus|based|sigma)",
}
FLAGS = {"has_dollar": lambda t: "$" in (t or ""),
         "all_caps": lambda t: bool(t) and t.upper() == t and any(c.isalpha() for c in t),
         "short_name": lambda t: len(t or "") <= 4,
         "long_name": lambda t: len(t or "") >= 10}


def auc(values, labels):
    """Rank-based AUC: the chance a positive scores above a negative. No scipy on this host, and this is
    a dozen lines of arithmetic, so the definition is visible instead of trusted.

    Computed from ranks rather than by comparing every positive with every negative: the pairs version was
    O(pos x neg) in plain Python, and `tune` asks for it once per feature per outcome per half-sample. On
    28 Dec 2026 that was 47 minutes of one core and growing with the sample; the rank form is O(n log n)
    and returns the same number (ties take the average rank, which is what the 0.5 in the pair version
    counted)."""
    pos = [v for v, l in zip(values, labels) if l]
    neg = [v for v, l in zip(values, labels) if not l]
    if len(pos) < MIN_CLASS or len(neg) < MIN_CLASS:
        return None
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    rank_pos = sum(r for r, l in zip(ranks, labels) if l)
    n_p, n_n = len(pos), len(neg)
    wins = rank_pos - n_p * (n_p + 1) / 2.0
    return round(wins / (n_p * n_n), 3)


def words_in(name):
    t = (name or "").split("/")[0]
    return {w for w in "".join(c.lower() if c.isalnum() else " " for c in t).split() if len(w) >= 3}


_SEEN_INDEX = {}


def _seen_index():
    """Launch timestamps once per process: (sorted times, words per stamp, word -> ascending stamp ids).

    `_heat` and `_launch_rate` each used to reload all 195k launches from disk and then walk every one of
    them for every entry, which is the same quadratics that made `tune` take 47 minutes (NOTES, 28 Dec).
    Counted with bisect over sorted times instead, both are exact - the checksum against the old loops on
    real data was identical - and the whole screen now runs in seconds."""
    if "v" in _SEEN_INDEX:
        return _SEEN_INDEX["v"]
    stamps = []
    for r in load(SEEN):
        try:
            stamps.append((datetime.fromisoformat(r.get("first_seen") or ""), words_in(r.get("name"))))
        except Exception:
            continue
    stamps.sort()
    times = [t for t, _ in stamps]
    words_of = [w for _, w in stamps]
    index = {}
    for i, w in enumerate(words_of):
        for word in w:
            index.setdefault(word, []).append(i)
    _SEEN_INDEX["v"] = (times, words_of, index)
    return _SEEN_INDEX["v"]


def _window(t, minutes):
    """The half-open trailing window the old loops counted: (t - minutes, t]."""
    return t - timedelta(minutes=minutes), t


def _heat(entries, minutes):
    """Word crowding: how many other launches in the trailing window picked a word this one is using. It is
    the free stand-in for engagement on the origin post, which this host cannot read."""
    times, _words_of, index = _seen_index()
    lo_t, hi_t = None, None
    for e in entries:
        try:
            t = datetime.fromisoformat(e.get("at") or "")
        except Exception:
            e[f"heat_{minutes}m"] = None
            continue
        mine = words_in(e.get("name"))
        if not mine:
            e[f"heat_{minutes}m"] = 0
            continue
        lo_t = bisect.bisect_left(times, t - timedelta(minutes=minutes))
        hi_t = bisect.bisect_right(times, t)
        hits = set()
        for word in mine:
            lst = index.get(word)
            if not lst:
                continue
            hits.update(lst[bisect.bisect_left(lst, lo_t):bisect.bisect_left(lst, hi_t)])
        e[f"heat_{minutes}m"] = len(hits)


def _launch_rate(entries, minutes=10):
    """How many other launches hit the feed in the ten minutes before this one. Attention on a launch feed is
    finite and shared: a coin born into a flood of two hundred others is competing for buyers with all of them,
    while one born in a quiet minute has the feed to itself. Testable from timestamps we already have."""
    times, _words_of, _index = _seen_index()
    for e in entries:
        try:
            t = datetime.fromisoformat(e.get("at") or "")
        except Exception:
            e["launches_10m"] = None
            continue
        lo = bisect.bisect_left(times, t - timedelta(minutes=minutes))
        hi = bisect.bisect_right(times, t)
        e["launches_10m"] = hi - lo


def _entries():
    """One row per followed launch, carrying what was known at first sighting and what happened after.

    `died` is a pool that vanished inside half an hour, which is the cheapest honest definition of a rug;
    `ran` is the best favourable move from the entry price reaching +50%, measured on observations only."""
    seen = load(SEEN)
    names = {r.get("mint"): r.get("name") for r in seen}
    series = {}
    for o in load(OBS):
        series.setdefault((o.get("mint"), o.get("pool")), []).append(o)
    for v in series.values():
        v.sort(key=lambda x: x.get("age_min") if x.get("age_min") is not None else 0)
    out = []
    for s in seen:
        if not followed(s):
            continue
        ser = series.get((s.get("mint"), s.get("pool"))) or []
        if len(ser) < MIN_OBS:
            continue
        priced = [o for o in ser if not o.get("vanished") and o.get("price")]
        if not ser or not priced:
            continue
        first = ser[0]
        if first.get("vanished") or not first.get("price"):
            continue
        if not gate(ENTRY_GATE, first):
            continue                      # not a launch this desk would have bought, so not an entry
        f = features_at_entry(first)
        # A death has to be visible in the ledger, and this ledger only ever sees one if a scheduled
        # observation was due after the pool was gone. So two signals count: the pool vanished, or the last
        # price observed had collapsed to a quarter of the entry price and stayed there. Both are reported
        # separately so neither is hidden inside a single percentage.
        gone = any(o.get("vanished") and (o.get("age_min") or 0) <= DIED_BY_MIN for o in ser)
        collapsed = priced[-1]["price"] <= COLLAPSED_AT * first["price"] and len(priced) >= 2
        # died means the launch was never priced alive past DIED_BY_MIN: either its pool vanished, or it
        # simply stopped appearing in the index, which on a launch feed is the same event seen from further
        # away. The caveat is real and belongs next to the number: an observation we never took also looks
        # like silence, so this is an upper bound on deaths until coverage improves.
        young = max((o.get("age_min") or 0) for o in priced) <= DIED_BY_MIN
        try:
            max_age = round((now_utc() - birth_of(s)).total_seconds() / 60, 1)
        except Exception:
            max_age = None
        matured = max_age is None or max_age >= DIED_BY_MIN + 5
        died = (gone or young) if matured else None
        px, best = first["price"], 0.0
        for o in priced:
            best = max(best, o["price"] / px - 1)
        peaks = [o.get("fdv") for o in priced if o.get("fdv")]
        f.update({"peak_fdv": max(peaks) if peaks else None,
                  "entry_fdv": first.get("fdv")})
        f.update({"mint": s.get("mint"), "pool": s.get("pool"), "name": names.get(s.get("mint")),
                  "at": first.get("at") or s.get("first_seen"), "first_seen": s.get("first_seen"),
                  "died": died, "gone": gone, "young": young, "matured": matured, "collapsed": collapsed, "ran": best >= RAN_AT,
                  "mfe": best, "observations": len(ser), "series": ser})
        out.append(f)
    _heat(out, 15)
    _heat(out, 60)
    _launch_rate(out, 10)
    out.sort(key=lambda r: r.get("first_seen") or "")
    return out


def _pct(rows, key):
    """Percentage of the rows where the outcome is known. An entry younger than the death window has not
    had the chance to die yet, and scoring it as a survivor or as a death would both be an artefact of when
    the row was written."""
    known = [r for r in rows if r.get(key) is not None]
    return round(100 * sum(1 for r in known if r[key]) / len(known), 1) if known else None


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    return xs[len(xs) // 2] if xs else None


def _feature_row(name, entries):
    """One feature's split, scored separately for the two outcomes and only where the outcome is known."""
    pairs = [(r[name], r) for r in entries if r.get(name) is not None]
    if len(pairs) < 10:
        return None
    cut = _median([v for v, _ in pairs])
    row = {"cut": round(cut, 4) if isinstance(cut, float) else cut, "n": len(pairs)}
    halves = len(entries) // 2
    for out in ("died", "ran"):
        known = [(v, r) for v, r in pairs if r.get(out) is not None]
        if len(known) < 10:
            row[f"auc_{out}"] = None
            continue
        low = [r for v, r in known if v < cut]
        high = [r for v, r in known if v >= cut]
        row[f"auc_{out}"] = auc([v for v, _ in known], [r[out] for _, r in known])
        row[f"{out}_low"], row[f"{out}_high"] = _pct(low, out), _pct(high, out)
        # The point of the split: a feature that only works in one half of the sample is a description of
        # that half. Both halves must point the same way, and both must clear the margin.
        # the halves are struck over rows where the outcome could be known at all: sorting by time alone would
        # put every unmatured entry in the second half and the death column could never be confirmed
        basis = entries if out == "ran" else [e for e in entries if e.get("matured")]
        n_half = len(basis) // 2
        halves_auc = []
        for half in (basis[:n_half], basis[n_half:]):
            p = [(r[name], r) for r in half if r.get(name) is not None and r.get(out) is not None]
            halves_auc.append(auc([v for v, _ in p], [r[out] for _, r in p]))
        h1, h2 = halves_auc
        a1, a2 = h1, h2
        row[f"auc_{out}_h1"], row[f"auc_{out}_h2"] = a1, a2
        row["stable_" + out] = bool(a1 is not None and a2 is not None and (a1 - 0.5) * (a2 - 0.5) > 0
                                    and abs(a1 - 0.5) >= STABLE_MARGIN and abs(a2 - 0.5) >= STABLE_MARGIN)
    row["stable"] = [o for o in ("died", "ran") if row.get("stable_" + o)]
    return row


def _giga_row(name, entries):
    """The same split as _feature_row, for the rare tail instead of the +50% runners: giga is best move >=
    +200%. Few positives, so the halves test is the only guard against a single token deciding a feature."""
    pairs = [(r.get(name), r) for r in entries if r.get(name) is not None]
    if len(pairs) < 10:
        return None
    base = len(entries) // 2
    n_pos = sum(1 for r in entries if (r.get("mfe") or 0) >= GIGA_AT)
    row = {"n": len(pairs), "giga": n_pos,
           "auc": auc([v for v, _ in pairs], [(r.get("mfe") or 0) >= GIGA_AT for _, r in pairs])}
    h = []
    for half in (entries[:base], entries[base:]):
        p = [(r.get(name), r) for r in half if r.get(name) is not None]
        h.append(auc([v for v, _ in p], [(r.get("mfe") or 0) >= GIGA_AT for _, r in p]))
    row["auc_h1"], row["auc_h2"] = h
    row["stable"] = bool(h[0] is not None and h[1] is not None and (h[0] - 0.5) * (h[1] - 0.5) > 0
                         and abs(h[0] - 0.5) >= STABLE_MARGIN and abs(h[1] - 0.5) >= STABLE_MARGIN)
    return row


def tune():
    """The filter screen, run on a schedule rather than when someone remembers to look, because a screen run
    only when it is convenient is a screen run until it says something convenient."""
    entries = _entries()
    out = {"generated": now_utc().isoformat(timespec="seconds"), "n": len(entries),
           "died_pct": _pct(entries, "died"), "ran_pct": _pct(entries, "ran"),
           "margin": STABLE_MARGIN, "died_by_min": DIED_BY_MIN, "ran_at": RAN_AT,
           "cohort": {"min_observations": MIN_OBS, "collapsed_at": COLLAPSED_AT},
           "vanished_pct": round(100 * sum(1 for r in entries if r["gone"]) / len(entries), 1) if entries else None,
           "collapsed_pct": round(100 * sum(1 for r in entries if r["collapsed"]) / len(entries), 1) if entries else None,
           "features": {}, "candidates": []}
    if not entries:
        print("tune: no entries yet, nothing to screen")
        json.dump(out, open(os.path.join(BASE, "reports", "pump-tune.json"), "w"), indent=1)
        return out
    out["giga_at"] = GIGA_AT
    out["giga"] = {"positive": sum(1 for r in entries if (r.get("mfe") or 0) >= GIGA_AT),
                   "features": {}, "stable": []}
    budget = Budget(TUNE_BUDGET_S, "tune")
    budget.say(f"screening {len(entries)} entries over {len(FEATURES)} features")
    out["budget_s"] = TUNE_BUDGET_S
    out["partial"] = None
    for name in FEATURES:
        if budget.stop():
            out["partial"] = {"features_scored": len(out["features"]), "of": len(FEATURES),
                              "stopped_at": name, "spent_s": round(budget.spent(), 1)}
            budget.say(f"budget spent with {len(out['features'])} of {len(FEATURES)} features scored; "
                       f"writing a partial screen and saying so")
            break
        row = _feature_row(name, entries)
        if row:
            out["features"][name] = row
            for o in row["stable"]:
                out["candidates"].append({"feature": name, "outcome": o,
                                          "auc_all": row["auc_" + o],
                                          "auc_h1": row["auc_" + o + "_h1"],
                                          "auc_h2": row["auc_" + o + "_h2"], "n": row["n"]})
        g = _giga_row(name, entries)
        if g:
            out["giga"]["features"][name] = g
            if g["stable"]:
                out["giga"]["stable"].append(name)
        budget.say(f"{name} scored{' (stable)' if out['features'].get(name, {}).get('stable') else ''}")
    if out["giga"]["stable"]:
        print(f"tune: giga >= {GIGA_AT:+.0%} has stable features {', '.join(out['giga']['stable'])} "
              f"(n {out['giga']['positive']})")
    out["matured"] = sum(1 for r in entries if r["matured"])
    peaks = [r["peak_fdv"] for r in entries if r.get("peak_fdv")]
    if peaks:
        out["reach"] = {
            "n": len(peaks),
            "median_entry_fdv": round(_median([r["entry_fdv"] for r in entries if r.get("entry_fdv")]) or 0, 0),
            "median_peak_fdv": round(_median(peaks), 0),
            "share_10k": round(100 * sum(1 for x in peaks if x >= 10_000) / len(peaks), 1),
            "share_15k": round(100 * sum(1 for x in peaks if x >= 15_000) / len(peaks), 1),
            "share_30k": round(100 * sum(1 for x in peaks if x >= 30_000) / len(peaks), 1),
            "note": "peak FDV is what the observations saw, so a spike between two polls is not in it"}
    out["reach_note"] = "observed peaks only"
    mfe = sorted(r["mfe"] for r in entries)
    out["tail"] = {"n": len(entries),
                   "share_50": round(100 * sum(1 for x in mfe if x >= 0.50) / len(mfe), 1),
                   "share_100": round(100 * sum(1 for x in mfe if x >= 1.00) / len(mfe), 1),
                   "share_200": round(100 * sum(1 for x in mfe if x >= 2.00) / len(mfe), 1),
                   "p90": round(mfe[int(0.90 * (len(mfe) - 1))], 3),
                   "p99": round(mfe[int(0.99 * (len(mfe) - 1))], 3)}
    json.dump(out, open(os.path.join(BASE, "reports", "pump-tune.json"), "w"), indent=1)
    print(f"tune: {len(entries)} entries (>= {MIN_OBS} observations, {out['matured']} past {DIED_BY_MIN}m), "
          f"{out['died_pct']}% died "
          f"({out['vanished_pct']}% pool gone, {out['collapsed_pct']}% collapsed), "
          f"{out['ran_pct']}% ran to +{int(RAN_AT * 100)}%")
    for name, row in out["features"].items():
        flag = ",".join(row["stable"]) or "-"
        print(f"  {name:<16} cut {row['cut']:>10}  auc died {str(row['auc_died']):>5} "
              f"ran {str(row['auc_ran']):>5}  halves {row['auc_died_h1']}/{row['auc_died_h2']}  stable {flag}")
    print(f"  candidates: {[c['feature'] + '/' + c['outcome'] for c in out['candidates']] or 'none'}")
    print(f"  tail: {out['tail']}")
    if out.get("partial"):
        print(f"  PARTIAL: {out['partial']['features_scored']} of {out['partial']['of']} features scored "
              f"in {out['partial']['spent_s']}s of a {TUNE_BUDGET_S}s budget; this screen is not comparable "
              f"with a full one")
    budget.say("done")
    return out


def themes():
    """Does the ticker text separate deaths from runners? It is a proxy for what the coin is riding, and the
    honest caveat is in the file: engagement on the origin post is not readable from this host."""
    entries = _entries()
    out = {"generated": now_utc().isoformat(timespec="seconds"), "n": len(entries),
           "themes": {}, "flags": {},
           "note": "ticker text only; engagement on the origin post is not available from this host"}
    def bucket(name):
        tick = (name or "").split("/")[0].lower()
        for key, pat in THEMES.items():
            if re.search(pat, tick):
                return key
        return "ticker_generic"
    def group(rows):
        return {"n": len(rows), "died_pct": _pct(rows, "died"), "ran_pct": _pct(rows, "ran"),
                "median_mfe": round(_median([r["mfe"] for r in rows]) or 0, 3) if rows else None}
    for key in list(THEMES) + ["ticker_generic"]:
        out["themes"][key] = group([r for r in entries if bucket(r.get("name")) == key])
    for key, fn in FLAGS.items():
        out["flags"][key] = group([r for r in entries
                                   if fn((r.get("name") or "").split("/")[0].strip())])
    heat = _feature_row("heat_60m", entries)
    if heat:
        out["cluster_heat"] = {k: heat[k] for k in
                               ("cut", "n", "died_low", "died_high", "ran_low", "ran_high",
                                "auc_died", "auc_ran", "auc_died_h1", "auc_died_h2",
                                "auc_ran_h1", "auc_ran_h2") if k in heat}
    out["base"] = {"n": len(entries), "died_pct": _pct(entries, "died"), "ran_pct": _pct(entries, "ran")}
    json.dump(out, open(os.path.join(BASE, "reports", "pump-themes.json"), "w"), indent=1)
    print(f"themes: {len(entries)} entries, base {out['base']['died_pct']}% died / "
          f"{out['base']['ran_pct']}% ran")
    for key, g in out["themes"].items():
        if g["n"]:
            print(f"  {key:<16} n {g['n']:>3} died {g['died_pct']}% ran {g['ran_pct']}%")
    if out.get("cluster_heat"):
        h = out["cluster_heat"]
        print(f"  crowding: low {h['ran_low']}% run, high {h['ran_high']}% run, gating {h['ran_low']}% / "
              f"{h['ran_high']}% die, AUC {h['auc_ran']} (halves {h['auc_ran_h1']}/{h['auc_ran_h2']})")
    return out


def sleeve():
    """The one shape with a positive mean, run at a size where being wrong is already paid for.

    One ticket per followed launch at the detection price, no target, 30% stop, out at fifteen minutes. The
    same replay() the report uses, so the sleeve and the variant table can never disagree about a trade."""
    rule = {**ENTRY_GATE, "tp": SLEEVE["tp"], "stop": SLEEVE["stop"],
            "max_hold_min": SLEEVE["hold_min"]}
    saved = COST_PER_SIDE
    globals()["COST_PER_SIDE"] = SLEEVE["cost_per_side"]
    tickets, fwd = [], []
    entries = _entries()
    budget = Budget(SLEEVE_BUDGET_S, "sleeve")
    budget.say(f"replaying {len(entries)} launches")
    replayed = 0
    try:
        for e in entries:
            if budget.stop():
                budget.say(f"budget spent after {replayed} of {len(entries)} launches; the numbers below "
                           f"describe part of the set")
                break
            replayed += 1
            if replayed % 5000 == 0:
                budget.say(f"{replayed} of {len(entries)} launches replayed, {len(tickets)} tickets")
            t = replay(rule, e["series"])
            if not t:
                continue
            row = {"at": t["at"], "entry_age": t["entry_age"], "net": round(t["net"], 4),
                   "why": t["outcome"], "pnl_pct": round(t["net"] * SLEEVE["stake_pct"], 5)}
            tickets.append(row)
            if (t["at"] or "") >= SLEEVE["added"]:
                fwd.append(t)
    finally:
        globals()["COST_PER_SIDE"] = saved
    tickets.sort(key=lambda r: r["at"] or "")
    out = {"generated": now_utc().isoformat(timespec="seconds"), "rule": dict(SLEEVE),
           "n_tickets": len(tickets), "replayed": replayed, "of_launches": len(entries),
           "budget_s": SLEEVE_BUDGET_S,
           "partial": replayed < len(entries)}
    if not tickets:
        out["verdict"] = ("no tickets yet" if not out["partial"] else
                          f"incomplete: {replayed} of {len(entries)} launches replayed inside the "
                          f"{SLEEVE_BUDGET_S}s budget, so not even one ticket was reached")
        json.dump(out, open(os.path.join(BASE, "reports", "pump-sleeve.json"), "w"), indent=1)
        print(f"sleeve: {out['verdict']}")
        return out
    nets = [r["net"] for r in tickets]
    pnl = [r["pnl_pct"] for r in tickets]
    cum = peak = dd = streak = worst = 0.0
    for p in pnl:
        cum += p
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
        streak = min(0.0, streak + p) if p <= 0 else 0.0
        worst = min(worst, streak)
    out.update({"mean_net_per_ticket": round(sum(nets) / len(nets), 3),
                "median_net_per_ticket": round(sorted(nets)[len(nets) // 2], 3),
                "pnl_pct_of_notional": round(sum(pnl), 4),
                "max_drawdown_pct": round(dd, 4), "worst_losing_streak_pct": round(worst, 4),
                "kill_switch_pct": SLEEVE["kill_drawdown_pct"], "killed": dd <= -SLEEVE["kill_drawdown_pct"],
                "reasons": {k: sum(1 for r in tickets if r["why"] == k)
                            for k in ("time", "stop", "vanished", "take_profit", "open")}})
    out["review_tickets"] = SLEEVE["review_tickets"]
    if out["partial"]:
        # a subset of launches is not the sleeve: the drawdown of part of a run is not a drawdown
        out["verdict"] = (f"incomplete: {replayed} of {len(entries)} launches replayed inside the "
                          f"{SLEEVE_BUDGET_S}s budget, so these figures are part of the set, not a verdict")
    elif out["killed"]:
        out["verdict"] = f"killed: drawdown {dd:.4f}% past the {SLEEVE['kill_drawdown_pct']}% switch"
    elif len(tickets) < SLEEVE["review_tickets"]:
        out["verdict"] = "too few tickets to judge"
    elif out["mean_net_per_ticket"] > 0:
        out["verdict"] = "positive at the review size: the tail is doing the work, keep the size small"
    else:
        out["verdict"] = "non-positive at the review size: the sleeve ends here"
    out["forward_only"] = ({"n": len(fwd), "mean_net": round(sum(t["net"] for t in fwd) / len(fwd), 3)}
                           if fwd else None)
    out["tickets"] = tickets[-40:]
    json.dump(out, open(os.path.join(BASE, "reports", "pump-sleeve.json"), "w"), indent=1)
    print(f"sleeve: {len(tickets)} tickets, mean {out['mean_net_per_ticket']} a ticket, "
          f"{out['pnl_pct_of_notional']}% of notional, drawdown {out['max_drawdown_pct']}% "
          f"(kill at -{SLEEVE['kill_drawdown_pct']}%), {out['verdict']}")
    return out


def filters():
    """Kept as a name, implemented once. The old screen computed its own buckets and drifted from `tune`
    by a row or two, which is the kind of two-code-paths disagreement this project fixes rather than
    documents. It now reads the same numbers and writes them under the old file name."""
    out = tune()
    slim = {"generated": out["generated"], "n": out["n"], "died_pct": out["died_pct"],
            "ran_pct": out["ran_pct"], "features": out["features"], "candidates": out["candidates"],
            "note": "computed by tune(); this file exists for continuity"}
    json.dump(slim, open(os.path.join(BASE, "reports", "pump-filters.json"), "w"), indent=1)
    return slim


def health(dry=False):
    """Is the machine still running, and is it still finding launches?

    The pump pipeline has four moving parts on cron and no watchdog. If the watch loop dies or the feed starts
    answering 403 the ledger simply stops growing, and nothing in the desk would say so. This reads the ledger
    rather than the cron table: a job can be scheduled and still be dead, and only the timestamps tell the
    difference.
    """
    now = now_utc()
    seen = load(SEEN)
    obs = load(OBS)

    def minutes_since(rows, key):
        stamps = []
        for r in rows:
            try:
                stamps.append(datetime.fromisoformat(r.get(key) or ""))
            except Exception:
                continue
        if not stamps:
            return None
        return round((now - max(stamps)).total_seconds() / 60, 1)

    last_launch = minutes_since(seen, "first_seen")
    last_obs = minutes_since(obs, "at")
    hour_ago = now.timestamp() - 3600
    launches_1h = sum(1 for r in seen if (r.get("first_seen") or "") >=
                      datetime.fromtimestamp(hour_ago, timezone.utc).isoformat(timespec="seconds"))
    obs_1h = sum(1 for r in obs if (r.get("at") or "") >=
                 datetime.fromtimestamp(hour_ago, timezone.utc).isoformat(timespec="seconds"))
    recent = [r["age_min_at_seen"] for r in seen[-40:] if r.get("age_min_at_seen") is not None]
    med_age = round(sorted(recent)[len(recent) // 2], 2) if recent else None
    failed_recent = 0
    try:
        with open(os.path.join(BASE, "reports", "pump.log")) as f:
            for line in f.readlines()[-200:]:
                if "requests failed" in line:
                    failed_recent += 1
    except Exception:
        pass
    out = {"generated": now.isoformat(timespec="seconds"),
           "minutes_since_last_detection": last_launch, "minutes_since_last_observation": last_obs,
           "launches_last_hour": launches_1h, "observations_last_hour": obs_1h,
           "median_detection_age_min": med_age,
           "log_lines_with_failures": failed_recent,
           # Starvation used to look like health. Detection can be perfect while almost nothing is priced,
           # if the GeckoTerminal quota is not ours (keyless is per IP and shared), so carry both the size of
           # the queue and which quota we are spending into every health line.
           "due_now": len(due()),
           "api_quota": "demo-key" if _CG_KEY else "keyless-shared",
           "state": "ok"}
    problems = []
    if last_launch is None or last_launch > 8:
        problems.append(f"detection silent for {last_launch} minutes")
    if last_obs is None or last_obs > 12:
        problems.append(f"observations silent for {last_obs} minutes")
    if launches_1h == 0:
        problems.append("no launches in the last hour")
    if problems:
        out["state"] = "stale"
        out["problems"] = problems
        text = "PUMP PIPELINE STALE: " + "; ".join(problems) + f" (log failure lines {failed_recent})"
        print(text)
        if not dry:
            try:
                import alert
                alert.send(text, key="pump-stale")
            except Exception as e:
                print(f"alert failed ({e})")
    else:
        print(f"health: ok, detection {last_launch}m ago, observations {last_obs}m ago, "
              f"{launches_1h} launches and {obs_1h} observations in the last hour, "
              f"median detection age {med_age}m, {out['due_now']} due on {out['api_quota']}")
    json.dump(out, open(os.path.join(BASE, "reports", "pump-health.json"), "w"), indent=1)
    return out


MIGRATED = os.path.join(DATA, "migrated.jsonl")
HOLDERS = os.path.join(DATA, "migration-holders.jsonl")
GRADUATION_FDV = 69000      # approximate, from the Library's pump.fun research: ~85 SOL raised, ~$69k cap
CANDIDATE_FDV = 22000       # only bother probing launches that got within a third of graduating
POST_SCHEDULE = (1, 3, 6, 15, 30, 60, 120, 360, 1440)
MIGRATION_DEXES = ("pumpswap", "raydium", "meteora", "orca", "raydium-cpmm")   # minutes after the migration event


def migrations():
    return load(MIGRATED)


def follow(probe_limit=12, obs_limit=60):
    """Follow a launch across graduation.

    The launch feed only ever shows pump-fun curve pools (`scan` filters on exactly that), so a token leaves
    the dataset at the moment it graduates and moves to pumpswap. Every question about the graduated cohort
    therefore used to be a question about a coverage hole: 14 of 70,248 observations were on a post-graduation
    pool.

    Two passes, both one request per token unless the batched route can carry it:

      probe  a token that got near the graduation cap and has gone quiet is looked up by mint. If its best
             pool is no longer on pump-fun, the migration is recorded with its timestamp, pool and price.
      follow every recorded migration gets the post-migration schedule, priced in batches, so the graduated
             cohort has a series instead of a single row.

    Both are append-only. Nothing here decides whether the cohort is good; it only makes it measurable.
    """
    known = {m["mint"] for m in migrations()}
    obs = load(OBS)
    peak, last = {}, {}
    for o in obs:
        m = o.get("mint")
        if not m:
            continue
        if (o.get("fdv") or 0) > peak.get(m, 0):
            peak[m] = o.get("fdv") or 0
        if m not in last or (o.get("age_min") or 0) > (last[m].get("age_min") or 0):
            last[m] = o

    cands = []
    for s in load(SEEN):
        m = s["mint"]
        if m in known or peak.get(m, 0) < CANDIDATE_FDV:
            continue
        lo = last.get(m) or {}
        if lo.get("dex") and lo["dex"] != "pump-fun":
            continue                     # already followed under the new pool
        if (lo.get("age_min") or 0) < 4:
            continue                     # still on the curve, nothing to probe yet
        cands.append((lo.get("age_min") or 0, s, peak[m]))
    cands.sort(key=lambda t: -t[2])       # the closest to graduating first

    probed = migrated = gone = refused = 0
    for _, s, pk in cands[:probe_limit]:
        snap = pool_snapshot(s["mint"], s["pool"])
        time.sleep(RATE_SLEEP)
        if snap is FAILED:
            refused += 1
            if refused >= 3:
                print("follow: the feed is refusing requests, stopping the probe pass")
                break
            continue
        probed += 1
        if snap is None:
            append(MIGRATED, {"mint": s["mint"], "name": s.get("name"), "from_pool": s["pool"],
                              "to_pool": None, "dex": None, "at": now_utc().isoformat(timespec="seconds"),
                              "peak_fdv": pk, "state": "gone", "price": None, "fdv": None,
                              "liquidity": None, "detection": "probe"})
            gone += 1
            continue
        # a migration shows up either as a different dex or as a different best pool: GeckoTerminal keeps
        # the curve pool listed after graduation, and sometimes still ranks it first by liquidity
        still_curve = snap.get("dex") == "pump-fun" and snap.get("pool") == s["pool"]
        if still_curve:
            continue
        append(MIGRATED, {"mint": s["mint"], "name": s.get("name"), "from_pool": s["pool"],
                          "to_pool": snap["pool"], "dex": snap.get("dex"),
                          "at": now_utc().isoformat(timespec="seconds"), "peak_fdv": pk, "state": "migrated",
                          "price": snap.get("price"), "fdv": snap.get("fdv"),
                          "liquidity": snap.get("liquidity"), "detection": "probe"})
        holder_snapshot(s["mint"], snap["pool"], "probe")
        migrated += 1

    # the post-migration series: batched by pool, scheduled by minutes since the migration was first seen
    rows = [m for m in migrations() if m.get("to_pool")]
    have = {}
    for o in obs:
        if o.get("post_mig_min") is not None:
            have.setdefault((o.get("mint"), o.get("pool")), set()).add(o["post_mig_min"])
    todo = []
    for m in rows:
        key = (m["mint"], m["to_pool"])
        try:
            at = datetime.fromisoformat(m["at"])
        except Exception:
            continue
        since = (now_utc() - at).total_seconds() / 60
        done = have.get(key, set())
        due_points = [p for p in POST_SCHEDULE if p <= since and p not in done]
        if due_points:
            todo.append((max(due_points), m))
    # sort on the due point only: tuples of (int, dict) raise as soon as two migrations come due together,
    # which is exactly what happens after a busy hour
    todo.sort(key=lambda t: t[0])
    taken = 0
    refused = 0
    for i in range(0, len(todo), MULTI_MAX):
        if taken >= obs_limit:
            break
        chunk = todo[i:i + MULTI_MAX]
        got = multi_snapshot([m["to_pool"] for _, m in chunk])
        if got is FAILED:
            refused += 1
            if refused >= 2:
                print("follow: the pool route is refusing, post-migration pass stopping early")
                break
            time.sleep(RATE_SLEEP)
            continue
        for point, m in chunk:
            snap = (got or {}).get(m["to_pool"])
            if not snap or not snap.get("price"):
                continue
            append(OBS, {"at": now_utc().isoformat(timespec="seconds"), "mint": m["mint"], "pool": m["to_pool"],
                         "age_min": None, "price": snap["price"], "fdv": snap["fdv"],
                         "liquidity": snap["liquidity"], "dex": m.get("dex"), "pools": 1,
                         "buyers_5m": snap.get("buyers_5m"), "buys_5m": snap.get("buys_5m"),
                         "sells_5m": snap.get("sells_5m"), "volume_5m": snap.get("volume_5m"),
                         "vanished": False, "src": "follow", "post_mig_min": point})
            taken += 1
    print(f"follow: {probed} probed, {migrated} migrated, {gone} gone, {taken} post-migration observations, "
          f"{refused} batch refusals")
    return 0


def migrated_report():
    """Is the graduated cohort different from the rest? Same arithmetic on both, no fitting yet.

    The comparison that matters is not "did any graduated token go up" but "did it go up more than the tokens
    that never graduated, measured over the same window, after the same costs". Both sides are read off the
    observations, and the ones with too few points are counted rather than dropped silently.
    """
    obs = load(OBS)
    mig = [m for m in migrations() if m.get("to_pool")]
    out = {"generated": now_utc().isoformat(timespec="seconds"),
           "schedule_min": list(POST_SCHEDULE), "graduation_fdv_assumption": GRADUATION_FDV,
           "migrations_recorded": len(migrations()), "migrated": len(mig),
           "gone_without_pool": len([m for m in migrations() if m.get("state") == "gone"])}

    def series(mint, pool):
        pts = [o for o in obs if o.get("mint") == mint and o.get("pool") == pool and o.get("price")]
        pts.sort(key=lambda o: o["at"])
        return pts

    post, first_obs, second_obs = [], 0, 0
    for m in mig:
        pts = series(m["mint"], m["to_pool"])
        if len(pts) < 2:
            first_obs += 1
            continue
        p0, p1 = pts[0]["price"], pts[-1]["price"]
        if not p0:
            continue
        ret = p1 / p0 - 1
        if len(pts) >= 3:
            second_obs += 1
        post.append({"mint": m["mint"], "name": m.get("name"), "dex": m.get("dex"),
                     "points": len(pts), "minutes": round((datetime.fromisoformat(pts[-1]["at"]) -
                     datetime.fromisoformat(pts[0]["at"])).total_seconds() / 60, 1),
                     "return_pct": round(ret * 100, 1)})

    def stats(rows):
        r = [x["return_pct"] for x in rows]
        if not r:
            return {}
        r.sort()
        return {"n": len(r), "mean_pct": round(sum(r) / len(r), 1),
                "median_pct": round(r[len(r) // 2], 1),
                "positive_pct": round(100 * sum(1 for v in r if v > 0) / len(r), 1),
                "best_pct": round(max(r), 1), "worst_pct": round(min(r), 1)}

    # the control: tokens that never migrated, scored over the same distance between their own first and last
    # observations, and only those whose window is comparable
    mig_mints = {m["mint"] for m in migrations()}
    ctrl, bym = [], {}
    for o in obs:
        if o.get("post_mig_min") is not None or not o.get("price"):
            continue
        bym.setdefault(o["mint"], []).append(o)
    for mint, pts in bym.items():
        if mint in mig_mints or len(pts) < 2:
            continue
        pts.sort(key=lambda o: o["at"])
        p0, p1 = pts[0]["price"], pts[-1]["price"]
        if not p0:
            continue
        ctrl.append({"mint": mint, "points": len(pts), "return_pct": round((p1 / p0 - 1) * 100, 1)})

    out["post_migration"] = {"stats": stats(post), "awaiting_more_points": first_obs,
                             "with_three_or_more": second_obs, "max_series_minutes": 1440,
                             "examples": sorted(post, key=lambda x: -x["return_pct"])[:5]}
    out["control_all_observed"] = {"stats": stats(ctrl), "note": "first to last observation, any age, "
                                   "not a like-for-like window yet"}
    json.dump(out, open(os.path.join(BASE, "reports", "pump-migrated.json"), "w"), indent=1)
    pm, ct = out["post_migration"]["stats"], out["control_all_observed"]["stats"]
    print(f"migrated: {out['migrated']} recorded, {out['gone_without_pool']} gone without a pool")
    if pm:
        print(f"  post-migration  n={pm['n']} mean {pm['mean_pct']}% median {pm['median_pct']}% "
              f"positive {pm['positive_pct']}%")
    else:
        print("  post-migration  no series with two points yet")
    if ct:
        print(f"  control         n={ct['n']} mean {ct['mean_pct']}% median {ct['median_pct']}% "
              f"positive {ct['positive_pct']}%")
    return 0


def status():
    seen, obs = load(SEEN), load(OBS)
    sample = [s for s in seen if followed(s)]
    p = due()
    print(f"launches {len(seen)}, in sample {len(sample)}, observations {len(obs)}, due now {len(p)}")
    for lag, s, nxt in p[:5]:
        print(f"  {(s.get('name') or '?')[:26]:<26} next at {nxt}m  lag {lag:.1f}m")
    return 0


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "report").strip()
    if cmd == "scan":
        scan()
        return 0
    if cmd == "detect":
        scan(pages=2)
        return 0
    if cmd == "watch":
        return watch()
    if cmd == "observe":
        observe()
        return 0
    if cmd == "report":
        report()                       # writes the file and prints the table; the dict is not an exit code
        return 0
    if cmd == "filters":
        filters()
        return 0
    if cmd == "sleeve":
        sleeve()
        return 0
    if cmd == "tune":
        tune()
        return 0
    if cmd == "themes":
        themes()
        return 0
    if cmd == "follow":
        pl = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else 4
        ol = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3].isdigit() else 60
        return follow(probe_limit=pl, obs_limit=ol)
    if cmd == "migrated":
        return migrated_report()
    if cmd == "health":
        health(dry="--dry" in sys.argv)
        return 0
    if cmd == "status":
        return status()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
