#!/usr/bin/env python3
"""Follow the few leaderboard wallets that look like people, by polling their public transaction list.

The wallet trail in wallet-buys.jsonl only sees buyers on tokens the sniper happened to sample, and none of
the Solana Tracker leaderboard wallets ever showed up there. This polls those wallets directly: every new
transaction on a watched wallet is read, and a pump.fun buy becomes a row in the same wallet-buys ledger the
sniper already prices (fake create row keyed by the buy's own signature, so the existing wallet-priority quote
path picks it up without new plumbing).

  ./watchlist.py build   pick the human-scale wallets off the leaderboard into watchlist.json
  ./watchlist.py poll    read new transactions on each watched wallet and record pump.fun buys
  ./watchlist.py status  what is watched and what has been recorded
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import pump as P
import sniper as S
import wallets as W

DATA = os.path.join(BASE, "data", "pump")
LEADERBOARD = os.path.join(DATA, "leaderboard-solanatracker.json")
LEADERBOARD_EXPANDED = os.path.join(DATA, "leaderboard-expanded.json")   # 8 platform boards, 150 wallets
WATCH = os.path.join(DATA, "watchlist.json")
STATE = os.path.join(DATA, "watchlist-state.json")
BUYS = W.BUYS
CREATES = W.CREATES

# Human-scale means the wallet is not a market maker: a person can look at tens of tokens a day, not hundreds.
MAX_TOKENS_PER_DAY = 30
MAX_BUYS_PER_DAY = 200
MIN_TOKENS_PER_DAY = 2            # fewer than this is a holder with a few big positions, not a stream to follow
MIN_BUYS_PER_DAY = 5
MIN_REALIZED = 10_000             # dollars realised over the leaderboard period; filters out lucky one-offs
POLL_LIMIT = 10                   # newest signatures requested per wallet per run
MAX_TX_PER_RUN = 15               # transactions read per run, so the shared RPC stays polite


def per_day(row):
    p, c = row.get("period") or {}, row.get("counts") or {}
    days = p.get("tradingDays") or 1
    return {"tokens_d": c.get("tokensTraded", 0) / days,
            "buys_d": c.get("buys", 0) / days,
            "trades_d": c.get("trades", 0) / days}


def build():
    path = LEADERBOARD_EXPANDED if os.path.exists(LEADERBOARD_EXPANDED) else LEADERBOARD
    rows = json.load(open(path))
    old = {}
    if os.path.exists(WATCH):
        old = {w["wallet"]: w for w in json.load(open(WATCH))}
    picked = []
    for r in rows:
        p, c = r.get("period") or {}, r.get("counts") or {}
        if p.get("realized", 0) < MIN_REALIZED:
            continue
        d = per_day(r)
        if d["tokens_d"] > MAX_TOKENS_PER_DAY or d["buys_d"] > MAX_BUYS_PER_DAY:
            continue
        if d["tokens_d"] < MIN_TOKENS_PER_DAY or d["buys_d"] < MIN_BUYS_PER_DAY:
            continue
        ident = r.get("identity") or {}
        picked.append({"wallet": r["wallet"], "board": r.get("_board"),
                       "name": ident.get("name") or (ident.get("platformProfiles") or {}).get("pumpfun-app", {}).get("handle"),
                       "realized": p.get("realized"), "roi_pct": p.get("roi"),
                       "win_rate": r.get("winRate"), "tokens_d": round(d["tokens_d"], 1),
                       "buys_d": round(d["buys_d"], 1),
                       "first_seen": (old.get(r["wallet"]) or {}).get("first_seen")
                       or datetime.now(timezone.utc).isoformat(timespec="seconds")})
    picked.sort(key=lambda x: -x["realized"])
    json.dump(picked, open(WATCH, "w"), indent=1)
    print(f"watchlist: {len(picked)} of {len(rows)} leaderboard wallets pass "
          f"({MIN_TOKENS_PER_DAY}-{MAX_TOKENS_PER_DAY} tokens/day, {MIN_BUYS_PER_DAY}-{MAX_BUYS_PER_DAY} buys/day, "
          f">= ${MIN_REALIZED} realised)")
    for w in picked:
        print(f"  {w['wallet'][:8]}... {str(w['name'])[:18]:18} {w['tokens_d']:>4} tokens/d "
              f"{w['buys_d']:>4} buys/d roi {w['roi_pct']}% win {w['win_rate']}%")
    return picked


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def save_state(st):
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w"), indent=1)
    os.replace(tmp, STATE)


def known_tx():
    s = set()
    try:
        with open(BUYS) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("tx"):
                    s.add(r["tx"])
    except FileNotFoundError:
        pass
    return s


def poll():
    if not os.path.exists(WATCH):
        build()
    watch = json.load(open(WATCH))
    st = load_state()
    seen_tx = known_tx()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    n_new = n_buys = n_tx = refused = 0
    for w in watch:
        wallet = w["wallet"]
        params = {"limit": POLL_LIMIT, "commitment": "confirmed"}
        last = (st.get(wallet) or {}).get("last_sig")
        if last:
            params["until"] = last
        sigs = W.rpc("getSignaturesForAddress", [wallet, params])
        time.sleep(0.3)                              # 19 wallets in a row is enough to draw a 429 if rushed
        if sigs is None:
            refused += 1
            continue                                 # skip this wallet, not the run: the others still get read
        if not sigs:
            continue
        newest = sigs[0]["signature"]
        if not last:
            # first sight of this wallet: set the cursor at its newest transaction and do not backfill, so
            # every buy on record is one that happened while we were actually watching
            st[wallet] = {"last_sig": newest, "since": now}
            n_new += 1
            continue
        cursor = last
        capped = False
        for s in reversed(sigs):                     # oldest first, so the cursor only moves past read rows
            if n_tx >= MAX_TX_PER_RUN:
                capped = True
                break
            if s.get("err") or s["signature"] in seen_tx:
                cursor = s["signature"]
                continue
            tx = W.rpc("getTransaction", [s["signature"], {"maxSupportedTransactionVersion": 1,
                                                           "encoding": "jsonParsed",
                                                           "commitment": "confirmed"}])
            if not tx:
                continue
            cursor = s["signature"]
            n_tx += 1
            seen_tx.add(s["signature"])
            # a watched wallet that buys through the Pump.fun app often receives the tokens with the SOL paid
            # from a different account, so its own lamport diff is not the price: record the buy anyway, with
            # price_sol None and let wallets.score enter at the first quote after the buy's block time
            bought = [b for b in W.buys_in_tx(tx)
                      if b["wallet"] == wallet and (b["mint"] or "").endswith("pump")
                      and b["tokens"] > 0]
            if bought:
                curve, _ = S.curve_from_tx(tx)
                bt = s.get("blockTime") or tx.get("blockTime")
                if not bt:
                    continue
                for b in bought:
                    paid = b.get("sol_paid") if (b.get("sol_paid") or 0) > 0 else None
                    paid_via = "wallet" if paid else None
                    if not paid and curve:
                        # paid from another account (the Pump.fun app does this): what the curve received in
                        # SOL during this transaction, divided by the tokens it released, is the fill price
                        try:
                            keys = S.keys_of(tx)
                            ci = keys.index(curve)
                            pre_l = tx["meta"]["preBalances"][ci]
                            post_l = tx["meta"]["postBalances"][ci]
                            delta = (post_l - pre_l) / 1e9
                            if delta > 0:
                                paid, paid_via = delta, "curve_delta"
                        except (ValueError, KeyError, IndexError, TypeError):
                            pass
                    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                           "sig": s["signature"], "mint": b["mint"], "curve": curve,
                           "slot": s.get("slot"), "tx": s["signature"], "block_time": bt,
                           "source": "watchlist", "wallet": wallet,
                           "tokens": b["tokens"], "sol_paid": paid, "paid_via": paid_via,
                           "price_sol": (paid / b["tokens"]) if paid else None}
                    P.append(BUYS, row)
                    # the same buy as a create-shaped row keyed by its own signature: the sniper sees it in
                    # priority_due (sampled False, so it never enters the 1-in-40 ladder report) and prices
                    # it from the wallet's buy time forward
                    P.append(CREATES, {"seen_at": datetime.fromtimestamp(bt, timezone.utc)
                                       .isoformat(timespec="seconds"),
                                       "sig": s["signature"], "mint": b["mint"], "curve": curve,
                                       "slot": s.get("slot"), "sampled": False,
                                       "source": "watchlist", "wallet": wallet})
                    n_buys += 1
            time.sleep(0.25)
        # `until` returns the newest POLL_LIMIT rows after the cursor, so a burst larger than that can leave a
        # gap behind the cursor; at human trade rates that needs ten transactions inside five minutes
        st[wallet] = {"last_sig": cursor if capped else newest,
                      "since": (st.get(wallet) or {}).get("since")}
    save_state(st)
    print(f"watchlist: {len(watch)} wallets polled ({refused} refused), {n_new} baselined, "
          f"{n_tx} transactions read, {n_buys} pump.fun buys recorded")
    return n_buys


def status():
    watch = json.load(open(WATCH)) if os.path.exists(WATCH) else []
    st = load_state()
    rows = [r for r in P.load(BUYS) if r.get("source") == "watchlist"]
    quotes = {q.get("sig") for q in P.load(S.QUOTES) if q.get("wallet_priority")}
    priced = sum(1 for r in rows if r.get("tx") in quotes)
    print(f"watching {len(watch)} wallets, {sum(1 for w in watch if (st.get(w['wallet']) or {}).get('last_sig'))} "
          f"with a cursor, {len(rows)} buys recorded, {priced} priced by the sniper")
    for w in watch:
        c = st.get(w["wallet"]) or {}
        print(f"  {w['wallet'][:8]}... {str(w['name'])[:18]:18} cursor {'yes' if c.get('last_sig') else 'no '}"
              f" since {c.get('since')}")
    return 0


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status").strip()
    if cmd == "build":
        build()
        return 0
    if cmd == "poll":
        poll()
        return 0
    if cmd == "status":
        return status()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
