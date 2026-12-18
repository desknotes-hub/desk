#!/usr/bin/env python3
"""Who buys a launch in its first minutes, and does buying when they buy pay?

The sniper asked whether we can be fast. This asks the opposite question: we will never be in the creation
block, but somebody is, and those wallets leave a public trail. If a set of wallets reliably buys launches
that then run, following them is a strategy that does not need our latency to be better than theirs - it needs
their judgement to be better than the market's, and that is measurable.

The scarce resource is not analysis, it is the record. Nothing here can be reconstructed later: the trade
history of a token is readable only while the chain keeps it and only if someone was watching, so this
collects first and scores afterwards.

  ./wallets.py collect   for tokens now a minute or two old, record who bought and at what price
  ./wallets.py score     what following those wallets would have paid, once outcomes exist
  ./wallets.py status    how much trail is recorded
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import pump as P
import sniper as S

DATA = os.path.join(BASE, "data", "pump")
CREATES = os.path.join(DATA, "snipe-creates.jsonl")
BUYS = os.path.join(DATA, "wallet-buys.jsonl")
REPORT = os.path.join(BASE, "reports", "wallets.json")

WINDOW_S = (45, 240)              # only tokens this young: their trade list is still their whole history
MAX_SIGS = 25                     # trades read per token
MAX_TOKENS_PER_RUN = 3            # three tokens a run is ninety requests, which this RPC can take
COST_PER_SIDE = S.COST_PER_SIDE
FEE_OVERHEAD = S.PRIORITY_FEE_SOL / S.POSITION_SOL


def rpc(method, params, timeout=25):
    """Two tries and then give up quietly: a shared public RPC says 429 as a matter of course, and one refused
    request must not end a run that has already recorded what it read."""
    for attempt in range(2):
        try:
            return S.rpc(method, params, timeout)
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return None


def buys_in_tx(tx):
    """Who received tokens in this transaction, how many, and what they paid for them.

    From the balance changes rather than from instruction parsing: whoever gained tokens is a buyer, whatever
    route the transaction took to get there."""
    try:
        keys = [k.get("pubkey") for k in tx["transaction"]["message"]["accountKeys"]]
        meta = tx["meta"]
        pre_tok, post_tok = meta.get("preTokenBalances") or [], meta.get("postTokenBalances") or []
    except (KeyError, TypeError):
        return []
    pre = {(b["accountIndex"], b["mint"]): float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0)
           for b in pre_tok}
    owners = {}
    for b in pre_tok + post_tok:
        owners[b["accountIndex"]] = b.get("owner")
    gained = []
    for b in post_tok:
        i, mint = b["accountIndex"], b["mint"]
        before = pre.get((i, mint), 0.0)
        after = float((b.get("uiTokenAmount") or {}).get("uiAmount") or 0)
        if after > before:
            gained.append((owners.get(i), mint, after - before))
    pre_lam = (meta.get("preBalances") or [])
    post_lam = (meta.get("postBalances") or [])
    out = []
    for owner, mint, tokens in gained:
        if not owner or tokens <= 0:
            continue
        idx = next((i for i, k in enumerate(keys) if k == owner), None)
        sol_paid = None
        if idx is not None and idx < len(pre_lam) and idx < len(post_lam):
            sol_paid = (pre_lam[idx] - post_lam[idx]) / 1e9
        out.append({"wallet": owner, "mint": mint, "tokens": tokens, "sol_paid": sol_paid,
                    "price_sol": (sol_paid / tokens) if sol_paid and tokens and sol_paid > 0 else None})
    return out


def collect(limit=MAX_TOKENS_PER_RUN):
    """Trail first. A token is read only while its history is still short enough to be its whole history."""
    done = {r["sig"] for r in P.load(BUYS)}
    now = datetime.now(timezone.utc).timestamp()
    cands = []
    for c in P.load(CREATES):
        if c["sig"] in done:
            continue
        try:
            age = now - datetime.fromisoformat(c["seen_at"]).timestamp()
        except Exception:
            continue
        if WINDOW_S[0] <= age <= WINDOW_S[1]:
            cands.append((age, c))
    cands.sort()
    n_tokens = n_buys = 0
    resolved = {}
    for age, c in cands[:limit]:
        if not c.get("curve"):
            # most creations were never sampled for pricing, so the curve has to be found here: two requests,
            # and without it the token's trade history has no address to ask for
            tx = rpc("getTransaction", [c["sig"], {"maxSupportedTransactionVersion": 1,
                                                   "encoding": "jsonParsed", "commitment": "confirmed"}])
            if not tx:
                continue
            mint = S.mint_from_tx(tx)
            curve, keys = S.curve_from_tx(tx)
            if not curve or not (mint or "").endswith("pump"):
                continue
            c.update({"mint": mint, "curve": curve, "slot": tx.get("slot")})
            resolved[c["sig"]] = {"mint": mint, "curve": curve, "slot": tx.get("slot")}
        sigs = rpc("getSignaturesForAddress", [c["curve"], {"limit": MAX_SIGS, "commitment": "confirmed"}])
        if sigs is None:
            print("wallets: feed refused, stopping this run with what was already recorded")
            break
        for s in sigs:
            if s.get("err"):
                continue
            tx = rpc("getTransaction", [s["signature"], {"maxSupportedTransactionVersion": 1,
                                                         "encoding": "jsonParsed",
                                                         "commitment": "confirmed"}])
            if not tx:
                continue
            for b in buys_in_tx(tx):
                if b["mint"] != c.get("mint"):
                    continue
                P.append(BUYS, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                "sig": c["sig"], "mint": c["mint"], "slot": s.get("slot"),
                                "tx": s["signature"], "block_time": s.get("blockTime"), **b})
                n_buys += 1
            time.sleep(0.25)
        # a token is marked read even when nothing was found, so a quiet launch is not re-scanned every run
        P.append(BUYS, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sig": c["sig"],
                        "mint": c.get("mint"), "wallet": None, "note": "scan complete"})
        n_tokens += 1
    if resolved:
        # keep the resolved mint/curve on the create ledger so the sniper can price wallet tokens without
        # resolving the same transaction again (and burning a shared RPC budget)
        rows = P.load(CREATES)
        for r in rows:
            if r["sig"] in resolved:
                r.update(resolved[r["sig"]])
        with open(CREATES, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    print(f"wallets: {n_tokens} tokens scanned, {n_buys} buys recorded")
    return n_buys


def wallets_by_activity():
    counts = {}
    for r in P.load(BUYS):
        w = r.get("wallet")
        if not w:
            continue
        counts.setdefault(w, {"buys": 0, "tokens": set(), "sol": 0.0})
        counts[w]["buys"] += 1
        counts[w]["tokens"].add(r["mint"])
        counts[w]["sol"] += r.get("sol_paid") or 0
    return counts


def score():
    """Following a wallet means paying what it paid. The outcome needs a later price, which the sniper's
    ladder supplies, so this stays empty until the two ledgers overlap."""
    quotes = {}
    for q in P.load(S.QUOTES):
        if q.get("price_sol"):
            quotes.setdefault(q["mint"], []).append(q)

    def qt(q):
        return datetime.fromisoformat(q["at"].replace("Z", "+00:00")).timestamp()

    for v in quotes.values():
        v.sort(key=qt)
    counts = wallets_by_activity()
    graded = {}
    graded_mints = set()
    entry_kinds = {}
    for r in P.load(BUYS):
        w, mint, px = r.get("wallet"), r.get("mint"), r.get("price_sol")
        if not w or not (mint or "").endswith("pump"):
            continue                      # pump.fun mints end in "pump"; other mints are resolution noise
        bt = r.get("block_time")
        if not bt:
            continue
        later = [q for q in quotes.get(mint, []) if qt(q) > bt + 1]
        if not later:
            continue                      # a quote from before the buy is not an exit
        fee = 2 * COST_PER_SIDE + FEE_OVERHEAD
        entry_kind = "wallet_price"
        if not px or px <= 0:
            if r.get("source") != "watchlist":
                continue                  # a buy whose own record has no price is not a priced follow
            # watched wallets that buy through the Pump.fun app pay from another account, so the price they
            # paid is not in the transaction: enter at the first quote after the buy instead, which is also
            # what a follower could actually get
            px = later[0]["price_sol"]
            later = later[1:]
            entry_kind = "first_quote"
        net = None
        for q in later:
            move = q["price_sol"] / px - 1
            held = qt(q) - bt
            if move >= S.TP:
                net = S.TP - fee
                break
            if move <= S.STOP:
                net = move - fee
                break
            if held >= S.HOLD_S:
                net = move - fee
                break
        if net is None:
            if not later:
                continue
            net = later[-1]["price_sol"] / px - 1 - fee   # still open at the last quote
        graded.setdefault(w, []).append(net)
        graded_mints.add(mint)
        entry_kinds[entry_kind] = entry_kinds.get(entry_kind, 0) + 1
    ranked = [{"wallet": w, "n": len(v), "mean_net": round(sum(v) / len(v), 3),
               "tokens_seen": len(counts.get(w, {}).get("tokens", ())),
               "buys": counts.get(w, {}).get("buys")}
              for w, v in graded.items() if len(v) >= 2]
    ranked.sort(key=lambda x: -x["mean_net"])
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "buys_recorded": sum(1 for r in P.load(BUYS) if r.get("wallet")),
           "wallets_seen": len(counts), "wallets_with_two_graded_buys": len(ranked),
           "graded_buys": sum(len(v) for v in graded.values()), "graded_tokens": len(graded_mints),
           "entry_kind": entry_kinds,
           "top": ranked[:15],
           "note": ("following means paying the same price; only pump.fun mints with a sniper quote logged "
                    "after the buy's block time are graded, and the exit is the last quote taken. Nothing "
                    "here has been through a holdout.")}
    json.dump(out, open(REPORT, "w"), indent=1)
    print(f"wallets: {out['buys_recorded']} buys from {out['wallets_seen']} wallets, "
          f"{out['wallets_with_two_graded_buys']} with two or more graded")
    for w in ranked[:5]:
        print(f"  {w['wallet'][:8]}... n {w['n']:>2} mean {w['mean_net']:+.3f} "
              f"(seen on {w['tokens_seen']} tokens, {w['buys']} buys)")
    if not ranked:
        print("  nothing graded yet: the two ledgers do not overlap enough to price a follower")
    return out


def status():
    buys = [r for r in P.load(BUYS) if r.get("wallet")]
    scans = [r for r in P.load(BUYS) if not r.get("wallet")]
    counts = wallets_by_activity()
    print(f"tokens scanned {len(scans)}, buys {len(buys)}, wallets {len(counts)}")
    if counts:
        top = sorted(counts.items(), key=lambda kv: -kv[1]["buys"])[:3]
        for w, c in top:
            print(f"  {w[:10]}... {c['buys']} buys across {len(c['tokens'])} tokens, {c['sol']:.3f} SOL in")
    return 0


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status").strip()
    if cmd == "collect":
        collect()
        return 0
    if cmd == "score":
        score()
        return 0
    if cmd == "status":
        return status()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
