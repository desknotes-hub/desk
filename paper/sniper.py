#!/usr/bin/env python3
"""A paper sniper for pump.fun, measured rather than promised.

Why this exists: every early-entry result in the pump experiment was negative, and the reason is now known -
the HTTP feed showed us a launch a median of 79 seconds after its pool was created, which is not early. A
websocket subscription to the pump.fun program sees the create transaction in under a second. This file asks
the only question that matters after that: if we bought a second or two after creation, with curve fees and
priority fees charged, would the trade have paid?

It is deliberately split in two, so that listening is never blocked by fetching:

  ./sniper.py watch    subscribe to program logs, log every token creation the moment it appears
  ./sniper.py sample   price the ones selected for sampling, on a time ladder from creation
  ./sniper.py report   what a paper entry at each rung of that ladder would have paid
  ./sniper.py status   how much is recorded and what is due

What this is not: a bot with a wallet. Nothing here signs or sends a transaction, and the fills are the bonding
curve's own prices read from chain state, not simulated slippage. That honest limitation is stated in the
report: a real transaction lands a block or more after it is built, and the report says so next to the numbers.
"""
import base64
import hashlib
import json
import os
import ssl
import struct
import sys
import time
import urllib.request
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import pump as P                                    # reuse the ledger helpers, not a second copy of them

DATA = os.path.join(BASE, "data", "pump")
CREATES = os.path.join(DATA, "snipe-creates.jsonl")
QUOTES = os.path.join(DATA, "snipe-quotes.jsonl")
REPORT = os.path.join(BASE, "reports", "snipe.json")

WS = "wss://api.mainnet-beta.solana.com"
RPC = "https://api.mainnet-beta.solana.com"
PROG = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"      # pump.fun
CURVE_LEN = 49                     # the layout the public docs describe, kept as a sanity floor
# The discriminator is the real identifier: pump.fun's curve account is 206 bytes on this launch format, not
# the 49 the docs describe, and matching a length missed every single one of them.
CURVE_DISC = bytes.fromhex("17b7f83760d8ac60")   # sha256("account:BondingCurve")[:8]
SAMPLE_ONE_IN = 40
QUICK_PER_RUN = 2                  # creations priced inside the watcher itself, where the first price lives                 # one creation in forty is priced; the rest are only counted
WALLET_PRIORITY_PER_RUN = 8        # wallet-bought tokens priced every run, regardless of the 1-in-40 sample
WALLET_PRIORITY_MAX_AGE_S = 3600
WALLET_PRIORITY_MIN_GAP_S = 90
MAX_CURVE_FAIL = 2                 # two unreadable curve quotes and the token is left alone
MAX_RESOLVE_PER_RUN = 3            # cap the 2-request mint/curve lookups so quotes still get budget
LADDER_S = (2, 5, 15, 60, 300, 900, 3600)   # seconds since creation at which we try to price it
MAX_QUOTE_LAG_S = 90               # a quote this late is not a fill at its rung
MAX_CALLS_PER_RUN = 25             # the public RPC is shared with everyone else on this planet
COST_PER_SIDE = 0.01               # pump.fun's own curve fee, before priority fee
POSITION_SOL = 0.1                 # paper size, so the priority fee is a percentage of something real
# A pump.fun launch starts from fixed virtual reserves, so the price at second zero is not a measurement, it is
# a constant. That makes the cost of our own latency measurable: whatever the first quote costs above this is
# what being two seconds late already took out of the trade.
INIT_PRICE_SOL = 30.0 / 1.073e9
TP, STOP, HOLD_S = 0.50, -0.30, 600
# A transaction can only be included in a block after the creation's slot, and the ladder is read at whole
# seconds. Entry at each delay is the first quote we actually have at or after that many seconds: it answers
# "what if the buy landed this late", with no fill available for sub-second landing in this dataset.
DELAYS_S = (1, 2, 5, 15, 60)
PRIORITY_FEE_SOL = 0.0005          # a realistic tip for a competitive landing, charged per attempt


def rpc(method, params, timeout=20):
    """The result, or None when the node did not answer.

    None means "ask again later", never "there is nothing there". Every caller already skips a falsy
    result, and the one thing this pipeline must not do is turn a refused request into a finding. Before
    this, an RPC hiccup raised through curve_from_tx and killed the whole wallets or watchlist run, which
    is why those logs carried tracebacks every few hours while the run still looked scheduled."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r).get("result")
        except Exception as e:
            last = e
            time.sleep(1.5 * (attempt + 1))
    print(f"sniper: rpc {method} unanswered after 3 tries ({last.__class__.__name__}), skipping")
    return None


def ws_connect():
    import websocket                                # installed in the research venv only
    return websocket.create_connection(WS, timeout=30, sslopt={"cert_reqs": ssl.CERT_NONE})


def already(sig):
    try:
        with open(CREATES) as f:
            for line in f:
                if f'"{sig}"' in line:
                    return True
    except FileNotFoundError:
        return False
    return False


def creator_from_tx(tx):
    """Who launched it: on a pump.fun create the dev is the fee payer and the signer.

    This is the cheapest honest identifier of a launch's author, and it arrives in the same
    getTransaction the sampler already pays for. It is what dev.py groups by.
    """
    try:
        keys = tx["transaction"]["message"]["accountKeys"]
        for k in keys:
            if isinstance(k, dict) and k.get("signer"):
                return k.get("pubkey")
        k0 = keys[0]
        return k0.get("pubkey") if isinstance(k0, dict) else k0
    except (KeyError, TypeError, IndexError):
        return None


def mint_from_tx(tx):
    """The mint is in the create instruction's parsed accounts, which is the only place it is unambiguous."""
    try:
        for ins in tx["transaction"]["message"]["instructions"]:
            parsed = ins.get("parsed")
            if isinstance(parsed, dict) and parsed.get("type", "").lower().startswith("initializemint"):
                info = parsed.get("info") or {}
                if info.get("mint"):
                    return info["mint"]
        for b in (tx.get("meta") or {}).get("postTokenBalances") or []:
            if b.get("mint"):
                return b["mint"]
    except (KeyError, TypeError):
        pass
    return None


def curve_from_tx(tx):
    """The bonding curve account is the one whose data is exactly the curve layout. Rather than deriving the
    program address (which needs ed25519 arithmetic), ask for the transaction's accounts and look."""
    try:
        keys = [k.get("pubkey") for k in tx["transaction"]["message"]["accountKeys"]]
    except (KeyError, TypeError):
        return None, keys_of(tx)
    keys = [k for k in keys if k]
    d = rpc("getMultipleAccounts", [keys, {"encoding": "base64"}]) or {}
    for k, acc in zip(keys, d.get("value") or []):
        try:
            raw = base64.b64decode(acc["data"][0])
        except (KeyError, TypeError):
            continue
        if len(raw) >= CURVE_LEN and raw[:8] == CURVE_DISC:
            return k, keys
    return None, keys


def keys_of(tx):
    try:
        return [k.get("pubkey") for k in tx["transaction"]["message"]["accountKeys"]]
    except (KeyError, TypeError):
        return []


def parse_curve(raw_b64):
    raw = base64.b64decode(raw_b64)
    if len(raw) < CURVE_LEN or raw[:8] != CURVE_DISC:
        return None
    vtok, vsol = struct.unpack_from("<QQ", raw, 8)
    rvtok, rvsol, supply = struct.unpack_from("<QQQ", raw, 24)
    if not vtok or not vsol or not supply:
        return None
    price_sol = (vsol / 1e9) / (vtok / 1e6)
    return {"price_sol": price_sol,
            "fdv_sol": price_sol * (supply / 1e6),
            "sol_reserve": rvsol / 1e9,
            "complete": bool(raw[48])}


def quick_quote(c, born=None):
    """Price a creation the moment the watcher sees it.

    Without this, the two-second rung is only ever taken by a cron tick that happens to fall at the right time,
    which is why the first honest answer about the opening move came from two quotes out of twenty tokens. The
    watcher is already holding the stream; three requests here buys a genuine first price."""
    try:
        tx = rpc("getTransaction", [c["sig"], {"maxSupportedTransactionVersion": 1,
                                               "encoding": "jsonParsed", "commitment": "confirmed"}])
        if not tx:
            return None
        mint = mint_from_tx(tx)
        curve, keys = curve_from_tx(tx)
        if not curve:
            return None
        c.update({"mint": mint, "curve": curve, "keys": len(keys), "slot": tx.get("slot"),
                  "creator": creator_from_tx(tx)})
        d = rpc("getAccountInfo", [curve, {"encoding": "base64"}]) or {}
        val = (d.get("value") or {}).get("data")
        if not val:
            return None
        q = parse_curve(val[0])
        if not q:
            return None
        at_s = 1
        if born:
            at_s = max(1, round(datetime.now(timezone.utc).timestamp() - born))
        P.append(QUOTES, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "sig": c["sig"], "mint": mint, "at_s": at_s, "lag_s": 0,
                          "quick": True, **q})
        return q
    except Exception:
        return None


def watch(seconds=50):
    """Log every creation. Cheap by design: one websocket message per launch, no follow-up requests here."""
    ws = ws_connect()
    ws.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "logsSubscribe",
                        "params": [{"mentions": [PROG]}, {"commitment": "processed"}]}))
    ws.recv()
    started = time.time()
    seen, n, quick = set(), 0, 0
    while time.time() - started < seconds:
        try:
            msg = json.loads(ws.recv())
        except Exception as e:
            print(f"snipe watch: socket closed ({type(e).__name__})")
            break
        v = ((msg.get("params") or {}).get("result") or {}).get("value") or {}
        logs = v.get("logs") or []
        if v.get("err") is not None or not any("Instruction: Create" in l for l in logs):
            continue
        sig = v.get("signature")
        if not sig or sig in seen or already(sig):
            continue
        seen.add(sig)
        row = {"seen_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
               "sig": sig, "logs": len(logs),
               "sampled": int(hashlib.sha256(sig.encode()).hexdigest(), 16) % SAMPLE_ONE_IN == 0}
        n += 1
        # a sampled creation is priced here and now, while the watcher still has the stream and the price is
        # still the opening one; two a run keeps the request cost bounded
        if row["sampled"] and quick < QUICK_PER_RUN:
            quick += 1
            quick_quote(row, born=time.time())
        P.append(CREATES, row)
    print(f"snipe watch: {n} creations logged in {round(time.time() - started)}s")
    return 0


def wallet_priority_sigs():
    """Create signatures whose token had a real wallet buy recorded, so the follow test has quotes to grade."""
    path = os.path.join(DATA, "wallet-buys.jsonl")
    sigs = set()
    try:
        with open(path) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("wallet") and (r.get("mint") or "").endswith("pump") and r.get("sig"):
                    sigs.add(r["sig"])
    except FileNotFoundError:
        pass
    return sigs


def priority_due(wallet_sigs):
    """Wallet-bought tokens due for a quote at their actual age, independent of the 1-in-40 ladder."""
    now = datetime.now(timezone.utc).timestamp()
    last = {}
    for q in P.load(QUOTES):
        if not q.get("sig"):
            continue
        try:
            t = datetime.fromisoformat(q["at"].replace("Z", "+00:00")).timestamp()
        except Exception:
            continue
        if t > last.get(q["sig"], 0):
            last[q["sig"]] = t
    quoted = set(last)
    out = []
    for c in P.load(CREATES):
        if c["sig"] not in wallet_sigs or not c.get("curve"):
            continue
        if (c.get("curve_fail") or 0) >= MAX_CURVE_FAIL:
            continue                        # the curve account stopped parsing: do not burn a quote on it again
        try:
            born = datetime.fromisoformat(c["seen_at"]).timestamp()
        except Exception:
            continue
        age = now - born
        if age < 2 or age > WALLET_PRIORITY_MAX_AGE_S:
            continue
        if now - last.get(c["sig"], 0) < WALLET_PRIORITY_MIN_GAP_S:
            continue
        out.append((c, age))
    # tokens never quoted yet go first, newest first, so a fresh wallet buy is priced while it is young;
    # the rest are re-quotes, oldest first, because they age out of the window soonest
    out.sort(key=lambda t: (t[0]["sig"] in quoted, -t[1] if t[0]["sig"] not in quoted else t[1]))
    return out


def due_samples():
    now = datetime.now(timezone.utc).timestamp()
    done = {}
    for q in P.load(QUOTES):
        if q.get("wallet_priority"):
            continue                        # priority quotes are not ladder rungs
        done.setdefault(q["sig"], set()).add(q["at_s"])
    out = []
    for c in P.load(CREATES):
        if not c.get("sampled"):
            continue
        try:
            born = datetime.fromisoformat(c["seen_at"]).timestamp()
        except Exception:
            continue
        for at_s in LADDER_S:
            if at_s in done.get(c["sig"], ()):
                continue
            if now - born >= at_s:
                out.append((now - born - at_s, c, at_s))
                break
    out.sort(key=lambda t: t[0])
    return out


def sample(limit=MAX_CALLS_PER_RUN):
    """Pricing a creation needs the mint and the curve account, which is two requests per token, not per sample."""
    wsig = wallet_priority_sigs()
    cache = {}
    # wallet-bought tokens get the resolve budget first; sampled-only rows can wait for a later run
    to_resolve = [c for c in P.load(CREATES)
                  if (c.get("sampled") or c["sig"] in wsig) and not c.get("curve")
                  and (c.get("curve_tries") or 0) < 2]
    def _born(c):
        try:
            return datetime.fromisoformat(c["seen_at"]).timestamp()
        except Exception:
            return 0
    # newest wallet-bought tokens first: old ones fall outside the priority age window anyway
    to_resolve.sort(key=lambda c: (c["sig"] not in wsig, -_born(c), c.get("curve_tries") or 0))
    for c in to_resolve[:MAX_RESOLVE_PER_RUN]:
        try:
            tx = rpc("getTransaction", [c["sig"], {"maxSupportedTransactionVersion": 1,   # pump.fun creates are versioned transactions
                                                   "encoding": "jsonParsed", "commitment": "confirmed"}])
        except Exception:
            break
        if not tx:
            continue
        mint = mint_from_tx(tx)
        curve, keys = curve_from_tx(tx)
        c.update({"mint": mint, "curve": curve, "keys": len(keys), "slot": tx.get("slot"),
                  "creator": creator_from_tx(tx),
                  "curve_tries": (c.get("curve_tries") or 0) + 1,
                  "curve_note": None if curve else "no 49-byte account in the create transaction"})
        cache[c["sig"]] = c
    if cache:
        # rewrite the ledger with the resolved addresses: a create row that cannot be priced is dead weight
        rows = P.load(CREATES)
        for r in rows:
            if r["sig"] in cache:
                r.update({k: cache[r["sig"]].get(k)
                          for k in ("mint", "curve", "keys", "slot", "creator",
                                    "curve_tries", "curve_note")})
        with open(CREATES, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    n = 0
    # wallet-bought tokens first: the follow test needs a price after the wallet's buy, whatever the
    # 1-in-40 sampling hash says
    prio = priority_due(wsig)[:WALLET_PRIORITY_PER_RUN]
    fails = {}
    for c, age in prio:
        if n >= limit:
            break
        try:
            d = rpc("getAccountInfo", [c["curve"], {"encoding": "base64"}]) or {}
        except Exception:
            break
        val = (d.get("value") or {}).get("data")
        q = parse_curve(val[0]) if val else None
        if not q:
            fails[c["sig"]] = (c.get("curve_fail") or 0) + 1
            continue
        P.append(QUOTES, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "sig": c["sig"], "mint": c.get("mint"), "at_s": round(age),
                          "lag_s": 0, "wallet_priority": True, **q})
        n += 1
        time.sleep(0.35)

    if fails:
        rows = P.load(CREATES)
        for r in rows:
            if r["sig"] in fails:
                r["curve_fail"] = fails[r["sig"]]
        with open(CREATES, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    prio_sigs = {c["sig"] for c, _ in prio}
    pending = [t for t in due_samples() if t[1].get("curve") and t[1]["sig"] not in prio_sigs]
    pending = pending[:max(0, limit - n)]
    for lag, c, at_s in pending:
        try:
            d = rpc("getAccountInfo", [c["curve"], {"encoding": "base64"}]) or {}
        except Exception:
            break
        val = (d.get("value") or {}).get("data")
        if not val:
            continue
        q = parse_curve(val[0])
        if not q:
            continue
        P.append(QUOTES, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "sig": c["sig"], "mint": c.get("mint"), "at_s": at_s,
                          "lag_s": round(lag, 1), **q})
        n += 1
        time.sleep(0.35)
    print(f"snipe sample: {n} quotes taken ({len(prio)} wallet-priority), {len(pending)} ladder due")
    return n


def grade(entry_price, entry_at_s, later):
    """Later must carry `t_eff`, the wall clock of the quote, not the rung it was meant to be."""
    """A trade, not an excursion: enter, then leave on the first rung that hits the target, the stop, or the
    time limit. The fee is both curve fees plus one priority fee expressed against a paper position size."""
    fee = 2 * COST_PER_SIDE + PRIORITY_FEE_SOL / POSITION_SOL
    for q in later:
        move = q["price_sol"] / entry_price - 1
        held = q["t_eff"] - entry_at_s
        if move >= TP:
            return {"why": "target", "net": round(TP - fee, 3), "held_s": held}
        if move <= STOP:
            return {"why": "stop", "net": round(move - fee, 3), "held_s": held}
        if held >= HOLD_S:
            return {"why": "time", "net": round(move - fee, 3), "held_s": held}
    last = later[-1] if later else None
    if not last:
        return None
    # still open at the last quote: marked to it, and never counted as an exit that happened
    return {"why": "open", "net": round(last["price_sol"] / entry_price - 1 - fee, 3),
            "held_s": last["t_eff"] - entry_at_s}


def summarise_trades(trades):
    if not trades:
        return {"n": 0}
    nets = sorted(t["net"] for t in trades)
    return {"n": len(trades), "mean_net": round(sum(nets) / len(nets), 3),
            "median_net": round(nets[len(nets) // 2], 3),
            "win_pct": round(100 * sum(1 for x in nets if x > 0) / len(nets), 1),
            "target_pct": round(100 * sum(1 for t in trades if t["why"] == "target") / len(trades), 1),
            "stop_pct": round(100 * sum(1 for t in trades if t["why"] == "stop") / len(trades), 1),
            "median_held_s": round(sorted(t["held_s"] for t in trades)[len(trades) // 2])}


def report():
    creates = P.load(CREATES)
    quotes = {}
    for q in P.load(QUOTES):
        if q.get("wallet_priority"):
            continue                        # priced for the wallet-follow test, not for the sniper ladder
        quotes.setdefault(q["sig"], []).append(q)
    for v in quotes.values():
        # the ladder rung is when we meant to look, the lag is when we actually looked: a trade is timed by
        # the clock the price was read on, not by the clock we aimed at
        for q in v:
            q["t_eff"] = round(q["at_s"] + (q.get("lag_s") or 0), 1)
        v.sort(key=lambda x: x["t_eff"])
    at_zero, at_first, missed, stale = [], [], [], 0
    by_delay = {d: [] for d in DELAYS_S}
    delay_nosee = {d: 0 for d in DELAYS_S}
    for sig, q in quotes.items():
        if len(q) < 2:
            continue
        if q[0]["lag_s"] > MAX_QUOTE_LAG_S:
            stale += 1
            continue
        later = q[1:]
        for d in DELAYS_S:
            i = next((j for j, x in enumerate(q) if x["t_eff"] >= d), None)
            if i is None:
                delay_nosee[d] += 1
                continue
            tr = grade(q[i]["price_sol"], q[i]["t_eff"], q[i + 1:])
            if tr:
                by_delay[d].append(tr)
        t0 = grade(INIT_PRICE_SOL, 0, q)
        t1 = grade(q[0]["price_sol"], q[0]["t_eff"], later)
        if t0:
            at_zero.append(t0)
        if t1:
            at_first.append(t1)
        # how much of the opening move was gone by the time we could see: only quotes read inside ten seconds
        # say anything about a two-second entry, so the rest are counted and not averaged in
        if q[0]["t_eff"] <= 10:
            missed.append(q[0]["price_sol"] / INIT_PRICE_SOL - 1)
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "creations_logged": len(creates), "sampled": sum(1 for c in creates if c.get("sampled")),
           "graded": len(at_first), "dropped_stale": stale,
           "ladder_s": LADDER_S, "init_price_sol": INIT_PRICE_SOL,
           "rule": {"tp": TP, "stop": STOP, "hold_s": HOLD_S, "position_sol": POSITION_SOL,
                    "fee": round(2 * COST_PER_SIDE + PRIORITY_FEE_SOL / POSITION_SOL, 4)},
           "entry_at_creation": summarise_trades(at_zero),
           "entry_at_first_quote": summarise_trades(at_first),
           "entry_at_delay": {str(d): {**summarise_trades(by_delay[d]),
                                       "no_quote_by_then": delay_nosee[d]} for d in DELAYS_S},
           "caveat": ("entries at creation use the fixed initial curve price; entries at the first quote use the "
                      "curve as it was read two or more seconds in. entry_at_delay prices a buy landing at or "
                      "after each delay using the first quote actually observed then; no quote exists earlier "
                      "than about one second after creation, so sub-second landing is assumed, not measured")}
    if missed:
        ms = sorted(missed)
        out["missed_by_first_quote"] = {"n": len(ms), "median": round(ms[len(ms) // 2], 3),
                                        "share_above_zero": round(100 * sum(1 for x in ms if x > 0) / len(ms), 1),
                                        "p90": round(ms[int(0.9 * (len(ms) - 1))], 2)}
    json.dump(out, open(REPORT, "w"), indent=1)
    print(f"snipe: {out['creations_logged']} creations, {out['sampled']} sampled, {out['graded']} graded")
    for key in ("entry_at_creation", "entry_at_first_quote"):
        r = out[key]
        if not r.get("n"):
            print(f"  {key:<20} no trades yet")
            continue
        print(f"  {key:<20} n {r['n']:>4} mean {r['mean_net']:>6} median {r['median_net']:>6} "
              f"win% {r['win_pct']:>4} target% {r['target_pct']:>4} stop% {r['stop_pct']:>4} "
              f"held {r['median_held_s']}s")
    for d in DELAYS_S:
        r = out["entry_at_delay"][str(d)]
        if r.get("n"):
            print(f"  entry after {d:>2}s      n {r['n']:>4} mean {r['mean_net']:>6} median {r['median_net']:>6} "
                  f"win% {r['win_pct']:>4} target% {r['target_pct']:>4} stop% {r['stop_pct']:>4}")
    if out.get("missed_by_first_quote"):
        m = out["missed_by_first_quote"]
        print(f"  the price is already {m['median']:+.1%} above the opening curve at the first quote "
              f"({m['share_above_zero']}% of them are higher), p90 {m['p90']:+.0%}")
    print(f"wrote {REPORT}")
    return out


def status():
    creates = P.load(CREATES)
    quotes = P.load(QUOTES)
    due = due_samples()
    print(f"creations {len(creates)}, sampled {sum(1 for c in creates if c.get('sampled'))}, "
          f"quotes {len(quotes)}, due now {len(due)}")
    if creates:
        last = creates[-1].get("seen_at")
        print(f"  last creation logged {last}")
    return 0


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status").strip()
    if cmd == "watch":
        return watch(int(sys.argv[2]) if len(sys.argv) > 2 else 50)
    if cmd == "sample":
        sample()
        return 0
    if cmd == "report":
        report()
        return 0
    if cmd == "status":
        return status()
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
