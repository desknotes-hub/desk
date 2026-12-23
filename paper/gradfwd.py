#!/usr/bin/env python3
"""The forward test for the one graduated-coin rule that survived the retrospective.

`grad.py` found a rule by looking backwards: at fifteen minutes past a migration, buy if the pool still holds
$5,000 of reserve and the price has not fallen below 90% of its first reading, then hold six hours. It also
found that this number could be an artifact of reading reserve late, and that its positive subset was nine
tickets carried by two winners.

So this file does not discover anything. It replays the rule over migrations the follower recorded *after* the
pre-registration was written, using only observations that existed at the moment of each decision, and it will
say `forming` until thirty tickets exist rather than pretending a sample of six is a result.

  ./gradfwd.py report   the tickets, the ungated counterfactual, and the verdict

Rule and kill criteria: notes/2026-12-21-graduated-forward-prereg.md
"""
import json
import os
import statistics
import sys
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data", "pump")
OBS = os.path.join(DATA, "obs.jsonl")
MIGRATED = os.path.join(DATA, "migrated.jsonl")
TICKETS = os.path.join(DATA, "gradfwd-tickets.jsonl")
REPORT = os.path.join(BASE, "reports", "gradfwd.json")

# fixed before the first ticket; see the pre-registration
START = "2026-12-21T00:20:00+00:00"   # nothing observed before this counts, so the rule cannot be fitted
DECIDE_MIN = 15
LATE_AFTER_MIN = 45
RESERVE_FLOOR = 5000.0
HOLD_RATIO = 0.90
HOLD_MIN = 375                        # six hours after the decision point
COST_PER_SIDE = 0.03
SAMPLE_BAR = 30
KILL_MEAN = -10.0
KILL_MEDIAN = -5.0
GATE_EDGE = 10.0                      # the gate must beat the ungated cohort by this much to be worth anything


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


def net(gross):
    return ((1 + gross) * (1 - COST_PER_SIDE) ** 2 - 1) * 100


def parse_at(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def migration_times():
    """mint -> when the follower recorded the migration, the clock this rule is written against.

    `post_mig_min` on an observation is the *plan slot* the follower filled, not how long after the migration
    the observation was actually taken: the follower labels a price with the highest slot it still owed, so a
    pool first read an hour late is stamped 2, 5 or 15 minutes. Sorting on that label built a path that was
    not in time order (one ticket's 1-minute point was 425 minutes old) and let a decision be priced from a
    reading taken a day early. Elapsed minutes from the migration are the only honest measure of "at fifteen
    minutes"; where none exists the ticket is late, which is what the pre-registration says to do with it.
    """
    out = {}
    for r in load(MIGRATED):
        t = parse_at(r.get("at"))
        if r.get("mint") and t:
            out.setdefault(r["mint"], t)
    return out


def series_by_migration():
    """Post-migration price paths, keyed the way the follower keys them, in elapsed-time order."""
    migs = migration_times()
    out = {}
    for o in load(OBS):
        if o.get("post_mig_min") is None or not o.get("price"):
            continue
        t, m0 = parse_at(o.get("at")), migs.get(o.get("mint"))
        if not t or not m0:
            continue
        elapsed = (t - m0).total_seconds() / 60.0
        if elapsed < 0:                 # a launch-curve reading from before the migration
            continue
        o = dict(o, elapsed_min=round(elapsed, 2))
        out.setdefault((o["mint"], o["pool"]), []).append(o)
    for k in out:
        out[k].sort(key=lambda o: o["elapsed_min"])
    return out


def ticket_for(mint, pool, path):
    """Apply the rule to one migration, or say why it was not taken."""
    first = path[0]
    decision = None
    for o in path:
        if o["elapsed_min"] >= DECIDE_MIN:
            decision = o
            break
    if decision is None:
        return {"mint": mint, "pool": pool, "state": "waiting", "why": "no observation at or past 15m yet",
                "points": len(path)}
    if decision["elapsed_min"] > LATE_AFTER_MIN:
        return {"mint": mint, "pool": pool, "state": "skipped", "why": "late",
                "decide_min": decision["elapsed_min"], "points": len(path)}
    reserve = decision.get("liquidity") or 0
    held = decision["price"] >= HOLD_RATIO * first["price"]
    trading = (decision.get("volume_5m") or 0) > 0
    gate = reserve >= RESERVE_FLOOR and held and trading
    # exit: the first point six hours past entry, else the last point we have, which is the cost of being stuck
    exit_row, why = path[-1], "vanish"
    for o in path:
        if o["elapsed_min"] >= decision["elapsed_min"] + HOLD_MIN:
            exit_row, why = o, "clock"
            break
    out = {"mint": mint, "pool": pool, "state": "taken" if gate else "gated_out",
           "decide_min": decision["post_mig_min"], "reserve": reserve, "held": held, "trading": trading,
           "entry": decision["price"], "exit_price": exit_row["price"], "exit": why,
           "hold_min": round(exit_row["elapsed_min"] - decision["elapsed_min"], 1),
           "decide_elapsed_min": decision["elapsed_min"],
           "net_pct": round(net(exit_row["price"] / decision["price"] - 1), 1),
           "points": len(path), "at": decision.get("at")}
    return out


def stats(vals):
    if not vals:
        return {}
    v = sorted(vals)
    return {"n": len(v), "median": round(statistics.median(v), 1), "mean": round(statistics.fmean(v), 1),
            "win_pct": round(100 * sum(1 for x in v if x > 0) / len(v), 1),
            "best": round(max(v), 1), "worst": round(min(v), 1)}


def verdict(taken, ungated):
    n = taken["n"] if taken else 0
    if n < SAMPLE_BAR:
        return "forming", f"{n} of {SAMPLE_BAR} tickets"
    if taken["mean"] < KILL_MEAN or taken["median"] < KILL_MEDIAN:
        return "dead", "mean or median past the kill line"
    if ungated and taken["mean"] - ungated["mean"] < GATE_EDGE:
        return "dead", "the gate did not beat the ungated cohort"
    if taken["mean"] > 0 and taken["median"] > 0 and taken["win_pct"] > 50:
        return "promoted", "positive on every measure at the sample bar"
    return "ambiguous", "past the sample bar but not positive on every measure"


def report():
    paths = series_by_migration()
    migs = migration_times()
    rows = []
    for (mint, pool), path in paths.items():
        # the pre-registration binds only the migrations recorded after it was written. That is the
        # migration's own timestamp (migrated.jsonl): filtering on the first observation let a pool whose
        # first read happened after the window carry a decision taken before it.
        mt = migs.get(mint)
        if not mt or mt < datetime.fromisoformat(START):
            continue
        rows.append(ticket_for(mint, pool, path))
    rows.sort(key=lambda r: r.get("at") or "")
    taken = [r for r in rows if r["state"] == "taken"]
    ungated = [r for r in rows if r["state"] in ("taken", "gated_out")]
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "rule": {"decide_min": DECIDE_MIN, "late_after_min": LATE_AFTER_MIN, "reserve_floor": RESERVE_FLOOR,
                    "hold_ratio": HOLD_RATIO, "hold_min": HOLD_MIN, "cost_per_side_pct": COST_PER_SIDE * 100},
           "migrations_seen": len(rows),
           "waiting": sum(1 for r in rows if r["state"] == "waiting"),
           "skipped_late": sum(1 for r in rows if r.get("why") == "late"),
           "gated_out": sum(1 for r in rows if r["state"] == "gated_out"),
           "taken": stats([r["net_pct"] for r in taken]),
           "ungated": stats([r["net_pct"] for r in ungated]),
           "exits": {w: sum(1 for r in taken if r["exit"] == w) for w in ("clock", "vanish")},
           "median_hold_min": round(statistics.median([r["hold_min"] for r in taken]), 0) if taken else None,
           "why_gated_out": {}}
    for r in ungated:
        if r["state"] != "gated_out":
            continue
        reason = ("reserve" if (r.get("reserve") or 0) < RESERVE_FLOOR else
                  "did not hold" if not r.get("held") else "no volume")
        out["why_gated_out"][reason] = out["why_gated_out"].get(reason, 0) + 1
    out["status"], out["status_reason"] = verdict(out["taken"], out["ungated"])
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    json.dump(out, open(REPORT, "w"), indent=1)
    with open(TICKETS, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"gradfwd: {out['status']} ({out['status_reason']})")
    print(f"  migrations {out['migrations_seen']}: {out['taken']['n'] if out['taken'] else 0} taken, "
          f"{out['gated_out']} gated out, {out['skipped_late']} late, {out['waiting']} waiting")
    if out["taken"]:
        t = out["taken"]
        print(f"  gated   n={t['n']} median {t['median']}% mean {t['mean']}% win {t['win_pct']}% "
              f"(best {t['best']}%, worst {t['worst']}%)")
    if out["ungated"]:
        u = out["ungated"]
        print(f"  ungated n={u['n']} median {u['median']}% mean {u['mean']}% win {u['win_pct']}%")
    if out["why_gated_out"]:
        print(f"  gated out on: {out['why_gated_out']}")
    return 0


def main():
    if (sys.argv[1] if len(sys.argv) > 1 else "report") == "report":
        return report()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
